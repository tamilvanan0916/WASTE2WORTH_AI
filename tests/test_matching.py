"""Unit tests for AI Material Matching Engine and explainable compatibility scoring."""

from __future__ import annotations

from backend.services.matching_engine import WEIGHTS, rank_matches, score_candidate


def test_weights_sum_to_one():
    assert round(sum(WEIGHTS.values()), 6) == 1.0


def test_matching_ranks_best_local_exact_match_first():
    requirement = {
        "id": 101,
        "industry_id": 2,
        "required_material": "Class F Pulverized Fly Ash",
        "category": "Coal & Combustion Ash",
        "required_quantity_tons": 150.0,
        "min_quality_grade": "Grade B",
        "preferred_form": "Powder",
        "desired_properties_json": {"min_purity_pct": 85.0, "max_moisture_pct": 3.0},
        "max_budget_inr_per_ton": 1400.0,
        "conventional_price_inr_per_ton": 2650.0,
        "preferred_city": "Pimpri-Chinchwad",
        "preferred_state": "Maharashtra",
    }

    candidates = [
        # Distant mismatched candidate
        {
            "id": 1,
            "industry_id": 9,
            "industry_name": "Ludhiana Polymers",
            "material_name": "ABS Molding Purge Lumps",
            "category": "Industrial Plastics & Polymers",
            "quantity_tons": 40.0,
            "quality_grade": "Grade C",
            "physical_form": "Granular",
            "properties_json": {"purity_pct": 70.0, "moisture_pct": 5.0},
            "properties_summary": "Plastic purge scrap",
            "unit_price_inr_per_ton": 32000.0,
            "location_city": "Ludhiana",
            "location_state": "Punjab",
            "availability_status": "available",
        },
        # Nearby exact high-quality candidate
        {
            "id": 2,
            "industry_id": 1,
            "industry_name": "Deccan Thermal Plant",
            "material_name": "Class F Pulverized Fly Ash",
            "category": "Coal & Combustion Ash",
            "quantity_tons": 250.0,
            "quality_grade": "Grade A",
            "physical_form": "Powder",
            "properties_json": {"purity_pct": 92.0, "moisture_pct": 1.2},
            "properties_summary": "Dry ESP Class F fly ash SiO2 58%",
            "unit_price_inr_per_ton": 620.0,
            "location_city": "Pune",
            "location_state": "Maharashtra",
            "availability_status": "available",
        },
        # Farther secondary match
        {
            "id": 3,
            "industry_id": 4,
            "industry_name": "Vidarbha Power",
            "material_name": "Boiler Bottom Ash",
            "category": "Coal & Combustion Ash",
            "quantity_tons": 160.0,
            "quality_grade": "Grade B",
            "physical_form": "Granular",
            "properties_json": {"purity_pct": 82.0, "moisture_pct": 7.0},
            "properties_summary": "Coarse bottom ash",
            "unit_price_inr_per_ton": 400.0,
            "location_city": "Nagpur",
            "location_state": "Maharashtra",
            "availability_status": "available",
        },
        # Own-industry listing must be excluded
        {
            "id": 4,
            "industry_id": 2,
            "industry_name": "Self Plant",
            "material_name": "Class F Pulverized Fly Ash",
            "category": "Coal & Combustion Ash",
            "quantity_tons": 500.0,
            "quality_grade": "Grade A",
            "physical_form": "Powder",
            "unit_price_inr_per_ton": 500.0,
            "location_city": "Pimpri-Chinchwad",
            "location_state": "Maharashtra",
            "availability_status": "available",
        },
    ]

    res = rank_matches(requirement, candidates, top_n=3)
    assert res["total_candidates_evaluated"] == 3
    top3 = res["top_recommendations"]
    assert len(top3) == 3
    assert top3[0]["waste_material_id"] == 2
    assert top3[0]["compatibility_score"] >= 90.0
    assert top3[0]["compatibility_score"] > top3[1]["compatibility_score"] > top3[2]["compatibility_score"]
    assert "Exact category match" in top3[0]["explanation"]
    assert top3[0]["economics"]["estimated_net_savings_inr"] > 0


def test_score_candidate_is_deterministic():
    req = {
        "id": 1,
        "required_material": "GBFS Slag",
        "category": "Metallurgical Slag & Dross",
        "required_quantity_tons": 100.0,
        "min_quality_grade": "Grade B",
        "max_budget_inr_per_ton": 2000.0,
        "conventional_price_inr_per_ton": 3600.0,
        "preferred_city": "Pune",
        "preferred_state": "Maharashtra",
    }
    waste = {
        "id": 5,
        "industry_id": 8,
        "material_name": "Granulated Blast Furnace Slag (GBFS)",
        "category": "Metallurgical Slag & Dross",
        "quantity_tons": 120.0,
        "quality_grade": "Grade A",
        "physical_form": "Granular",
        "unit_price_inr_per_ton": 1350.0,
        "location_city": "Pune",
        "location_state": "Maharashtra",
        "availability_status": "available",
    }
    s1 = score_candidate(req, waste)
    s2 = score_candidate(req, waste)
    assert s1["compatibility_score"] == s2["compatibility_score"]
    assert s1["breakdown"] == s2["breakdown"]
