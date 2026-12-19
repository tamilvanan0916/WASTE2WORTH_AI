"""Waste registration CRUD, marketplace search, and exchange request routes."""

from __future__ import annotations

import json

from flask import Blueprint, jsonify, request

from backend.auth_utils import get_current_user, login_required, mask_public_contact, roles_required
from backend.database import execute_write, fetch_all, fetch_one
from backend.services.cost_calculator import (
    calculate_economic_savings,
    estimate_road_distance_km,
)
from backend.services.impact_calculator import calculate_environmental_impact
from backend.services.validation import (
    ALLOWED_EXCHANGE_STATUSES,
    ALLOWED_QUALITY_GRADES,
    ALLOWED_WASTE_STATUSES,
    MATERIAL_CATEGORIES,
    clean_str,
    parse_properties_json,
    validate_choice,
    validate_positive_float,
)

waste_bp = Blueprint("waste", __name__, url_prefix="/api")


@waste_bp.get("/waste/meta")
def waste_metadata():
    """Return reference categories, grades, physical forms, and statuses."""
    return (
        jsonify(
            {
                "categories": MATERIAL_CATEGORIES,
                "quality_grades": sorted(ALLOWED_QUALITY_GRADES),
                "availability_statuses": sorted(ALLOWED_WASTE_STATUSES),
                "physical_forms": [
                    "Powder",
                    "Granular",
                    "Slag",
                    "Ash",
                    "Aggregate",
                    "Regrind",
                    "Flakes",
                    "Pellet",
                    "Solid Scrap",
                    "Liquid",
                    "Sludge",
                ],
            }
        ),
        200,
    )


@waste_bp.get("/waste")
def list_waste_materials():
    """List and search industrial waste records with marketplace filters."""
    search = clean_str(request.args.get("search"), 120)
    category = clean_str(request.args.get("category"), 100)
    location = clean_str(request.args.get("location"), 100)
    status = clean_str(request.args.get("status"), 40)
    grade = clean_str(request.args.get("grade"), 40)
    min_qty = request.args.get("min_qty")
    max_qty = request.args.get("max_qty")
    mine = request.args.get("mine", "").lower() in {"1", "true", "yes"}

    sql = """
        SELECT w.*, i.industry_name, i.industry_type, i.contact_person,
               i.contact_email, i.contact_phone, i.latitude, i.longitude
        FROM waste_materials w
        JOIN industries i ON i.id = w.industry_id
        WHERE 1=1
    """
    params: list = []

    if mine:
        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required for personal listings."}), 401
        if not user.get("industry_id"):
            return jsonify({"waste_materials": [], "total": 0}), 200
        sql += " AND w.industry_id = %s"
        params.append(user["industry_id"])

    if search:
        sql += (
            " AND (w.material_name LIKE %s OR w.category LIKE %s OR w.properties_summary LIKE %s "
            "OR i.industry_name LIKE %s OR w.location_city LIKE %s)"
        )
        like = f"%{search}%"
        params.extend([like, like, like, like, like])
    if category:
        sql += " AND w.category = %s"
        params.append(category)
    if location:
        sql += " AND (w.location_city LIKE %s OR w.location_state LIKE %s)"
        loc_like = f"%{location}%"
        params.extend([loc_like, loc_like])
    if status:
        sql += " AND w.availability_status = %s"
        params.append(status)
    if grade:
        sql += " AND w.quality_grade = %s"
        params.append(grade)
    if min_qty not in (None, ""):
        try:
            sql += " AND w.quantity_tons >= %s"
            params.append(float(min_qty))
        except ValueError:
            return jsonify({"error": "min_qty must be a valid number."}), 400
    if max_qty not in (None, ""):
        try:
            sql += " AND w.quantity_tons <= %s"
            params.append(float(max_qty))
        except ValueError:
            return jsonify({"error": "max_qty must be a valid number."}), 400

    sql += " ORDER BY w.created_at DESC, w.id DESC"
    rows = fetch_all(sql, params)
    is_auth = get_current_user() is not None
    masked_rows = [mask_public_contact(r, is_auth) for r in rows]
    return jsonify({"waste_materials": masked_rows, "total": len(masked_rows)}), 200


@waste_bp.get("/waste/<int:waste_id>")
def get_waste_detail(waste_id: int):
    """Fetch complete waste material and supplier industry details."""
    row = fetch_one(
        """
        SELECT w.*, i.industry_name, i.industry_type, i.address, i.city AS industry_city,
               i.state AS industry_state, i.pincode AS industry_pincode,
               i.contact_person, i.contact_email, i.contact_phone,
               i.latitude, i.longitude
        FROM waste_materials w
        JOIN industries i ON i.id = w.industry_id
        WHERE w.id = %s
        """,
        (waste_id,),
    )
    if not row:
        return jsonify({"error": "Waste material record not found."}), 404
    is_auth = get_current_user() is not None
    return jsonify({"waste_material": mask_public_contact(row, is_auth)}), 200


@waste_bp.post("/waste")
@roles_required("waste_generator", "admin")
def create_waste(user: dict):
    """Register a new industrial waste material listing in MySQL."""
    industry_id = user.get("industry_id")
    if not industry_id:
        return jsonify({"error": "Please register your industry profile before listing waste materials."}), 400

    payload = request.get_json(silent=True) or {}
    try:
        material_name = clean_str(payload.get("material_name"), 180)
        if not material_name:
            raise ValueError("Waste material name is required.")
        category = validate_choice(payload.get("category"), set(MATERIAL_CATEGORIES), "category")
        quantity_tons = validate_positive_float(payload.get("quantity_tons"), "Quantity (tons)")
        quality_grade = validate_choice(
            payload.get("quality_grade"),
            ALLOWED_QUALITY_GRADES,
            "quality_grade",
            default="Grade B",
        )
        physical_form = clean_str(payload.get("physical_form"), 80)
        if not physical_form:
            raise ValueError("Physical form is required.")
        props = parse_properties_json(payload.get("properties_json"))
        props_summary = clean_str(payload.get("properties_summary"), 500)
        if not props_summary and props:
            props_summary = "; ".join(f"{k}: {v}" for k, v in props.items())
        unit_price = validate_positive_float(
            payload.get("unit_price_inr_per_ton", 0),
            "Estimated unit price (INR/ton)",
            allow_zero=True,
        )
        location_city = clean_str(payload.get("location_city"), 100) or user.get("city") or ""
        location_state = clean_str(payload.get("location_state"), 100) or user.get("state") or ""
        if not (location_city and location_state):
            raise ValueError("Location city and state are required.")
        pincode = clean_str(payload.get("pincode"), 16) or None
        status = validate_choice(
            payload.get("availability_status"),
            ALLOWED_WASTE_STATUSES,
            "availability_status",
            default="available",
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    waste_id = execute_write(
        """
        INSERT INTO waste_materials
        (industry_id, material_name, category, quantity_tons, quality_grade, physical_form,
         properties_json, properties_summary, unit_price_inr_per_ton,
         location_city, location_state, pincode, availability_status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            industry_id,
            material_name,
            category,
            quantity_tons,
            quality_grade,
            physical_form,
            json.dumps(props),
            props_summary,
            unit_price,
            location_city,
            location_state,
            pincode,
            status,
        ),
    )
    created = fetch_one(
        """
        SELECT w.*, i.industry_name
        FROM waste_materials w
        JOIN industries i ON i.id = w.industry_id
        WHERE w.id = %s
        """,
        (waste_id,),
    )
    return jsonify({"message": "Waste material registered successfully.", "waste_material": created}), 201


@waste_bp.put("/waste/<int:waste_id>")
@roles_required("waste_generator", "admin")
def update_waste(user: dict, waste_id: int):
    """Update an existing waste material listing (owner or admin only)."""
    existing = fetch_one("SELECT * FROM waste_materials WHERE id = %s", (waste_id,))
    if not existing:
        return jsonify({"error": "Waste material record not found."}), 404
    if existing["industry_id"] != user.get("industry_id") and user["role"] != "admin":
        return jsonify({"error": "You can only edit your own waste material listings."}), 403

    payload = request.get_json(silent=True) or {}
    try:
        material_name = clean_str(payload.get("material_name"), 180) or existing["material_name"]
        category = validate_choice(payload.get("category") or existing["category"], set(MATERIAL_CATEGORIES), "category")
        quantity_tons = validate_positive_float(
            payload.get("quantity_tons", existing["quantity_tons"]),
            "Quantity (tons)",
        )
        quality_grade = validate_choice(
            payload.get("quality_grade") or existing["quality_grade"],
            ALLOWED_QUALITY_GRADES,
            "quality_grade",
        )
        physical_form = clean_str(payload.get("physical_form"), 80) or existing["physical_form"]
        props = (
            parse_properties_json(payload.get("properties_json"))
            if "properties_json" in payload
            else parse_properties_json(existing.get("properties_json"))
        )
        props_summary = clean_str(payload.get("properties_summary", existing.get("properties_summary")), 500)
        unit_price = validate_positive_float(
            payload.get("unit_price_inr_per_ton", existing["unit_price_inr_per_ton"]),
            "Estimated unit price (INR/ton)",
            allow_zero=True,
        )
        location_city = clean_str(payload.get("location_city"), 100) or existing["location_city"]
        location_state = clean_str(payload.get("location_state"), 100) or existing["location_state"]
        pincode = clean_str(payload.get("pincode", existing.get("pincode")), 16) or None
        status = validate_choice(
            payload.get("availability_status") or existing["availability_status"],
            ALLOWED_WASTE_STATUSES,
            "availability_status",
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    execute_write(
        """
        UPDATE waste_materials
        SET material_name = %s, category = %s, quantity_tons = %s, quality_grade = %s,
            physical_form = %s, properties_json = %s, properties_summary = %s,
            unit_price_inr_per_ton = %s, location_city = %s, location_state = %s,
            pincode = %s, availability_status = %s
        WHERE id = %s
        """,
        (
            material_name,
            category,
            quantity_tons,
            quality_grade,
            physical_form,
            json.dumps(props),
            props_summary,
            unit_price,
            location_city,
            location_state,
            pincode,
            status,
            waste_id,
        ),
        return_lastrowid=False,
    )
    updated = fetch_one("SELECT * FROM waste_materials WHERE id = %s", (waste_id,))
    return jsonify({"message": "Waste material updated.", "waste_material": updated}), 200


@waste_bp.delete("/waste/<int:waste_id>")
@roles_required("waste_generator", "admin")
def delete_waste(user: dict, waste_id: int):
    """Delete a waste material listing (owner or admin only)."""
    existing = fetch_one("SELECT * FROM waste_materials WHERE id = %s", (waste_id,))
    if not existing:
        return jsonify({"error": "Waste material record not found."}), 404
    if existing["industry_id"] != user.get("industry_id") and user["role"] != "admin":
        return jsonify({"error": "You can only delete your own waste material listings."}), 403

    execute_write("DELETE FROM waste_materials WHERE id = %s", (waste_id,), return_lastrowid=False)
    return jsonify({"message": "Waste material deleted."}), 200


# ---------------- Exchange Requests Endpoints ---------------- #


@waste_bp.get("/exchanges")
@login_required
def list_exchanges(user: dict):
    """List exchange requests visible to the user (all for admin, own industry otherwise)."""
    sql = """
        SELECT e.*,
               w.material_name, w.category, w.quality_grade, w.physical_form, w.unit_price_inr_per_ton,
               req_ind.industry_name AS requester_industry_name,
               req_ind.city AS requester_city, req_ind.state AS requester_state,
               sup_ind.industry_name AS supplier_industry_name,
               sup_ind.city AS supplier_city, sup_ind.state AS supplier_state
        FROM exchange_requests e
        JOIN waste_materials w ON w.id = e.waste_material_id
        JOIN industries req_ind ON req_ind.id = e.requester_industry_id
        JOIN industries sup_ind ON sup_ind.id = e.supplier_industry_id
    """
    params: list = []
    if user["role"] != "admin":
        ind_id = user.get("industry_id")
        if not ind_id:
            return jsonify({"exchanges": [], "total": 0}), 200
        sql += " WHERE (e.requester_industry_id = %s OR e.supplier_industry_id = %s)"
        params.extend([ind_id, ind_id])

    sql += " ORDER BY e.created_at DESC, e.id DESC"
    rows = fetch_all(sql, params)
    return jsonify({"exchanges": rows, "total": len(rows)}), 200


@waste_bp.post("/exchanges")
@login_required
def create_exchange_request(user: dict):
    """Submit a circular resource exchange request with live cost & savings estimates."""
    requester_industry_id = user.get("industry_id")
    if not requester_industry_id:
        return jsonify({"error": "Please register your industry profile before requesting an exchange."}), 400

    payload = request.get_json(silent=True) or {}
    waste_id = payload.get("waste_material_id")
    if not waste_id:
        return jsonify({"error": "waste_material_id is required."}), 400

    waste = fetch_one(
        """
        SELECT w.*, i.city AS supplier_city, i.state AS supplier_state, i.latitude, i.longitude
        FROM waste_materials w
        JOIN industries i ON i.id = w.industry_id
        WHERE w.id = %s
        """,
        (waste_id,),
    )
    if not waste:
        return jsonify({"error": "Waste material not found."}), 404
    if waste["availability_status"] != "available":
        return jsonify({"error": f"Material is currently '{waste['availability_status']}' and unavailable."}), 400
    if waste["industry_id"] == requester_industry_id:
        return jsonify({"error": "You cannot submit an exchange request for your own listing."}), 400

    requester_ind = fetch_one("SELECT * FROM industries WHERE id = %s", (requester_industry_id,))
    try:
        requested_qty = validate_positive_float(
            payload.get("requested_quantity_tons", waste["quantity_tons"]),
            "Requested quantity (tons)",
        )
        if requested_qty > float(waste["quantity_tons"]):
            raise ValueError(
                f"Requested quantity ({requested_qty} t) exceeds available stock ({waste['quantity_tons']} t)."
            )
        rate_raw = payload.get("transport_rate_per_ton_km")
        transport_rate = (
            validate_positive_float(rate_raw, "Transport rate (INR/ton-km)")
            if rate_raw not in (None, "")
            else None
        )
        conv_raw = payload.get("conventional_price_inr_per_ton")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    requirement_id = payload.get("requirement_id")
    req_row = None
    if requirement_id:
        req_row = fetch_one("SELECT * FROM material_requirements WHERE id = %s", (requirement_id,))
        if not req_row:
            return jsonify({"error": "Referenced material requirement not found."}), 404
        if req_row["industry_id"] != requester_industry_id and user["role"] != "admin":
            return jsonify({"error": "You can only link your own industry's material requirements."}), 403

    if conv_raw not in (None, ""):
        try:
            conv_price = validate_positive_float(conv_raw, "Conventional price (INR/ton)")
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
    elif req_row:
        conv_price = float(req_row["conventional_price_inr_per_ton"])
    else:
        conv_price = round(max(float(waste["unit_price_inr_per_ton"]) * 1.65, 1800.0), 2)

    distance_km = estimate_road_distance_km(
        origin_city=waste["location_city"],
        origin_state=waste["location_state"],
        dest_city=requester_ind["city"],
        dest_state=requester_ind["state"],
        origin_lat=waste.get("latitude"),
        origin_lon=waste.get("longitude"),
        dest_lat=requester_ind.get("latitude"),
        dest_lon=requester_ind.get("longitude"),
    )

    savings = calculate_economic_savings(
        quantity_tons=requested_qty,
        conventional_price_per_ton=conv_price,
        alternative_price_per_ton=float(waste["unit_price_inr_per_ton"]),
        distance_km=distance_km,
        transport_rate_per_ton_km=transport_rate,
    )
    notes = clean_str(payload.get("notes"), 500)

    exchange_id = execute_write(
        """
        INSERT INTO exchange_requests
        (waste_material_id, requirement_id, requester_industry_id, supplier_industry_id,
         requested_quantity_tons, transport_rate_per_ton_km, estimated_distance_km,
         estimated_transport_cost_inr, estimated_material_cost_inr,
         estimated_conventional_cost_inr, estimated_net_savings_inr, notes, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending')
        """,
        (
            waste["id"],
            req_row["id"] if req_row else None,
            requester_industry_id,
            waste["industry_id"],
            requested_qty,
            savings["transport_breakdown"]["transport_rate_per_ton_km"],
            distance_km,
            savings["estimated_transport_expense_inr"],
            savings["estimated_alternative_material_cost_inr"],
            savings["estimated_conventional_cost_inr"],
            savings["estimated_net_savings_inr"],
            notes,
        ),
    )

    created = fetch_one(
        """
        SELECT e.*, w.material_name, req_ind.industry_name AS requester_industry_name,
               sup_ind.industry_name AS supplier_industry_name
        FROM exchange_requests e
        JOIN waste_materials w ON w.id = e.waste_material_id
        JOIN industries req_ind ON req_ind.id = e.requester_industry_id
        JOIN industries sup_ind ON sup_ind.id = e.supplier_industry_id
        WHERE e.id = %s
        """,
        (exchange_id,),
    )
    return jsonify({"message": "Exchange request submitted.", "exchange": created}), 201


@waste_bp.patch("/exchanges/<int:exchange_id>/status")
@login_required
def update_exchange_status(user: dict, exchange_id: int):
    """Advance exchange status and record verified environmental impact upon completion."""
    ex = fetch_one("SELECT * FROM exchange_requests WHERE id = %s", (exchange_id,))
    if not ex:
        return jsonify({"error": "Exchange request not found."}), 404

    payload = request.get_json(silent=True) or {}
    try:
        new_status = validate_choice(payload.get("status"), ALLOWED_EXCHANGE_STATUSES, "status")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    user_ind_id = user.get("industry_id")
    is_admin = user["role"] == "admin"
    is_supplier = user_ind_id == ex["supplier_industry_id"]
    is_requester = user_ind_id == ex["requester_industry_id"]

    if not (is_admin or is_supplier or is_requester):
        return jsonify({"error": "You are not authorized to modify this exchange request."}), 403

    if not is_admin:
        if new_status in {"accepted", "rejected", "in_transit"} and not is_supplier:
            return jsonify({"error": "Only the supplying industry can accept, dispatch, or reject this request."}), 403
        if new_status == "cancelled" and not is_requester:
            return jsonify({"error": "Only the requesting industry can cancel this request."}), 403
        if new_status == "completed" and not (is_supplier or is_requester):
            return jsonify({"error": "Not authorized to complete this exchange."}), 403

    if ex["status"] in {"completed", "rejected", "cancelled"}:
        return jsonify({"error": f"Exchange is already '{ex['status']}' and cannot be modified."}), 400

    allowed_transitions = {
        "pending": {"accepted", "rejected", "cancelled"},
        "accepted": {"in_transit", "completed", "cancelled"},
        "in_transit": {"completed"},
    }
    if new_status not in allowed_transitions.get(ex["status"], set()):
        return (
            jsonify(
                {
                    "error": (
                        f"Invalid status transition from '{ex['status']}' to '{new_status}'."
                    )
                }
            ),
            400,
        )

    if new_status == "completed":
        waste = fetch_one("SELECT * FROM waste_materials WHERE id = %s", (ex["waste_material_id"],))
        if not waste:
            return jsonify({"error": "Linked waste material not found."}), 404
        if float(waste["quantity_tons"]) < float(ex["requested_quantity_tons"]):
            return (
                jsonify(
                    {
                        "error": (
                            f"Insufficient available stock ({waste['quantity_tons']} t) "
                            f"to complete {ex['requested_quantity_tons']} t exchange."
                        )
                    }
                ),
                409,
            )

        execute_write(
            "UPDATE exchange_requests SET status = 'completed', completed_at = NOW() WHERE id = %s",
            (exchange_id,),
            return_lastrowid=False,
        )

        remaining = max(0.0, round(float(waste["quantity_tons"]) - float(ex["requested_quantity_tons"]), 2))
        next_waste_status = "exhausted" if remaining <= 0 else waste["availability_status"]
        execute_write(
            "UPDATE waste_materials SET quantity_tons = %s, availability_status = %s WHERE id = %s",
            (remaining, next_waste_status, waste["id"]),
            return_lastrowid=False,
        )

        if ex.get("requirement_id"):
            execute_write(
                "UPDATE material_requirements SET status = 'fulfilled' WHERE id = %s",
                (ex["requirement_id"],),
                return_lastrowid=False,
            )

        impact = calculate_environmental_impact(
            quantity_tons=float(ex["requested_quantity_tons"]),
            category=waste["category"],
            impact_status="verified_completed",
            transport_distance_km=float(ex["estimated_distance_km"]),
        )
        execute_write(
            """
            INSERT INTO impact_records
            (exchange_request_id, waste_material_id, category, reused_quantity_tons,
             landfill_diversion_tons, emission_factor_kg_co2e_per_ton, co2e_saved_kg,
             resource_recovery_pct, cost_savings_inr, impact_status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'verified_completed')
            ON DUPLICATE KEY UPDATE
             reused_quantity_tons = VALUES(reused_quantity_tons),
             landfill_diversion_tons = VALUES(landfill_diversion_tons),
             co2e_saved_kg = VALUES(co2e_saved_kg),
             cost_savings_inr = VALUES(cost_savings_inr),
             impact_status = 'verified_completed'
            """,
            (
                exchange_id,
                waste["id"],
                waste["category"],
                impact["waste_reuse_quantity_tons"],
                impact["potential_landfill_diversion_tons"],
                impact["emission_factor_kg_co2e_per_ton"],
                impact["estimated_co2e_saved_kg"],
                impact["estimated_resource_recovery_pct"],
                ex["estimated_net_savings_inr"],
            ),
            return_lastrowid=False,
        )
    else:
        execute_write(
            "UPDATE exchange_requests SET status = %s WHERE id = %s",
            (new_status, exchange_id),
            return_lastrowid=False,
        )

    updated = fetch_one("SELECT * FROM exchange_requests WHERE id = %s", (exchange_id,))
    return jsonify({"message": f"Exchange status updated to '{new_status}'.", "exchange": updated}), 200
