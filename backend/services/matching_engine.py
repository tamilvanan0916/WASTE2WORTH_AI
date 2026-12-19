"""AI-Based Material Matching Engine for WASTE2WORTH AI.

Architecture Note:
Uses an explainable Weighted Multi-Criteria Compatibility Engine augmented by
Scikit-learn TF-IDF cosine similarity for industrial material name and technical
property matching. A supervised ML ranker is intentionally deferred until
sufficient verified historical exchange feedback accumulates in production.

Scoring Weights (Total = 100%):
- Material Compatibility:       30%
- Quality Compatibility:        20%
- Quantity Suitability:         15%
- Location Proximity:           15%
- Material Property Suitability: 20%
"""

from __future__ import annotations

import json
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.services.cost_calculator import (
    calculate_economic_savings,
    estimate_road_distance_km,
)
from backend.services.impact_calculator import calculate_environmental_impact

WEIGHTS = {
    "material": 0.30,
    "quality": 0.20,
    "quantity": 0.15,
    "location": 0.15,
    "property": 0.20,
}

QUALITY_RANKS: dict[str, float] = {
    "Grade A": 4.0,
    "Industrial Standard": 3.5,
    "Grade B": 3.0,
    "Grade C": 2.0,
}

# Cross-category industrial symbiosis compatibility scores (0-100 baseline)
SYMBIOSIS_CATEGORY_MATRIX: dict[tuple[str, str], float] = {
    ("Coal & Combustion Ash", "Construction & Mineral Waste"): 82.0,
    ("Metallurgical Slag & Dross", "Construction & Mineral Waste"): 86.0,
    ("Biomass & Agro-Industrial Waste", "Coal & Combustion Ash"): 65.0,
    ("Scrap Metals & Foundry Sand", "Metallurgical Slag & Dross"): 70.0,
    ("Scrap Metals & Foundry Sand", "Construction & Mineral Waste"): 68.0,
    ("Chemical & Process By-products", "Construction & Mineral Waste"): 55.0,
}

COMPATIBLE_PHYSICAL_FORMS: dict[str, set[str]] = {
    "powder": {"powder", "ash", "fine powder", "dry ash"},
    "ash": {"ash", "powder", "fine powder", "dry ash"},
    "granular": {"granular", "slag", "aggregate", "pellet", "flakes"},
    "slag": {"slag", "granular", "aggregate"},
    "aggregate": {"aggregate", "slag", "granular", "crushed"},
    "pellet": {"pellet", "granular", "flakes", "regrind"},
    "regrind": {"regrind", "flakes", "pellet", "granular"},
    "flakes": {"flakes", "regrind", "pellet"},
    "solid scrap": {"solid scrap", "turnings", "scrap", "bales"},
    "liquid": {"liquid", "slurry", "solution"},
    "sludge": {"sludge", "cake", "slurry"},
}


def _safe_json(val: Any) -> dict[str, Any]:
    if isinstance(val, dict):
        return val
    if isinstance(val, str) and val.strip():
        try:
            parsed = json.loads(val)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def _tfidf_similarity(text_a: str, text_b: str) -> float:
    """Compute character/word n-gram TF-IDF cosine similarity (0.0 to 1.0)."""
    a = (text_a or "").strip().lower()
    b = (text_b or "").strip().lower()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    try:
        vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
        matrix = vectorizer.fit_transform([a, b])
        sim = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
        return max(0.0, min(1.0, sim))
    except ValueError:
        return 0.0


def _score_material(req: dict[str, Any], waste: dict[str, Any]) -> tuple[float, str]:
    req_cat = (req.get("category") or "").strip()
    waste_cat = (waste.get("category") or "").strip()
    req_mat = (req.get("required_material") or "").strip()
    waste_mat = (waste.get("material_name") or "").strip()

    if req_cat == waste_cat:
        cat_base = 75.0
        cat_note = f"Exact category match ({waste_cat})"
    else:
        pair = (waste_cat, req_cat)
        rev_pair = (req_cat, waste_cat)
        cat_base = SYMBIOSIS_CATEGORY_MATRIX.get(pair) or SYMBIOSIS_CATEGORY_MATRIX.get(rev_pair) or 20.0
        cat_note = (
            f"Cross-category industrial symbiosis ({waste_cat} -> {req_cat})"
            if cat_base >= 55.0
            else f"Category mismatch ({waste_cat} vs {req_cat})"
        )

    name_sim = _tfidf_similarity(req_mat, waste_mat)
    # Token overlap boost for common industrial terms (e.g., "Fly Ash", "HDPE", "Slag")
    req_tokens = {t for t in req_mat.lower().replace("-", " ").split() if len(t) > 2}
    waste_tokens = {t for t in waste_mat.lower().replace("-", " ").split() if len(t) > 2}
    overlap = len(req_tokens & waste_tokens) / max(1, len(req_tokens))
    lexical_score = max(name_sim, overlap)

    score = min(100.0, round(cat_base + 25.0 * lexical_score, 2))
    if req_cat != waste_cat and cat_base < 40.0:
        score = min(score, 45.0)
    return score, f"{cat_note}; material alignment {round(lexical_score * 100)}%"


def _score_quality(req: dict[str, Any], waste: dict[str, Any]) -> tuple[float, str]:
    min_grade = req.get("min_quality_grade") or "Grade B"
    actual_grade = waste.get("quality_grade") or "Grade B"
    req_rank = QUALITY_RANKS.get(min_grade, 3.0)
    waste_rank = QUALITY_RANKS.get(actual_grade, 3.0)
    diff = waste_rank - req_rank

    if diff >= 0.5:
        return 100.0, f"Exceeds quality requirement ({actual_grade} vs min {min_grade})"
    if diff >= 0.0:
        return 92.0, f"Meets quality requirement ({actual_grade})"
    if diff >= -0.5:
        return 74.0, f"Slightly below minimum grade ({actual_grade} vs {min_grade})"
    if diff >= -1.0:
        return 55.0, f"One grade tier below target ({actual_grade} vs {min_grade})"
    return 25.0, f"Quality gap ({actual_grade} vs min {min_grade})"


def _score_quantity(req: dict[str, Any], waste: dict[str, Any]) -> tuple[float, str]:
    req_qty = float(req.get("required_quantity_tons") or 0.0)
    avail_qty = float(waste.get("quantity_tons") or 0.0)
    if req_qty <= 0 or avail_qty <= 0:
        return 0.0, "Insufficient quantity data"

    ratio = avail_qty / req_qty
    if ratio >= 1.0:
        if ratio <= 3.0:
            return 100.0, f"Full requirement covered ({avail_qty:,.1f} t available for {req_qty:,.1f} t needed)"
        return 92.0, f"Ample surplus stock ({avail_qty:,.1f} t available; partial allocation possible)"
    if ratio >= 0.5:
        score = round(60.0 + 40.0 * ratio, 2)
        return score, f"Covers {round(ratio * 100)}% of demand ({avail_qty:,.1f} / {req_qty:,.1f} t)"
    score = round(max(15.0, 120.0 * ratio), 2)
    return score, f"Partial batch ({avail_qty:,.1f} t covers {round(ratio * 100)}% of {req_qty:,.1f} t)"


def _score_location(distance_km: float) -> tuple[float, str]:
    if distance_km <= 50.0:
        score = 100.0
    elif distance_km <= 150.0:
        score = 100.0 - ((distance_km - 50.0) / 100.0) * 14.0
    elif distance_km <= 350.0:
        score = 86.0 - ((distance_km - 150.0) / 200.0) * 18.0
    elif distance_km <= 750.0:
        score = 68.0 - ((distance_km - 350.0) / 400.0) * 26.0
    elif distance_km <= 1400.0:
        score = 42.0 - ((distance_km - 750.0) / 650.0) * 24.0
    else:
        score = 15.0
    score = round(max(10.0, min(100.0, score)), 2)
    if distance_km <= 100.0:
        note = f"High proximity (~{distance_km:.0f} km road corridor)"
    elif distance_km <= 400.0:
        note = f"Regional haul (~{distance_km:.0f} km road distance)"
    else:
        note = f"Long-haul route (~{distance_km:.0f} km road distance)"
    return score, note


def _score_properties(
    req: dict[str, Any],
    waste: dict[str, Any],
    delivered_per_ton: float,
) -> tuple[float, str]:
    notes: list[str] = []
    sub_scores: list[float] = []

    # 1. Physical form fit
    pref_form = (req.get("preferred_form") or "").strip().lower()
    actual_form = (waste.get("physical_form") or "").strip().lower()
    if pref_form:
        if pref_form == actual_form:
            sub_scores.append(100.0)
            notes.append(f"exact form ({waste.get('physical_form')})")
        elif actual_form in COMPATIBLE_PHYSICAL_FORMS.get(pref_form, set()):
            sub_scores.append(80.0)
            notes.append(f"compatible form ({waste.get('physical_form')})")
        else:
            sub_scores.append(45.0)
            notes.append(f"different form ({waste.get('physical_form')} vs {req.get('preferred_form')})")

    # 2. Structured physicochemical thresholds
    desired = _safe_json(req.get("desired_properties_json"))
    actual = _safe_json(waste.get("properties_json"))
    constraint_checks = 0
    constraint_passes = 0.0

    for key, target in desired.items():
        if not isinstance(target, (int, float)):
            continue
        if key.startswith("min_"):
            prop_key = key[4:]
            if prop_key in actual and isinstance(actual[prop_key], (int, float)):
                constraint_checks += 1
                if float(actual[prop_key]) >= float(target):
                    constraint_passes += 1.0
                else:
                    ratio = max(0.0, float(actual[prop_key]) / max(1e-6, float(target)))
                    constraint_passes += max(0.25, ratio * 0.8)
        elif key.startswith("max_"):
            prop_key = key[4:]
            if prop_key in actual and isinstance(actual[prop_key], (int, float)):
                constraint_checks += 1
                if float(actual[prop_key]) <= float(target):
                    constraint_passes += 1.0
                else:
                    ratio = max(0.0, float(target) / max(1e-6, float(actual[prop_key])))
                    constraint_passes += max(0.25, ratio * 0.8)

    if constraint_checks > 0:
        spec_score = round((constraint_passes / constraint_checks) * 100.0, 2)
        sub_scores.append(spec_score)
        notes.append(f"{constraint_checks} technical spec check(s) scored {spec_score:.0f}%")

    # 3. Textual property similarity
    desired_text = " ".join(f"{k} {v}" for k, v in desired.items())
    actual_text = (waste.get("properties_summary") or "") + " " + " ".join(f"{k} {v}" for k, v in actual.items())
    if desired_text.strip() and actual_text.strip():
        prop_sim = _tfidf_similarity(desired_text, actual_text)
        sub_scores.append(round(55.0 + 45.0 * prop_sim, 2))

    # 4. Budget feasibility (delivered cost per ton vs max budget)
    max_budget = float(req.get("max_budget_inr_per_ton") or 0.0)
    if max_budget > 0:
        if delivered_per_ton <= max_budget:
            sub_scores.append(100.0)
            notes.append("within delivered budget")
        elif delivered_per_ton <= max_budget * 1.25:
            sub_scores.append(65.0)
            notes.append("marginally above delivered budget")
        else:
            sub_scores.append(30.0)
            notes.append("exceeds target delivered budget")

    if not sub_scores:
        return 75.0, "Standard industrial specification profile"

    final_prop = round(sum(sub_scores) / len(sub_scores), 2)
    return final_prop, "; ".join(notes) if notes else "Physicochemical profile evaluated"


def score_candidate(
    requirement: dict[str, Any],
    waste_material: dict[str, Any],
    transport_rate_per_ton_km: float | None = None,
) -> dict[str, Any]:
    """Compute explainable compatibility score, cost estimates, and environmental impact."""
    req_qty = float(requirement.get("required_quantity_tons") or 0.0)
    avail_qty = float(waste_material.get("quantity_tons") or 0.0)
    exchange_qty = round(min(req_qty, avail_qty), 2) if req_qty > 0 and avail_qty > 0 else 1.0

    distance_km = estimate_road_distance_km(
        origin_city=waste_material.get("location_city") or "",
        origin_state=waste_material.get("location_state") or "",
        dest_city=requirement.get("preferred_city") or "",
        dest_state=requirement.get("preferred_state") or "",
        origin_lat=waste_material.get("latitude"),
        origin_lon=waste_material.get("longitude"),
        dest_lat=requirement.get("latitude"),
        dest_lon=requirement.get("longitude"),
    )

    conv_price = float(requirement.get("conventional_price_inr_per_ton") or 0.0)
    alt_price = float(waste_material.get("unit_price_inr_per_ton") or 0.0)
    savings = calculate_economic_savings(
        quantity_tons=exchange_qty,
        conventional_price_per_ton=conv_price,
        alternative_price_per_ton=alt_price,
        distance_km=distance_km,
        transport_rate_per_ton_km=transport_rate_per_ton_km,
    )
    delivered_per_ton = (
        savings["estimated_total_alternative_cost_inr"] / exchange_qty if exchange_qty > 0 else alt_price
    )

    mat_score, mat_note = _score_material(requirement, waste_material)
    qual_score, qual_note = _score_quality(requirement, waste_material)
    qty_score, qty_note = _score_quantity(requirement, waste_material)
    loc_score, loc_note = _score_location(distance_km)
    prop_score, prop_note = _score_properties(requirement, waste_material, delivered_per_ton)

    total_score = round(
        WEIGHTS["material"] * mat_score
        + WEIGHTS["quality"] * qual_score
        + WEIGHTS["quantity"] * qty_score
        + WEIGHTS["location"] * loc_score
        + WEIGHTS["property"] * prop_score,
        2,
    )

    impact = calculate_environmental_impact(
        quantity_tons=exchange_qty,
        category=waste_material.get("category") or requirement.get("category") or "",
        impact_status="potential",
        transport_distance_km=distance_km,
    )

    explanation = (
        f"Score {total_score:.1f}% — {mat_note}. {qual_note}. {qty_note}. "
        f"{loc_note}. Property & budget fit: {prop_note}. "
        f"Estimated net savings: ₹{savings['estimated_net_savings_inr']:,.0f} "
        f"({savings['estimated_savings_pct']:.1f}%)."
    )

    return {
        "requirement_id": requirement.get("id"),
        "waste_material_id": waste_material.get("id"),
        "material_name": waste_material.get("material_name"),
        "category": waste_material.get("category"),
        "quality_grade": waste_material.get("quality_grade"),
        "physical_form": waste_material.get("physical_form"),
        "available_quantity_tons": avail_qty,
        "matchable_quantity_tons": exchange_qty,
        "unit_price_inr_per_ton": alt_price,
        "supplier_industry_id": waste_material.get("industry_id"),
        "supplier_industry_name": waste_material.get("industry_name", ""),
        "supplier_city": waste_material.get("location_city"),
        "supplier_state": waste_material.get("location_state"),
        "compatibility_score": total_score,
        "breakdown": {
            "material_score": mat_score,
            "quality_score": qual_score,
            "quantity_score": qty_score,
            "location_score": loc_score,
            "property_score": prop_score,
        },
        "weights": WEIGHTS,
        "estimated_distance_km": distance_km,
        "economics": savings,
        "environmental_impact": impact,
        "explanation": explanation,
        "scoring_method": "Weighted Multi-Criteria Compatibility + TF-IDF Material Similarity Engine",
    }


def rank_matches(
    requirement: dict[str, Any],
    waste_materials: list[dict[str, Any]],
    top_n: int = 3,
    transport_rate_per_ton_km: float | None = None,
) -> dict[str, Any]:
    """Score, rank, and return top N compatible waste streams for a requirement."""
    req_industry_id = requirement.get("industry_id")
    eligible = [
        w
        for w in waste_materials
        if (w.get("availability_status") or "available") == "available"
        and float(w.get("quantity_tons") or 0) > 0
        and (req_industry_id is None or w.get("industry_id") != req_industry_id)
    ]

    scored = [
        score_candidate(requirement, w, transport_rate_per_ton_km=transport_rate_per_ton_km)
        for w in eligible
    ]
    scored.sort(
        key=lambda item: (
            item["compatibility_score"],
            item["economics"]["estimated_net_savings_inr"],
        ),
        reverse=True,
    )

    for idx, item in enumerate(scored, start=1):
        item["rank_position"] = idx

    return {
        "requirement": requirement,
        "algorithm": "Weighted Multi-Criteria Compatibility + TF-IDF Material Similarity Engine",
        "weights_pct": {k: int(v * 100) for k, v in WEIGHTS.items()},
        "total_candidates_evaluated": len(scored),
        "top_recommendations": scored[:top_n],
        "all_ranked_matches": scored[:15],
    }
