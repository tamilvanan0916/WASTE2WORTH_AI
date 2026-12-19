"""Authentication and session management API routes."""

from __future__ import annotations

from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from backend.auth_utils import get_current_user, login_required
from backend.database import execute_write, fetch_one
from backend.services.validation import (
    clean_str,
    validate_email,
    validate_password,
    validate_phone,
    validate_pincode,
    validate_role,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/register")
def register():
    """Register a new user account (waste_generator or resource_seeker) and optional industry."""
    payload = request.get_json(silent=True) or {}
    try:
        full_name = clean_str(payload.get("full_name"), 120)
        if len(full_name) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        email = validate_email(payload.get("email"))
        password = validate_password(payload.get("password"))
        role = validate_role(payload.get("role", "waste_generator"), allow_admin=False)
        phone_raw = clean_str(payload.get("phone"), 30)
        phone = validate_phone(phone_raw) if phone_raw else None
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    existing = fetch_one("SELECT id FROM users WHERE email = %s", (email,))
    if existing:
        return jsonify({"error": "An account with this email already exists."}), 409

    password_hash = generate_password_hash(password)
    user_id = execute_write(
        """
        INSERT INTO users (full_name, email, password_hash, role, phone)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (full_name, email, password_hash, role, phone),
    )

    # Optional inline industry creation during sign-up if provided
    industry_payload = payload.get("industry")
    if isinstance(industry_payload, dict) and clean_str(industry_payload.get("industry_name")):
        try:
            ind_name = clean_str(industry_payload.get("industry_name"), 180)
            ind_type = clean_str(industry_payload.get("industry_type"), 120) or "Manufacturing"
            address = clean_str(industry_payload.get("address"), 255)
            city = clean_str(industry_payload.get("city"), 100)
            state = clean_str(industry_payload.get("state"), 100)
            pincode = validate_pincode(industry_payload.get("pincode"))
            contact_person = clean_str(industry_payload.get("contact_person"), 120) or full_name
            contact_email = validate_email(industry_payload.get("contact_email") or email)
            contact_phone = validate_phone(industry_payload.get("contact_phone") or phone or "9876543210")
            if not (ind_name and address and city and state):
                raise ValueError("Complete industry address, city, and state are required.")
            execute_write(
                """
                INSERT INTO industries
                (user_id, industry_name, industry_type, address, city, state, pincode,
                 contact_person, contact_email, contact_phone)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    ind_name,
                    ind_type,
                    address,
                    city,
                    state,
                    pincode,
                    contact_person,
                    contact_email,
                    contact_phone,
                ),
            )
        except ValueError as exc:
            # Clean up user if inline industry validation failed
            execute_write("DELETE FROM users WHERE id = %s", (user_id,), return_lastrowid=False)
            return jsonify({"error": str(exc)}), 400

    session.clear()
    session.permanent = True
    session["user_id"] = user_id
    session["role"] = role

    user = get_current_user()
    return jsonify({"message": "Registration successful.", "user": user}), 201


@auth_bp.post("/login")
def login():
    """Authenticate user credentials and create a secure session."""
    payload = request.get_json(silent=True) or {}
    try:
        email = validate_email(payload.get("email"))
        password = payload.get("password") or ""
        if not isinstance(password, str) or not password:
            raise ValueError("Password is required.")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    user_row = fetch_one(
        """
        SELECT id, full_name, email, password_hash, role, is_active
        FROM users
        WHERE email = %s
        LIMIT 1
        """,
        (email,),
    )
    if not user_row or not check_password_hash(user_row["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401
    if not user_row.get("is_active"):
        return jsonify({"error": "This account is deactivated."}), 403

    session.clear()
    session.permanent = True
    session["user_id"] = user_row["id"]
    session["role"] = user_row["role"]

    user = get_current_user()
    return jsonify({"message": "Login successful.", "user": user}), 200


@auth_bp.post("/logout")
def logout():
    """Clear current user session."""
    session.clear()
    return jsonify({"message": "Logged out successfully."}), 200


@auth_bp.get("/me")
@login_required
def me(user: dict):
    """Return currently authenticated user profile and linked industry."""
    return jsonify({"user": user}), 200


@auth_bp.put("/profile")
@login_required
def update_profile(user: dict):
    """Update authenticated user's name, phone, or password."""
    payload = request.get_json(silent=True) or {}
    try:
        full_name = clean_str(payload.get("full_name"), 120) or user["full_name"]
        phone_raw = clean_str(payload.get("phone"), 30)
        phone = validate_phone(phone_raw) if phone_raw else user.get("phone")

        new_password = payload.get("new_password")
        if new_password:
            validate_password(new_password)
            new_hash = generate_password_hash(new_password)
            execute_write(
                "UPDATE users SET full_name = %s, phone = %s, password_hash = %s WHERE id = %s",
                (full_name, phone, new_hash, user["id"]),
                return_lastrowid=False,
            )
        else:
            execute_write(
                "UPDATE users SET full_name = %s, phone = %s WHERE id = %s",
                (full_name, phone, user["id"]),
                return_lastrowid=False,
            )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    updated = get_current_user()
    return jsonify({"message": "Profile updated successfully.", "user": updated}), 200
