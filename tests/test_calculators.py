"""Unit tests for transportation cost, economic savings, and environmental impact calculators."""

from __future__ import annotations

import pytest

from backend.services.cost_calculator import (
    calculate_economic_savings,
    calculate_transportation_cost,
    estimate_road_distance_km,
)
from backend.services.impact_calculator import calculate_environmental_impact


def test_road_distance_estimation():
    same_city = estimate_road_distance_km("Pune", "Maharashtra", "Pune", "Maharashtra")
    assert same_city == 18.0

    pune_mumbai = estimate_road_distance_km("Pune", "Maharashtra", "Mumbai", "Maharashtra")
    pune_chennai = estimate_road_distance_km("Pune", "Maharashtra", "Chennai", "Tamil Nadu")
    assert 120.0 <= pune_mumbai <= 220.0
    assert pune_chennai > pune_mumbai * 4


def test_transportation_cost_formula():
    res = calculate_transportation_cost(distance_km=100.0, quantity_tons=50.0, transport_rate_per_ton_km=6.5)
    assert res["is_estimate"] is True
    assert res["estimated_transport_cost_inr"] == 32500.0
    assert res["estimated_transport_cost_per_ton_inr"] == 650.0
    assert "100.0 km" in res["formula"]


def test_transportation_cost_validation():
    with pytest.raises(ValueError):
        calculate_transportation_cost(-5, 10, 6.5)
    with pytest.raises(ValueError):
        calculate_transportation_cost(50, 0, 6.5)


def test_economic_savings_calculation():
    res = calculate_economic_savings(
        quantity_tons=100.0,
        conventional_price_per_ton=2650.0,
        alternative_price_per_ton=620.0,
        distance_km=20.0,
        transport_rate_per_ton_km=6.5,
    )
    assert res["is_estimate"] is True
    assert res["estimated_conventional_cost_inr"] == 265000.0
    assert res["estimated_alternative_material_cost_inr"] == 62000.0
    assert res["estimated_transport_expense_inr"] == 13000.0
    assert res["estimated_net_savings_inr"] == 190000.0
    assert res["estimated_savings_pct"] == round((190000.0 / 265000.0) * 100.0, 2)


def test_economic_savings_negative_case():
    res = calculate_economic_savings(
        quantity_tons=100.0,
        conventional_price_per_ton=1000.0,
        alternative_price_per_ton=800.0,
        distance_km=200.0,
        transport_rate_per_ton_km=6.5,
    )
    assert res["estimated_transport_expense_inr"] == 130000.0
    assert res["estimated_net_savings_inr"] == -110000.0
    assert res["estimated_savings_pct"] == -110.0


def test_environmental_impact_distinguishes_status():
    potential = calculate_environmental_impact(
        quantity_tons=100.0,
        category="Coal & Combustion Ash",
        impact_status="potential",
        transport_distance_km=50.0,
    )
    verified = calculate_environmental_impact(
        quantity_tons=100.0,
        category="Coal & Combustion Ash",
        impact_status="verified_completed",
        transport_distance_km=50.0,
    )
    assert potential["impact_status"] == "potential"
    assert verified["impact_status"] == "verified_completed"
    assert potential["potential_landfill_diversion_tons"] == 94.0
    # 100 * 490 - 100 * 50 * 0.062 = 49000 - 310 = 48690.0
    assert verified["estimated_co2e_saved_kg"] == 48690.0


def test_environmental_impact_custom_factor():
    res = calculate_environmental_impact(
        quantity_tons=10.0,
        category="Industrial Plastics & Polymers",
        impact_status="potential",
        custom_emission_factor=1200.0,
        transport_distance_km=0.0,
    )
    assert res["emission_factor_kg_co2e_per_ton"] == 1200.0
    assert res["estimated_co2e_saved_kg"] == 12000.0
