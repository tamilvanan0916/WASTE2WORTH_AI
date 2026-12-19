"""Transportation cost and economic savings calculators for WASTE2WORTH AI.

All monetary and distance outputs are explicitly marked as engineering estimates
to support circular-economy decision-making before commercial contracting.
"""

from __future__ import annotations

import math
import os
from typing import Any

# Approximate coordinates (lat, lon) for major Indian industrial hubs.
# Used when an industry profile does not store explicit GPS coordinates.
INDIAN_CITY_COORDS: dict[str, tuple[float, float]] = {
    "pune": (18.5204, 73.8567),
    "pimpri-chinchwad": (18.6298, 73.7997),
    "mumbai": (19.0760, 72.8777),
    "navi mumbai": (19.0330, 73.0297),
    "thane": (19.2183, 72.9781),
    "nagpur": (21.1458, 79.0882),
    "nashik": (19.9975, 73.7898),
    "aurangabad": (19.8762, 75.3433),
    "kolhapur": (16.7050, 74.2433),
    "ahmedabad": (23.0225, 72.5714),
    "vadodara": (22.3072, 73.1812),
    "surat": (21.1702, 72.8311),
    "bharuch": (21.7051, 72.9959),
    "ankleshwar": (21.6264, 73.0152),
    "rajkot": (22.3039, 70.8022),
    "chennai": (13.0827, 80.2707),
    "coimbatore": (11.0168, 76.9558),
    "hosur": (12.7409, 77.8253),
    "salem": (11.6643, 78.1460),
    "trichy": (10.7905, 78.7047),
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "ballari": (15.1394, 76.9214),
    "hyderabad": (17.3850, 78.4867),
    "visakhapatnam": (17.6868, 83.2185),
    "vijayawada": (16.5062, 80.6480),
    "raipur": (21.2514, 81.6296),
    "bhilai": (21.1938, 81.3509),
    "jamshedpur": (22.8046, 86.2029),
    "rourkela": (22.2604, 84.8536),
    "ludhiana": (30.9010, 75.8573),
    "jaipur": (26.9124, 75.7873),
    "kanpur": (26.4499, 80.3319),
    "kolkata": (22.5726, 88.3639),
    "haldia": (22.0667, 88.0698),
}

STATE_FALLBACK_COORDS: dict[str, tuple[float, float]] = {
    "maharashtra": (19.7515, 75.7139),
    "gujarat": (22.2587, 71.1924),
    "tamil nadu": (11.1271, 78.6569),
    "karnataka": (15.3173, 75.7139),
    "telangana": (18.1124, 79.0193),
    "andhra pradesh": (15.9129, 79.7400),
    "chhattisgarh": (21.2787, 81.8661),
    "jharkhand": (23.6102, 85.2799),
    "punjab": (31.1471, 75.3412),
    "odisha": (20.9517, 85.0985),
    "west bengal": (22.9868, 87.8550),
    "rajasthan": (27.0238, 74.2179),
    "uttar pradesh": (26.8467, 80.9462),
}

ROAD_CIRCUITY_FACTOR = 1.22
INTRA_CITY_DISTANCE_KM = 18.0


def get_default_transport_rate() -> float:
    """Read configurable transport rate (INR per ton-km) from environment."""
    try:
        return max(0.5, float(os.getenv("DEFAULT_TRANSPORT_RATE_PER_TON_KM", "6.50")))
    except ValueError:
        return 6.50


def resolve_coordinates(
    city: str | None,
    state: str | None,
    lat: float | None = None,
    lon: float | None = None,
) -> tuple[float, float] | None:
    """Resolve explicit coordinates or fall back to known Indian industrial hubs."""
    if lat is not None and lon is not None:
        return (float(lat), float(lon))
    city_key = (city or "").strip().lower()
    if city_key in INDIAN_CITY_COORDS:
        return INDIAN_CITY_COORDS[city_key]
    state_key = (state or "").strip().lower()
    if state_key in STATE_FALLBACK_COORDS:
        return STATE_FALLBACK_COORDS[state_key]
    return None


def estimate_road_distance_km(
    origin_city: str,
    origin_state: str,
    dest_city: str,
    dest_state: str,
    origin_lat: float | None = None,
    origin_lon: float | None = None,
    dest_lat: float | None = None,
    dest_lon: float | None = None,
) -> float:
    """Estimate road transport distance in km using Haversine * 1.22 road factor."""
    c1 = (origin_city or "").strip().lower()
    c2 = (dest_city or "").strip().lower()
    s1 = (origin_state or "").strip().lower()
    s2 = (dest_state or "").strip().lower()

    if c1 and c1 == c2 and (not s1 or not s2 or s1 == s2):
        return INTRA_CITY_DISTANCE_KM

    coord1 = resolve_coordinates(origin_city, origin_state, origin_lat, origin_lon)
    coord2 = resolve_coordinates(dest_city, dest_state, dest_lat, dest_lon)

    if coord1 is None or coord2 is None:
        return 140.0 if s1 and s1 == s2 else 680.0

    lat1, lon1 = math.radians(coord1[0]), math.radians(coord1[1])
    lat2, lon2 = math.radians(coord2[0]), math.radians(coord2[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    great_circle_km = 6371.0 * c
    road_km = max(INTRA_CITY_DISTANCE_KM, great_circle_km * ROAD_CIRCUITY_FACTOR)
    return round(road_km, 2)


def calculate_transportation_cost(
    distance_km: float,
    quantity_tons: float,
    transport_rate_per_ton_km: float | None = None,
) -> dict[str, Any]:
    """Calculate estimated transportation cost: Distance * Quantity * Transport Rate."""
    if distance_km < 0:
        raise ValueError("Distance cannot be negative.")
    if quantity_tons <= 0:
        raise ValueError("Quantity must be greater than zero.")

    rate = (
        float(transport_rate_per_ton_km)
        if transport_rate_per_ton_km is not None
        else get_default_transport_rate()
    )
    if rate <= 0:
        raise ValueError("Transport rate must be greater than zero.")

    total_cost = round(float(distance_km) * float(quantity_tons) * rate, 2)
    per_ton_transport = round(float(distance_km) * rate, 2)

    return {
        "is_estimate": True,
        "estimate_label": "Estimated Logistics Cost (Pre-Contract Benchmark)",
        "distance_km": round(float(distance_km), 2),
        "quantity_tons": round(float(quantity_tons), 2),
        "transport_rate_per_ton_km": round(rate, 2),
        "estimated_transport_cost_per_ton_inr": per_ton_transport,
        "estimated_transport_cost_inr": total_cost,
        "formula": (
            f"{round(float(distance_km), 2)} km × {round(float(quantity_tons), 2)} tons "
            f"× ₹{round(rate, 2)}/ton-km = ₹{total_cost:,.2f}"
        ),
    }


def calculate_economic_savings(
    quantity_tons: float,
    conventional_price_per_ton: float,
    alternative_price_per_ton: float,
    distance_km: float,
    transport_rate_per_ton_km: float | None = None,
) -> dict[str, Any]:
    """Calculate transparent estimated net economic savings vs virgin raw material."""
    if quantity_tons <= 0:
        raise ValueError("Quantity must be greater than zero.")
    if conventional_price_per_ton < 0 or alternative_price_per_ton < 0:
        raise ValueError("Material prices cannot be negative.")

    transport = calculate_transportation_cost(distance_km, quantity_tons, transport_rate_per_ton_km)

    conventional_cost = round(float(quantity_tons) * float(conventional_price_per_ton), 2)
    alternative_material_cost = round(float(quantity_tons) * float(alternative_price_per_ton), 2)
    transport_expense = transport["estimated_transport_cost_inr"]
    total_alternative_cost = round(alternative_material_cost + transport_expense, 2)
    net_savings = round(conventional_cost - total_alternative_cost, 2)
    savings_pct = round((net_savings / conventional_cost) * 100.0, 2) if conventional_cost > 0 else 0.0

    return {
        "is_estimate": True,
        "estimate_label": "Estimated Economic Comparison vs Conventional Raw Material",
        "quantity_tons": round(float(quantity_tons), 2),
        "conventional_price_per_ton_inr": round(float(conventional_price_per_ton), 2),
        "alternative_price_per_ton_inr": round(float(alternative_price_per_ton), 2),
        "estimated_conventional_cost_inr": conventional_cost,
        "estimated_alternative_material_cost_inr": alternative_material_cost,
        "estimated_transport_expense_inr": transport_expense,
        "estimated_total_alternative_cost_inr": total_alternative_cost,
        "estimated_net_savings_inr": net_savings,
        "estimated_savings_pct": savings_pct,
        "transport_breakdown": transport,
        "formula": (
            f"Conventional (₹{conventional_cost:,.2f}) - "
            f"[Alternative Material (₹{alternative_material_cost:,.2f}) + "
            f"Transport (₹{transport_expense:,.2f})] = ₹{net_savings:,.2f} ({savings_pct:.2f}%)"
        ),
    }
