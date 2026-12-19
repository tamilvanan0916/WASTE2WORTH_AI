"""Industry profile and material requirement REST API routes."""

from __future__ import annotations

import json

from flask import Blueprint, jsonify, request

from backend.auth_utils import get_current_user, login_required, mask_public_contact, roles_required
from backend.database import execute_write, fetch_all, fetch_one
from backend.services.cost_calculator import resolve_coordinates
from backend.services.validation import (
    ALLOWED_QUALITY_GRADES,
    ALLOWED_REQUIREMENT_STATUSES,
    MATERIAL_CATEGORIES,
    clean_str,
    parse_properties_json,
    validate_choice,
    validate_email,
    validate_phone,
    validate_pincode,
    validate_positive_float,
)

industry_bp = Blueprint("industries", __name__, url_prefix="/api")


@industry_bp.get("/industries")
def list_industries():
    """List registered industries with optional search and city/state filtering."""
    search = clean_str(request.args.get("search"), 120)
    city = clean_str(request.args.get("city"), 100)
    state = clean_str(request.args.get("state"), 100)

    sql = """
        SELECT i.*, u.role AS owner_role,
               (SELECT COUNT(*) FROM waste_materials w WHERE w.industry_id = i.id) AS waste_count,
               (SELECT COUNT(*) FROM material_requirements r WHERE r.industry_id = i.id) AS requirement_count
        FROM industries i
        JOIN users u ON u.id = i.user_id
        WHERE 1=1
    """
    params: list = []
    if search:
        sql += " AND (i.industry_name LIKE %s OR i.industry_type LIKE %s OR i.city LIKE %s)"
        like = f"%{search}%"
        params.extend([like, like, like])
    if city:
        sql += " AND LOWER(i.city) = LOWER(%s)"
        params.append(city)
    if state:
        sql += " AND LOWER(i.state) = LOWER(%s)"
        params.append(state)

    sql += " ORDER BY i.industry_name ASC"
    rows = fetch_all(sql, params)
    is_auth = get_current_user() is not None
    masked_rows = [mask_public_contact(r, is_auth) for r in rows]
    return jsonify({"industries": masked_rows, "total": len(masked_rows)}), 200


@industry_bp.get("/industries/me")
@login_required
def get_my_industry(user: dict):
    """Fetch the authenticated user's industry profile."""
    industry = fetch_one("SELECT * FROM industries WHERE user_id = %s LIMIT 1", (user["id"],))
    if not industry:
        return jsonify({"industry": None, "message": "No industry profile registered yet."}), 200
    return jsonify({"industry": industry}), 200


@industry_bp.get("/industries/<int:industry_id>")
def get_industry(industry_id: int):
    """Fetch public details for a single industry."""
    industry = fetch_one(
        """
        SELECT i.*, u.role AS owner_role
        FROM industries i
        JOIN users u ON u.id = i.user_id
        WHERE i.id = %s
        """,
        (industry_id,),
    )
    if not industry:
        return jsonify({"error": "Industry not found."}), 404
    is_auth = get_current_user() is not None
    return jsonify({"industry": mask_public_contact(industry, is_auth)}), 200


@industry_bp.post("/industries")
@login_required
def create_industry(user: dict):
    """Register an industry profile for the authenticated user."""
    existing = fetch_one("SELECT id FROM industries WHERE user_id = %s", (user["id"],))
    if existing and user["role"] != "admin":
        return jsonify({"error": "An industry profile is already registered for your account. Use update instead."}), 409

    payload = request.get_json(silent=True) or {}
    try:
        industry_name = clean_str(payload.get("industry_name"), 180)
        industry_type = clean_str(payload.get("industry_type"), 120)
        address = clean_str(payload.get("address"), 255)
        city = clean_str(payload.get("city"), 100)
        state = clean_str(payload.get("state"), 100)
        pincode = validate_pincode(payload.get("pincode"))
        contact_person = clean_str(payload.get("contact_person"), 120) or user["full_name"]
        contact_email = validate_email(payload.get("contact_email") or user["email"])
        contact_phone = validate_phone(payload.get("contact_phone") or user.get("phone"))

        if not (industry_name and industry_type and address and city and state):
            raise ValueError("Industry name, type, address, city, and state are required.")

        coords = resolve_coordinates(city, state, payload.get("latitude"), payload.get("longitude"))
        lat, lon = coords if coords else (None, None)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    dup = fetch_one(
        "SELECT id FROM industries WHERE LOWER(industry_name) = LOWER(%s) AND LOWER(city) = LOWER(%s)",
        (industry_name, city),
    )
    if dup:
        return jsonify({"error": "An industry with this name already exists in this city."}), 409

    industry_id = execute_write(
        """
        INSERT INTO industries
        (user_id, industry_name, industry_type, address, city, state, pincode,
         contact_person, contact_email, contact_phone, latitude, longitude)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            user["id"],
            industry_name,
            industry_type,
            address,
            city,
            state,
            pincode,
            contact_person,
            contact_email,
            contact_phone,
            lat,
            lon,
        ),
    )
    created = fetch_one("SELECT * FROM industries WHERE id = %s", (industry_id,))
    return jsonify({"message": "Industry registered successfully.", "industry": created}), 201


@industry_bp.put("/industries/<int:industry_id>")
@login_required
def update_industry(user: dict, industry_id: int):
    """Update an existing industry profile (owner or admin only)."""
    existing = fetch_one("SELECT * FROM industries WHERE id = %s", (industry_id,))
    if not existing:
        return jsonify({"error": "Industry not found."}), 404
    if existing["user_id"] != user["id"] and user["role"] != "admin":
        return jsonify({"error": "You can only update your own industry profile."}), 403

    payload = request.get_json(silent=True) or {}
    try:
        industry_name = clean_str(payload.get("industry_name"), 180) or existing["industry_name"]
        industry_type = clean_str(payload.get("industry_type"), 120) or existing["industry_type"]
        address = clean_str(payload.get("address"), 255) or existing["address"]
        city = clean_str(payload.get("city"), 100) or existing["city"]
        state = clean_str(payload.get("state"), 100) or existing["state"]
        pincode = validate_pincode(payload.get("pincode") or existing["pincode"])
        contact_person = clean_str(payload.get("contact_person"), 120) or existing["contact_person"]
        contact_email = validate_email(payload.get("contact_email") or existing["contact_email"])
        contact_phone = validate_phone(payload.get("contact_phone") or existing["contact_phone"])

        coords = resolve_coordinates(
            city,
            state,
            payload.get("latitude", existing.get("latitude")),
            payload.get("longitude", existing.get("longitude")),
        )
        lat, lon = coords if coords else (existing.get("latitude"), existing.get("longitude"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    dup = fetch_one(
        "SELECT id FROM industries WHERE LOWER(industry_name) = LOWER(%s) AND LOWER(city) = LOWER(%s) AND id <> %s",
        (industry_name, city, industry_id),
    )
    if dup:
        return jsonify({"error": "Another industry with this name already exists in this city."}), 409

    execute_write(
        """
        UPDATE industries
        SET industry_name = %s, industry_type = %s, address = %s, city = %s, state = %s,
            pincode = %s, contact_person = %s, contact_email = %s, contact_phone = %s,
            latitude = %s, longitude = %s
        WHERE id = %s
        """,
        (
            industry_name,
            industry_type,
            address,
            city,
            state,
            pincode,
            contact_person,
            contact_email,
            contact_phone,
            lat,
            lon,
            industry_id,
        ),
        return_lastrowid=False,
    )
    updated = fetch_one("SELECT * FROM industries WHERE id = %s", (industry_id,))
    return jsonify({"message": "Industry profile updated.", "industry": updated}), 200


# ---------------- Material Requirements Endpoints ---------------- #


@industry_bp.get("/requirements")
@login_required
def list_requirements(user: dict):
    """List material requirements, optionally filtered to the current industry."""
    mine = request.args.get("mine", "").lower() in {"1", "true", "yes"}
    category = clean_str(request.args.get("category"), 100)
    status = clean_str(request.args.get("status"), 40)
    search = clean_str(request.args.get("search"), 120)

    sql = """
        SELECT r.*, i.industry_name, i.industry_type, i.city AS industry_city,
               i.state AS industry_state, i.latitude, i.longitude
        FROM material_requirements r
        JOIN industries i ON i.id = r.industry_id
        WHERE 1=1
    """
    params: list = []

    if mine:
        if not user.get("industry_id"):
            return jsonify({"requirements": [], "total": 0}), 200
        sql += " AND r.industry_id = %s"
        params.append(user["industry_id"])
    if category:
        sql += " AND r.category = %s"
        params.append(category)
    if status:
        sql += " AND r.status = %s"
        params.append(status)
    if search:
        sql += " AND (r.required_material LIKE %s OR r.category LIKE %s OR i.industry_name LIKE %s)"
        like = f"%{search}%"
        params.extend([like, like, like])

    sql += " ORDER BY r.created_at DESC, r.id DESC"
    rows = fetch_all(sql, params)
    return jsonify({"requirements": rows, "total": len(rows)}), 200


@industry_bp.post("/requirements")
@roles_required("resource_seeker", "admin")
def create_requirement(user: dict):
    """Register a new raw material requirement for a resource-seeking industry."""
    industry_id = user.get("industry_id")
    if not industry_id:
        return jsonify({"error": "Please register your industry profile before adding material requirements."}), 400

    payload = request.get_json(silent=True) or {}
    try:
        required_material = clean_str(payload.get("required_material"), 180)
        if not required_material:
            raise ValueError("Required material name is required.")
        category = validate_choice(payload.get("category"), set(MATERIAL_CATEGORIES), "category")
        required_qty = validate_positive_float(payload.get("required_quantity_tons"), "Required quantity (tons)")
        min_quality = validate_choice(
            payload.get("min_quality_grade"),
            ALLOWED_QUALITY_GRADES,
            "min_quality_grade",
            default="Grade B",
        )
        preferred_form = clean_str(payload.get("preferred_form"), 80) or None
        desired_props = parse_properties_json(payload.get("desired_properties_json"))
        max_budget = validate_positive_float(payload.get("max_budget_inr_per_ton"), "Maximum budget (INR/ton)")
        conv_price_raw = payload.get("conventional_price_inr_per_ton")
        conventional_price = (
            validate_positive_float(conv_price_raw, "Conventional raw material price (INR/ton)")
            if conv_price_raw not in (None, "")
            else round(max_budget * 1.45, 2)
        )
        preferred_city = clean_str(payload.get("preferred_city"), 100) or user.get("city") or ""
        preferred_state = clean_str(payload.get("preferred_state"), 100) or user.get("state") or ""
        if not (preferred_city and preferred_state):
            raise ValueError("Preferred city and state are required.")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    req_id = execute_write(
        """
        INSERT INTO material_requirements
        (industry_id, required_material, category, required_quantity_tons, min_quality_grade,
         preferred_form, desired_properties_json, max_budget_inr_per_ton,
         conventional_price_inr_per_ton, preferred_city, preferred_state, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'open')
        """,
        (
            industry_id,
            required_material,
            category,
            required_qty,
            min_quality,
            preferred_form,
            json.dumps(desired_props),
            max_budget,
            conventional_price,
            preferred_city,
            preferred_state,
        ),
    )
    created = fetch_one(
        """
        SELECT r.*, i.industry_name, i.latitude, i.longitude
        FROM material_requirements r
        JOIN industries i ON i.id = r.industry_id
        WHERE r.id = %s
        """,
        (req_id,),
    )
    return jsonify({"message": "Material requirement registered.", "requirement": created}), 201


@industry_bp.put("/requirements/<int:req_id>")
@roles_required("resource_seeker", "admin")
def update_requirement(user: dict, req_id: int):
    """Update an existing material requirement."""
    existing = fetch_one("SELECT * FROM material_requirements WHERE id = %s", (req_id,))
    if not existing:
        return jsonify({"error": "Material requirement not found."}), 404
    if existing["industry_id"] != user.get("industry_id") and user["role"] != "admin":
        return jsonify({"error": "You can only update your own material requirements."}), 403

    payload = request.get_json(silent=True) or {}
    try:
        required_material = clean_str(payload.get("required_material"), 180) or existing["required_material"]
        category = validate_choice(
            payload.get("category") or existing["category"],
            set(MATERIAL_CATEGORIES),
            "category",
        )
        required_qty = validate_positive_float(
            payload.get("required_quantity_tons", existing["required_quantity_tons"]),
            "Required quantity (tons)",
        )
        min_quality = validate_choice(
            payload.get("min_quality_grade") or existing["min_quality_grade"],
            ALLOWED_QUALITY_GRADES,
            "min_quality_grade",
        )
        preferred_form = clean_str(payload.get("preferred_form", existing.get("preferred_form")), 80) or None
        desired_props = (
            parse_properties_json(payload.get("desired_properties_json"))
            if "desired_properties_json" in payload
            else parse_properties_json(existing.get("desired_properties_json"))
        )
        max_budget = validate_positive_float(
            payload.get("max_budget_inr_per_ton", existing["max_budget_inr_per_ton"]),
            "Maximum budget (INR/ton)",
        )
        conventional_price = validate_positive_float(
            payload.get("conventional_price_inr_per_ton", existing["conventional_price_inr_per_ton"]),
            "Conventional price (INR/ton)",
        )
        preferred_city = clean_str(payload.get("preferred_city"), 100) or existing["preferred_city"]
        preferred_state = clean_str(payload.get("preferred_state"), 100) or existing["preferred_state"]
        status = validate_choice(
            payload.get("status") or existing["status"],
            ALLOWED_REQUIREMENT_STATUSES,
            "status",
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    dup = fetch_one(
        "SELECT id FROM industries WHERE LOWER(industry_name) = LOWER(%s) AND LOWER(city) = LOWER(%s) AND id <> %s",
        (industry_name, city, industry_id),
    )
    if dup:
        return jsonify({"error": "Another industry with this name already exists in this city."}), 409

    execute_write(
        """
        UPDATE material_requirements
        SET required_material = %s, category = %s, required_quantity_tons = %s,
            min_quality_grade = %s, preferred_form = %s, desired_properties_json = %s,
            max_budget_inr_per_ton = %s, conventional_price_inr_per_ton = %s,
            preferred_city = %s, preferred_state = %s, status = %s
        WHERE id = %s
        """,
        (
            required_material,
            category,
            required_qty,
            min_quality,
            preferred_form,
            json.dumps(desired_props),
            max_budget,
            conventional_price,
            preferred_city,
            preferred_state,
            status,
            req_id,
        ),
        return_lastrowid=False,
    )
    updated = fetch_one("SELECT * FROM material_requirements WHERE id = %s", (req_id,))
    return jsonify({"message": "Material requirement updated.", "requirement": updated}), 200


@industry_bp.delete("/requirements/<int:req_id>")
@roles_required("resource_seeker", "admin")
def delete_requirement(user: dict, req_id: int):
    """Delete a material requirement (owner or admin only)."""
    existing = fetch_one("SELECT * FROM material_requirements WHERE id = %s", (req_id,))
    if not existing:
        return jsonify({"error": "Material requirement not found."}), 404
    if existing["industry_id"] != user.get("industry_id") and user["role"] != "admin":
        return jsonify({"error": "You can only delete your own material requirements."}), 403

    execute_write("DELETE FROM material_requirements WHERE id = %s", (req_id,), return_lastrowid=False)
    return jsonify({"message": "Material requirement deleted."}), 200
