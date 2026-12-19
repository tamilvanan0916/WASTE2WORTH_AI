"""Session authentication and role-based access control decorators."""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from flask import jsonify, session

from backend.database import fetch_one


def get_current_user() -> dict[str, Any] | None:
    """Return active authenticated user from session (excluding password_hash)."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    user = fetch_one(
        """
        SELECT u.id, u.full_name, u.email, u.role, u.phone, u.is_active, u.created_at,
               i.id AS industry_id, i.industry_name, i.industry_type, i.city, i.state
        FROM users u
        LEFT JOIN industries i ON i.user_id = u.id
        WHERE u.id = %s
        LIMIT 1
        """,
        (user_id,),
    )
    if not user or not user.get("is_active"):
        session.clear()
        return None
    return user


def mask_public_contact(row: dict[str, Any], is_authenticated: bool) -> dict[str, Any]:
    """Mask facility contact PII and street address for unauthenticated requests."""
    result = dict(row)
    if is_authenticated:
        result["contact_masked"] = False
        return result
    if "contact_person" in result:
        result["contact_person"] = "Verified Facility Contact (Sign in to view)"
    if "contact_email" in result:
        result["contact_email"] = "Sign in to view email"
    if "contact_phone" in result:
        result["contact_phone"] = "Sign in to view phone"
    if "address" in result:
        result["address"] = "Industrial Zone (Sign in for street address)"
    result["contact_masked"] = True
    return result


def login_required(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Require an active authenticated session."""

    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        user = get_current_user()
        if not user:
            return jsonify({"error": "Authentication required. Please log in."}), 401
        return fn(*args, user=user, **kwargs)

    return wrapper


def roles_required(*allowed_roles: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Require an authenticated user whose role is in allowed_roles."""

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            user = get_current_user()
            if not user:
                return jsonify({"error": "Authentication required. Please log in."}), 401
            if user["role"] not in allowed_roles:
                return (
                    jsonify(
                        {
                            "error": (
                                f"Access denied for role '{user['role']}'. "
                                f"Required: {', '.join(allowed_roles)}."
                            )
                        }
                    ),
                    403,
                )
            return fn(*args, user=user, **kwargs)

        return wrapper

    return decorator
