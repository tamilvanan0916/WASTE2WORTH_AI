"""AI Material Matching Engine and standalone calculator REST API routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from backend.auth_utils import login_required
from backend.database import execute_write, fetch_all, fetch_one
from backend.services.cost_calculator import (
    calculate_economic_savings,
    calculate_transportation_cost,
    estimate_road_distance_km,
)
from backend.services.impact_calculator import (
    CATEGORY_IMPACT_FACTORS,
    calculate_environmental_impact,
)
from backend.services.matching_engine import rank_matches
from backend.services.validation import validate_positive_float

matching_bp = Blueprint("matching", __name__, url_prefix="/api")


@matching_bp.post("/matching/run/<int:requirement_id>")
@login_required
def run_matching_for_requirement(user: dict, requirement_id: int):
    """Run AI compatibility engine for a requirement against live MySQL waste inventory."""
    requirement = fetch_one(
        """
        SELECT r.*, i.industry_name, i.city AS industry_city, i.state AS industry_state,
               i.latitude, i.longitude
        FROM material_requirements r
        JOIN industries i ON i.id = r.industry_id
        WHERE r.id = %s
        """,
        (requirement_id,),
    )
    if not requirement:
        return jsonify({"error": "Material requirement not found."}), 404

    payload = request.get_json(silent=True) or {}
    rate_raw = payload.get("transport_rate_per_ton_km")
    transport_rate = None
    if rate_raw not in (None, ""):
        try:
            transport_rate = validate_positive_float(rate_raw, "Transport rate (INR/ton-km)")
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    waste_materials = fetch_all(
        """
        SELECT w.*, i.industry_name, i.industry_type, i.latitude, i.longitude
        FROM waste_materials w
        JOIN industries i ON i.id = w.industry_id
        WHERE w.availability_status = 'available' AND w.quantity_tons > 0
        """
    )

    result = rank_matches(
        requirement=requirement,
        waste_materials=waste_materials,
        top_n=3,
        transport_rate_per_ton_km=transport_rate,
    )

    # Persist top 10 matches and update status only for requirement owner or admin
    if user["role"] == "admin" or user.get("industry_id") == requirement["industry_id"]:
        execute_write("DELETE FROM matching_results WHERE requirement_id = %s", (requirement_id,), return_lastrowid=False)
        for match in result["all_ranked_matches"][:10]:
            b = match["breakdown"]
            econ = match["economics"]
            imp = match["environmental_impact"]
            execute_write(
                """
                INSERT INTO matching_results
                (requirement_id, waste_material_id, compatibility_score, material_score,
                 quality_score, quantity_score, location_score, property_score,
                 estimated_distance_km, estimated_transport_cost_inr, estimated_net_savings_inr,
                 estimated_savings_pct, estimated_co2e_avoided_kg, explanation, rank_position)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    requirement_id,
                    match["waste_material_id"],
                    match["compatibility_score"],
                    b["material_score"],
                    b["quality_score"],
                    b["quantity_score"],
                    b["location_score"],
                    b["property_score"],
                    match["estimated_distance_km"],
                    econ["estimated_transport_expense_inr"],
                    econ["estimated_net_savings_inr"],
                    econ["estimated_savings_pct"],
                    imp["estimated_co2e_saved_kg"],
                    match["explanation"],
                    match["rank_position"],
                ),
            )

        if result["top_recommendations"] and requirement["status"] == "open":
            execute_write(
                "UPDATE material_requirements SET status = 'matched' WHERE id = %s",
                (requirement_id,),
                return_lastrowid=False,
            )

    return jsonify(result), 200


@matching_bp.get("/matching/results")
@login_required
def list_saved_matches(user: dict):
    """Fetch stored AI matching results from MySQL."""
    sql = """
        SELECT m.*, r.required_material, r.required_quantity_tons, r.preferred_city,
               w.material_name, w.category, w.quantity_tons AS available_quantity_tons,
               w.quality_grade, w.location_city AS supplier_city,
               req_ind.industry_name AS seeker_industry_name,
               sup_ind.industry_name AS supplier_industry_name
        FROM matching_results m
        JOIN material_requirements r ON r.id = m.requirement_id
        JOIN waste_materials w ON w.id = m.waste_material_id
        JOIN industries req_ind ON req_ind.id = r.industry_id
        JOIN industries sup_ind ON sup_ind.id = w.industry_id
    """
    params: list = []
    if user["role"] == "resource_seeker" and user.get("industry_id"):
        sql += " WHERE r.industry_id = %s"
        params.append(user["industry_id"])
    elif user["role"] == "waste_generator" and user.get("industry_id"):
        sql += " WHERE w.industry_id = %s"
        params.append(user["industry_id"])

    sql += " ORDER BY m.compatibility_score DESC, m.rank_position ASC LIMIT 50"
    rows = fetch_all(sql, params)
    return jsonify({"matches": rows, "total": len(rows)}), 200


# ---------------- Standalone Calculator Endpoints ---------------- #


@matching_bp.post("/calculators/transport")
def api_transport_calculator():
    """Calculate estimated transportation cost."""
    payload = request.get_json(silent=True) or {}
    try:
        distance_km = validate_positive_float(payload.get("distance_km"), "Distance (km)", allow_zero=True)
        quantity_tons = validate_positive_float(payload.get("quantity_tons"), "Quantity (tons)")
        rate_raw = payload.get("transport_rate_per_ton_km")
        rate = (
            validate_positive_float(rate_raw, "Transport rate (INR/ton-km)")
            if rate_raw not in (None, "")
            else None
        )
        result = calculate_transportation_cost(distance_km, quantity_tons, rate)
        return jsonify(result), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@matching_bp.post("/calculators/savings")
def api_savings_calculator():
    """Calculate estimated economic savings vs virgin raw material."""
    payload = request.get_json(silent=True) or {}
    try:
        quantity_tons = validate_positive_float(payload.get("quantity_tons"), "Quantity (tons)")
        conv_price = validate_positive_float(
            payload.get("conventional_price_per_ton"),
            "Conventional raw material price (INR/ton)",
            allow_zero=True,
        )
        alt_price = validate_positive_float(
            payload.get("alternative_price_per_ton"),
            "Alternative material price (INR/ton)",
            allow_zero=True,
        )
        if payload.get("distance_km") not in (None, ""):
            distance_km = validate_positive_float(payload.get("distance_km"), "Distance (km)", allow_zero=True)
        elif payload.get("origin_city") and payload.get("dest_city"):
            distance_km = estimate_road_distance_km(
                str(payload.get("origin_city")),
                str(payload.get("origin_state") or ""),
                str(payload.get("dest_city")),
                str(payload.get("dest_state") or ""),
            )
        else:
            distance_km = validate_positive_float(payload.get("distance_km"), "Distance (km)", allow_zero=True)
        rate_raw = payload.get("transport_rate_per_ton_km")
        rate = (
            validate_positive_float(rate_raw, "Transport rate (INR/ton-km)")
            if rate_raw not in (None, "")
            else None
        )
        result = calculate_economic_savings(quantity_tons, conv_price, alt_price, distance_km, rate)
        return jsonify(result), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@matching_bp.post("/calculators/impact")
def api_impact_calculator():
    """Calculate estimated environmental impact using configurable category emission factors."""
    payload = request.get_json(silent=True) or {}
    try:
        quantity_tons = validate_positive_float(payload.get("quantity_tons"), "Quantity (tons)")
        category = str(payload.get("category") or "Coal & Combustion Ash").strip()
        impact_status = str(payload.get("impact_status") or "potential").strip()
        dist_raw = payload.get("transport_distance_km", 0)
        distance_km = validate_positive_float(dist_raw, "Transport distance (km)", allow_zero=True)
        custom_ef_raw = payload.get("custom_emission_factor")
        custom_ef = (
            validate_positive_float(custom_ef_raw, "Custom emission factor (kg CO2e/ton)")
            if custom_ef_raw not in (None, "")
            else None
        )
        result = calculate_environmental_impact(
            quantity_tons=quantity_tons,
            category=category,
            impact_status=impact_status,
            custom_emission_factor=custom_ef,
            transport_distance_km=distance_km,
        )
        return jsonify(result), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@matching_bp.get("/calculators/emission-factors")
def list_emission_factors():
    """Return documented, configurable emission factors per industrial category."""
    return jsonify({"emission_factors": CATEGORY_IMPACT_FACTORS}), 200
