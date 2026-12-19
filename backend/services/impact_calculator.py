"""Environmental impact calculator for WASTE2WORTH AI.

Uses documented, configurable emission and resource-recovery factors per
industrial material category and strictly distinguishes POTENTIAL impact
(open listings/matches) from VERIFIED COMPLETED impact (completed exchanges).
"""

from __future__ import annotations

import os
from typing import Any

# Configurable baseline emission & diversion factors (kg CO2e avoided per metric ton reused).
# Derived from conservative industrial circularity substitution benchmarks
# (clinker/slag replacement, scrap metal offset, recycled polymer offset, biomass boiler substitution).
CATEGORY_IMPACT_FACTORS: dict[str, dict[str, float | str]] = {
    "Coal & Combustion Ash": {
        "co2e_kg_per_ton": 490.0,
        "recovery_efficiency": 0.94,
        "reference_basis": "Portland cement clinker & clay brick substitution benchmark",
    },
    "Metallurgical Slag & Dross": {
        "co2e_kg_per_ton": 620.0,
        "recovery_efficiency": 0.95,
        "reference_basis": "GGBFS cementitious replacement & crushed aggregate offset",
    },
    "Biomass & Agro-Industrial Waste": {
        "co2e_kg_per_ton": 540.0,
        "recovery_efficiency": 0.92,
        "reference_basis": "Industrial steam coal offset & avoided open-field decomposition",
    },
    "Industrial Plastics & Polymers": {
        "co2e_kg_per_ton": 1450.0,
        "recovery_efficiency": 0.90,
        "reference_basis": "Virgin HDPE/PP/PET resin manufacturing displacement",
    },
    "Scrap Metals & Foundry Sand": {
        "co2e_kg_per_ton": 1180.0,
        "recovery_efficiency": 0.96,
        "reference_basis": "Primary ore smelting & virgin foundry silica mining offset",
    },
    "Construction & Mineral Waste": {
        "co2e_kg_per_ton": 260.0,
        "recovery_efficiency": 0.93,
        "reference_basis": "Quarried natural aggregate substitution & landfill diversion",
    },
    "Chemical & Process By-products": {
        "co2e_kg_per_ton": 410.0,
        "recovery_efficiency": 0.88,
        "reference_basis": "Recovered industrial alkali/acid reagent & sludge valorization",
    },
}


def get_impact_factor(category: str, custom_factor: float | None = None) -> dict[str, Any]:
    """Return emission factor and recovery efficiency for a category."""
    default_factor = float(os.getenv("DEFAULT_LANDFILL_CO2E_FACTOR_KG_PER_TON", "480.0"))
    spec = CATEGORY_IMPACT_FACTORS.get(
        category,
        {
            "co2e_kg_per_ton": default_factor,
            "recovery_efficiency": 0.90,
            "reference_basis": "Configurable baseline industrial waste diversion factor",
        },
    )
    co2e_factor = float(custom_factor) if custom_factor is not None else float(spec["co2e_kg_per_ton"])
    return {
        "category": category,
        "emission_factor_kg_co2e_per_ton": round(co2e_factor, 2),
        "recovery_efficiency": float(spec["recovery_efficiency"]),
        "reference_basis": str(spec["reference_basis"]),
    }


def calculate_environmental_impact(
    quantity_tons: float,
    category: str,
    impact_status: str = "potential",
    custom_emission_factor: float | None = None,
    transport_distance_km: float = 0.0,
) -> dict[str, Any]:
    """Calculate landfill diversion, net CO2e impact, and resource recovery metrics.

    Note: Heavy-truck freight emissions (~0.062 kg CO2e / ton-km) are deducted from gross
    material substitution savings so long-haul transport penalties remain transparent.
    """
    if quantity_tons <= 0:
        raise ValueError("Waste quantity must be greater than zero.")
    if impact_status not in {"potential", "verified_completed"}:
        raise ValueError("impact_status must be 'potential' or 'verified_completed'.")

    factor = get_impact_factor(category, custom_emission_factor)
    efficiency = factor["recovery_efficiency"]
    emission_factor = factor["emission_factor_kg_co2e_per_ton"]

    landfill_diversion_tons = round(float(quantity_tons) * efficiency, 2)
    gross_co2e_avoided_kg = float(quantity_tons) * emission_factor
    freight_co2e_kg = max(0.0, float(quantity_tons) * max(0.0, float(transport_distance_km)) * 0.062)
    net_co2e_avoided_kg = round(max(0.0, gross_co2e_avoided_kg - freight_co2e_kg), 2)

    return {
        "is_estimate": True,
        "impact_status": impact_status,
        "status_label": (
            "Verified Completed Exchange Impact"
            if impact_status == "verified_completed"
            else "Potential Projected Impact (Unconfirmed)"
        ),
        "category": category,
        "waste_reuse_quantity_tons": round(float(quantity_tons), 2),
        "potential_landfill_diversion_tons": landfill_diversion_tons,
        "emission_factor_kg_co2e_per_ton": emission_factor,
        "gross_co2e_avoided_kg": round(gross_co2e_avoided_kg, 2),
        "estimated_freight_co2e_kg": round(freight_co2e_kg, 2),
        "estimated_co2e_saved_kg": net_co2e_avoided_kg,
        "estimated_co2e_saved_tons": round(net_co2e_avoided_kg / 1000.0, 3),
        "estimated_resource_recovery_pct": round(efficiency * 100.0, 2),
        "reference_basis": factor["reference_basis"],
    }
