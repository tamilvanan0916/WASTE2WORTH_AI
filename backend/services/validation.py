"""Input validation and sanitization helpers for WASTE2WORTH AI."""

from __future__ import annotations

import json
import re
from typing import Any

ALLOWED_ROLES = {"waste_generator", "resource_seeker", "admin"}
ALLOWED_QUALITY_GRADES = {"Grade A", "Grade B", "Grade C", "Industrial Standard"}
ALLOWED_WASTE_STATUSES = {"available", "reserved", "allocated", "exhausted"}
ALLOWED_REQUIREMENT_STATUSES = {"open", "matched", "fulfilled", "closed"}
ALLOWED_EXCHANGE_STATUSES = {
    "pending",
    "accepted",
    "in_transit",
    "completed",
    "rejected",
    "cancelled",
}

MATERIAL_CATEGORIES = [
    "Coal & Combustion Ash",
    "Metallurgical Slag & Dross",
    "Biomass & Agro-Industrial Waste",
    "Industrial Plastics & Polymers",
    "Scrap Metals & Foundry Sand",
    "Construction & Mineral Waste",
    "Chemical & Process By-products",
]

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_PINCODE_RE = re.compile(r"^\d{6}$")
_PHONE_RE = re.compile(r"^[+\d\-\s()]{7,20}$")


def clean_str(value: Any, max_len: int = 255) -> str:
    """Strip whitespace and cap string length safely."""
    if value is None:
        return ""
    return str(value).strip()[:max_len]


def validate_email(email: Any) -> str:
    """Validate and normalize an email address."""
    cleaned = clean_str(email, 160).lower()
    if not cleaned or not _EMAIL_RE.match(cleaned):
        raise ValueError("Please provide a valid email address.")
    return cleaned


def validate_password(password: Any) -> str:
    """Ensure password meets minimum non-whitespace security length."""
    if not isinstance(password, str) or len(password.strip()) < 6:
        raise ValueError("Password must be at least 6 non-whitespace characters long.")
    return password


def validate_role(role: Any, allow_admin: bool = False) -> str:
    """Validate user role against allowed options."""
    cleaned = clean_str(role, 40).lower()
    if cleaned not in ALLOWED_ROLES:
        raise ValueError(f"Invalid role '{cleaned}'. Allowed: {', '.join(sorted(ALLOWED_ROLES))}.")
    if cleaned == "admin" and not allow_admin:
        raise ValueError("Public self-registration as administrator is not permitted.")
    return cleaned


def validate_positive_float(value: Any, field_name: str, allow_zero: bool = False) -> float:
    """Parse and validate a positive (or non-negative) numeric value."""
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a valid number.") from exc
    if allow_zero and num < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    if not allow_zero and num <= 0:
        raise ValueError(f"{field_name} must be greater than zero.")
    return round(num, 2)


def validate_pincode(pincode: Any) -> str:
    """Validate a 6-digit Indian postal pincode."""
    cleaned = clean_str(pincode, 16)
    if not _PINCODE_RE.match(cleaned):
        raise ValueError("Pincode must be a 6-digit number.")
    return cleaned


def validate_phone(phone: Any) -> str:
    """Validate contact phone number format."""
    cleaned = clean_str(phone, 30)
    if not _PHONE_RE.match(cleaned):
        raise ValueError("Please enter a valid contact phone number (7-20 digits/characters).")
    return cleaned


def validate_choice(value: Any, allowed: set[str], field_name: str, default: str | None = None) -> str:
    """Validate a categorical value against an allowed set."""
    cleaned = clean_str(value, 100)
    if not cleaned and default is not None:
        return default
    if cleaned not in allowed:
        raise ValueError(f"Invalid {field_name}: '{cleaned}'. Allowed values: {', '.join(sorted(allowed))}.")
    return cleaned


def parse_properties_json(raw: Any) -> dict[str, Any]:
    """Parse JSON string or dict into a clean dictionary of material properties."""
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return {str(k).strip(): v for k, v in raw.items() if str(k).strip()}
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError("Properties must be valid JSON key-value pairs.") from exc
        if not isinstance(parsed, dict):
            raise ValueError("Properties JSON must represent an object/dictionary.")
        return {str(k).strip(): v for k, v in parsed.items() if str(k).strip()}
    raise ValueError("Unsupported format for material properties.")
