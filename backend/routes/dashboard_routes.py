"""Database-driven Dashboard and Environmental Impact Analytics routes."""

from __future__ import annotations

from flask import Blueprint, jsonify

from backend.auth_utils import login_required
from backend.database import fetch_all, fetch_one
from backend.services.impact_calculator import (
    CATEGORY_IMPACT_FACTORS,
    calculate_environmental_impact,
)

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")


@dashboard_bp.get("/public-overview")
def public_overview():
    """Non-sensitive aggregate counts from MySQL for the landing page."""
    counts = fetch_one(
        """
        SELECT
            (SELECT COUNT(*) FROM industries) AS registered_industries,
            (SELECT COUNT(*) FROM waste_materials) AS total_waste_records,
            (SELECT COUNT(*) FROM waste_materials WHERE availability_status = 'available') AS available_materials,
            (SELECT COALESCE(SUM(quantity_tons), 0) FROM waste_materials WHERE availability_status = 'available') AS available_tonnage,
            (SELECT COUNT(*) FROM exchange_requests WHERE status = 'completed') AS completed_exchanges,
            (SELECT COALESCE(SUM(co2e_saved_kg), 0) FROM impact_records WHERE impact_status = 'verified_completed') AS verified_co2e_saved_kg
        """
    )
    return jsonify({"overview": counts or {}}), 200


@dashboard_bp.get("/summary")
@login_required
def dashboard_summary(user: dict):
    """Return full database-driven KPIs and Chart.js datasets."""
    kpis = fetch_one(
        """
        SELECT
            (SELECT COUNT(*) FROM industries) AS registered_industries,
            (SELECT COUNT(*) FROM waste_materials) AS total_waste_records,
            (SELECT COUNT(*) FROM waste_materials WHERE availability_status = 'available') AS available_materials,
            (SELECT COALESCE(SUM(quantity_tons), 0) FROM waste_materials WHERE availability_status = 'available') AS available_tonnage,
            (SELECT COUNT(*) FROM material_requirements) AS total_requirements,
            (SELECT COUNT(*) FROM material_requirements WHERE status IN ('open', 'matched')) AS active_requirements,
            (SELECT COUNT(*) FROM matching_results) AS saved_matching_opportunities,
            (SELECT COUNT(*) FROM exchange_requests) AS total_exchange_requests,
            (SELECT COUNT(*) FROM exchange_requests WHERE status IN ('pending', 'accepted', 'in_transit')) AS active_exchange_requests,
            (SELECT COUNT(*) FROM exchange_requests WHERE status = 'completed') AS completed_exchanges,
            (SELECT COALESCE(SUM(estimated_net_savings_inr), 0) FROM exchange_requests WHERE status = 'completed') AS verified_savings_inr,
            (SELECT COALESCE(SUM(estimated_net_savings_inr), 0) FROM exchange_requests WHERE status IN ('pending', 'accepted', 'in_transit')) AS pipeline_potential_savings_inr,
            (SELECT COALESCE(SUM(reused_quantity_tons), 0) FROM impact_records WHERE impact_status = 'verified_completed') AS verified_reused_tons,
            (SELECT COALESCE(SUM(co2e_saved_kg), 0) FROM impact_records WHERE impact_status = 'verified_completed') AS verified_co2e_saved_kg
        """
    )

    category_dist = fetch_all(
        """
        SELECT category,
               COUNT(*) AS record_count,
               COALESCE(SUM(quantity_tons), 0) AS total_tons
        FROM waste_materials
        GROUP BY category
        ORDER BY total_tons DESC
        """
    )

    availability_dist = fetch_all(
        """
        SELECT availability_status AS status,
               COUNT(*) AS record_count,
               COALESCE(SUM(quantity_tons), 0) AS total_tons
        FROM waste_materials
        GROUP BY availability_status
        ORDER BY record_count DESC
        """
    )

    exchange_status_dist = fetch_all(
        """
        SELECT status,
               COUNT(*) AS request_count,
               COALESCE(SUM(requested_quantity_tons), 0) AS total_tons,
               COALESCE(SUM(estimated_net_savings_inr), 0) AS estimated_savings_inr
        FROM exchange_requests
        GROUP BY status
        ORDER BY request_count DESC
        """
    )

    matching_stats = fetch_all(
        """
        SELECT
            CASE
                WHEN compatibility_score >= 85 THEN 'High Fit (85-100%)'
                WHEN compatibility_score >= 70 THEN 'Good Fit (70-84%)'
                ELSE 'Moderate Fit (<70%)'
            END AS score_tier,
            COUNT(*) AS match_count,
            ROUND(AVG(compatibility_score), 2) AS avg_score,
            COALESCE(SUM(estimated_net_savings_inr), 0) AS est_savings_inr
        FROM matching_results
        GROUP BY score_tier
        ORDER BY avg_score DESC
        """
    )

    # Calculate category-level potential recovery from currently available listings
    potential_by_cat = []
    for row in category_dist:
        avail_row = fetch_one(
            """
            SELECT COALESCE(SUM(quantity_tons), 0) AS avail_tons
            FROM waste_materials
            WHERE category = %s AND availability_status = 'available'
            """,
            (row["category"],),
        )
        avail_tons = float(avail_row["avail_tons"]) if avail_row else 0.0
        potential_imp = (
            calculate_environmental_impact(avail_tons, row["category"], impact_status="potential")
            if avail_tons > 0
            else {"potential_landfill_diversion_tons": 0.0, "estimated_co2e_saved_kg": 0.0}
        )
        verified_row = fetch_one(
            """
            SELECT COALESCE(SUM(reused_quantity_tons), 0) AS verified_tons,
                   COALESCE(SUM(co2e_saved_kg), 0) AS verified_co2e_kg,
                   COALESCE(SUM(cost_savings_inr), 0) AS verified_savings_inr
            FROM impact_records
            WHERE category = %s AND impact_status = 'verified_completed'
            """,
            (row["category"],),
        )
        potential_by_cat.append(
            {
                "category": row["category"],
                "available_tons": avail_tons,
                "potential_diversion_tons": potential_imp["potential_landfill_diversion_tons"],
                "potential_co2e_kg": potential_imp["estimated_co2e_saved_kg"],
                "verified_reused_tons": float(verified_row["verified_tons"]) if verified_row else 0.0,
                "verified_co2e_kg": float(verified_row["verified_co2e_kg"]) if verified_row else 0.0,
                "verified_savings_inr": float(verified_row["verified_savings_inr"]) if verified_row else 0.0,
            }
        )

    # Potential estimated savings from top-1 AI matches or open requirements
    top_match_savings = fetch_one(
        """
        SELECT COALESCE(SUM(m.estimated_net_savings_inr), 0) AS top_match_potential_savings_inr
        FROM matching_results m
        WHERE m.rank_position = 1
        """
    )
    kpis["top_match_potential_savings_inr"] = (
        float(top_match_savings["top_match_potential_savings_inr"]) if top_match_savings else 0.0
    )

    # Estimate dynamic potential opportunities if matching_results is small (category-aligned pairs)
    cross_pairs = fetch_one(
        """
        SELECT COUNT(*) AS category_pair_count
        FROM material_requirements r
        JOIN waste_materials w ON w.category = r.category AND w.availability_status = 'available'
             AND w.industry_id <> r.industry_id
        WHERE r.status IN ('open', 'matched')
        """
    )
    kpis["matching_opportunities"] = max(
        int(kpis["saved_matching_opportunities"]),
        int(cross_pairs["category_pair_count"]) if cross_pairs else 0,
    )

    recent_exchanges = fetch_all(
        """
        SELECT e.id, e.requested_quantity_tons, e.estimated_net_savings_inr, e.status, e.created_at,
               w.material_name, w.category,
               req_ind.industry_name AS requester_industry_name,
               sup_ind.industry_name AS supplier_industry_name
        FROM exchange_requests e
        JOIN waste_materials w ON w.id = e.waste_material_id
        JOIN industries req_ind ON req_ind.id = e.requester_industry_id
        JOIN industries sup_ind ON sup_ind.id = e.supplier_industry_id
        ORDER BY e.created_at DESC, e.id DESC
        LIMIT 8
        """
    )

    return (
        jsonify(
            {
                "kpis": kpis,
                "charts": {
                    "waste_by_category": category_dist,
                    "availability_breakdown": availability_dist,
                    "exchange_status_breakdown": exchange_status_dist,
                    "matching_statistics": matching_stats,
                    "recovery_and_savings_by_category": potential_by_cat,
                },
                "recent_exchanges": recent_exchanges,
                "user_role": user["role"],
            }
        ),
        200,
    )


@dashboard_bp.get("/impact")
@login_required
def impact_dashboard(user: dict):
    """Return strictly separated Potential vs Verified Completed environmental impact analytics."""
    verified_records = fetch_all(
        """
        SELECT ir.*, w.material_name, e.requested_quantity_tons, e.estimated_distance_km,
               e.completed_at, req_ind.industry_name AS requester_industry_name,
               sup_ind.industry_name AS supplier_industry_name
        FROM impact_records ir
        JOIN waste_materials w ON w.id = ir.waste_material_id
        JOIN exchange_requests e ON e.id = ir.exchange_request_id
        JOIN industries req_ind ON req_ind.id = e.requester_industry_id
        JOIN industries sup_ind ON sup_ind.id = e.supplier_industry_id
        WHERE ir.impact_status = 'verified_completed'
        ORDER BY ir.recorded_at DESC, ir.id DESC
        """
    )

    verified_totals = fetch_one(
        """
        SELECT COUNT(*) AS completed_exchange_count,
               COALESCE(SUM(reused_quantity_tons), 0) AS total_reused_tons,
               COALESCE(SUM(landfill_diversion_tons), 0) AS total_landfill_diversion_tons,
               COALESCE(SUM(co2e_saved_kg), 0) AS total_co2e_saved_kg,
               COALESCE(SUM(cost_savings_inr), 0) AS total_verified_savings_inr,
               COALESCE(AVG(resource_recovery_pct), 0) AS avg_recovery_pct
        FROM impact_records
        WHERE impact_status = 'verified_completed'
        """
    )

    # Calculate potential impact from currently available inventory (not yet exchanged)
    available_by_cat = fetch_all(
        """
        SELECT category, COALESCE(SUM(quantity_tons), 0) AS avail_tons
        FROM waste_materials
        WHERE availability_status = 'available'
        GROUP BY category
        """
    )
    potential_breakdown = []
    pot_total_tons = 0.0
    pot_diversion_tons = 0.0
    pot_co2e_kg = 0.0
    for row in available_by_cat:
        qty = float(row["avail_tons"])
        if qty <= 0:
            continue
        calc = calculate_environmental_impact(qty, row["category"], impact_status="potential")
        pot_total_tons += calc["waste_reuse_quantity_tons"]
        pot_diversion_tons += calc["potential_landfill_diversion_tons"]
        pot_co2e_kg += calc["estimated_co2e_saved_kg"]
        potential_breakdown.append(calc)

    return (
        jsonify(
            {
                "verified_completed": {
                    "totals": verified_totals,
                    "records": verified_records,
                },
                "potential_projected": {
                    "totals": {
                        "total_available_waste_tons": round(pot_total_tons, 2),
                        "potential_landfill_diversion_tons": round(pot_diversion_tons, 2),
                        "potential_co2e_saved_kg": round(pot_co2e_kg, 2),
                        "potential_co2e_saved_tons": round(pot_co2e_kg / 1000.0, 3),
                    },
                    "by_category": potential_breakdown,
                },
                "emission_factors": CATEGORY_IMPACT_FACTORS,
            }
        ),
        200,
    )
