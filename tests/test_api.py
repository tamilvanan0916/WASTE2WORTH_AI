"""Integration tests for MySQL connectivity, RBAC security, API endpoints, and full 11-step user journey."""

from __future__ import annotations

import uuid

import pytest

from backend.app import create_app
from backend.database import check_database_health, execute_write, fetch_one


@pytest.fixture(scope="module")
def app():
    return create_app(auto_init_db=False)


def test_database_connectivity_and_seed_volume(app):
    health = check_database_health()
    assert health["connected"] is True
    assert health["database"] == "waste2worth_db"

    ind_count = fetch_one("SELECT COUNT(*) AS cnt FROM industries")["cnt"]
    waste_count = fetch_one("SELECT COUNT(*) AS cnt FROM waste_materials")["cnt"]
    cat_count = fetch_one("SELECT COUNT(DISTINCT category) AS cnt FROM waste_materials")["cnt"]

    assert ind_count >= 20
    assert waste_count >= 100
    assert cat_count >= 5


def test_health_and_unauthenticated_protection(app):
    client = app.test_client()
    res_health = client.get("/api/health")
    assert res_health.status_code == 200
    assert res_health.get_json()["database"]["connected"] is True

    res_me = client.get("/api/auth/me")
    assert res_me.status_code == 401

    res_dash = client.get("/api/dashboard/summary")
    assert res_dash.status_code == 401


    # Whitespace-only password must be rejected
    res_ws = client.post(
        "/api/auth/register",
        json={
            "full_name": "Whitespace User",
            "email": "ws_reject@test.demo",
            "password": "      ",
            "role": "waste_generator",
        },
    )
    assert res_ws.status_code == 400


def test_public_contact_masking_and_auth_unmasking(app):
    anon = app.test_client()

    # Unauthenticated marketplace & industry endpoints must mask contact PII
    res_w_list = anon.get("/api/waste?status=available")
    assert res_w_list.status_code == 200
    first_w = res_w_list.get_json()["waste_materials"][0]
    assert first_w["contact_masked"] is True
    assert "@" not in first_w["contact_email"]
    assert "+91" not in first_w["contact_phone"]

    res_w_one = anon.get("/api/waste/1")
    assert res_w_one.status_code == 200
    w_one = res_w_one.get_json()["waste_material"]
    assert w_one["contact_masked"] is True
    assert "@" not in w_one["contact_email"]

    res_ind_list = anon.get("/api/industries")
    assert res_ind_list.status_code == 200
    first_ind = res_ind_list.get_json()["industries"][0]
    assert first_ind["contact_masked"] is True
    assert "@" not in first_ind["contact_email"]

    # Authenticated users receive full unmasked facility contact details
    auth = app.test_client()
    r_login = auth.post("/api/auth/login", json={"email": "seeker@waste2worth.demo", "password": "Demo@1234"})
    assert r_login.status_code == 200
    res_w_auth = auth.get("/api/waste/1")
    assert res_w_auth.status_code == 200
    w_auth = res_w_auth.get_json()["waste_material"]
    assert w_auth["contact_masked"] is False
    assert "@" in w_auth["contact_email"]


def test_demo_login_and_dashboard_data(app):
    client = app.test_client()
    res_login = client.post(
        "/api/auth/login",
        json={"email": "seeker@waste2worth.demo", "password": "Demo@1234"},
    )
    assert res_login.status_code == 200
    user = res_login.get_json()["user"]
    assert user["role"] == "resource_seeker"
    assert "password_hash" not in user

    res_dash = client.get("/api/dashboard/summary")
    assert res_dash.status_code == 200
    kpis = res_dash.get_json()["kpis"]
    assert kpis["registered_industries"] >= 20
    assert kpis["total_waste_records"] >= 100

    # Role restriction check: resource seeker cannot register waste material
    res_forbidden = client.post(
        "/api/waste",
        json={
            "material_name": "Unauthorized Test Ash",
            "category": "Coal & Combustion Ash",
            "quantity_tons": 10,
            "quality_grade": "Grade A",
            "physical_form": "Powder",
            "location_city": "Pune",
            "location_state": "Maharashtra",
        },
    )
    assert res_forbidden.status_code == 403


def test_complete_end_to_end_11_step_user_journey(app):
    """Verify full user journey from registration -> waste -> requirement -> AI match -> exchange -> verified impact."""
    tag = uuid.uuid4().hex[:8]
    gen_email = f"gen_{tag}@test.demo"
    seek_email = f"seek_{tag}@test.demo"

    gen_client = app.test_client()
    seek_client = app.test_client()

    created_user_ids: list[int] = []
    created_waste_id: int | None = None
    created_req_id: int | None = None
    created_exchange_id: int | None = None

    try:
        # STEP 1: Waste Generator registers and logs in + registers industry
        r_reg_gen = gen_client.post(
            "/api/auth/register",
            json={
                "full_name": "Test Generator",
                "email": gen_email,
                "password": "Password123",
                "role": "waste_generator",
                "phone": "+91-9811111111",
            },
        )
        assert r_reg_gen.status_code == 201
        gen_user_id = r_reg_gen.get_json()["user"]["id"]
        created_user_ids.append(gen_user_id)

        # Ensure password stored hashed in MySQL, never plaintext
        db_user = fetch_one("SELECT password_hash FROM users WHERE id = %s", (gen_user_id,))
        assert db_user["password_hash"] != "Password123"

        r_ind_gen = gen_client.post(
            "/api/industries",
            json={
                "industry_name": f"Test Thermal {tag}",
                "industry_type": "Thermal Power",
                "address": "Plot 10, MIDC",
                "city": "Pune",
                "state": "Maharashtra",
                "pincode": "411026",
                "contact_person": "Test Generator",
                "contact_email": gen_email,
                "contact_phone": "+91-9811111111",
            },
        )
        assert r_ind_gen.status_code == 201

        # STEP 2: Waste Generator registers available industrial waste + tests edit & search
        r_waste = gen_client.post(
            "/api/waste",
            json={
                "material_name": f"Test Fly Ash {tag}",
                "category": "Coal & Combustion Ash",
                "quantity_tons": 200,
                "quality_grade": "Grade A",
                "physical_form": "Powder",
                "properties_json": {"purity_pct": 93.0, "moisture_pct": 1.0},
                "properties_summary": "High silica ESP fly ash",
                "unit_price_inr_per_ton": 600,
                "location_city": "Pune",
                "location_state": "Maharashtra",
                "pincode": "411026",
                "availability_status": "available",
            },
        )
        assert r_waste.status_code == 201
        created_waste_id = r_waste.get_json()["waste_material"]["id"]

        r_search = gen_client.get(f"/api/waste?search={tag}")
        assert r_search.status_code == 200
        assert any(w["id"] == created_waste_id for w in r_search.get_json()["waste_materials"])

        # STEP 3: Resource Seeker registers, sets up industry, and adds material requirement
        r_reg_seek = seek_client.post(
            "/api/auth/register",
            json={
                "full_name": "Test Seeker",
                "email": seek_email,
                "password": "Password123",
                "role": "resource_seeker",
                "phone": "+91-9822222222",
            },
        )
        assert r_reg_seek.status_code == 201
        created_user_ids.append(r_reg_seek.get_json()["user"]["id"])

        r_ind_seek = seek_client.post(
            "/api/industries",
            json={
                "industry_name": f"Test Eco Bricks {tag}",
                "industry_type": "Green Cement",
                "address": "Plot 22, MIDC",
                "city": "Pune",
                "state": "Maharashtra",
                "pincode": "411026",
                "contact_person": "Test Seeker",
                "contact_email": seek_email,
                "contact_phone": "+91-9822222222",
            },
        )
        assert r_ind_seek.status_code == 201

        r_req = seek_client.post(
            "/api/requirements",
            json={
                "required_material": f"Test Fly Ash {tag}",
                "category": "Coal & Combustion Ash",
                "required_quantity_tons": 120,
                "min_quality_grade": "Grade B",
                "preferred_form": "Powder",
                "desired_properties_json": {"min_purity_pct": 85.0, "max_moisture_pct": 3.0},
                "max_budget_inr_per_ton": 1400,
                "conventional_price_inr_per_ton": 2650,
                "preferred_city": "Pune",
                "preferred_state": "Maharashtra",
            },
        )
        assert r_req.status_code == 201
        created_req_id = r_req.get_json()["requirement"]["id"]

        # STEP 4-8: Run AI Matching Engine and verify top 3 recommendations + costs + savings
        r_match = seek_client.post(
            f"/api/matching/run/{created_req_id}",
            json={"transport_rate_per_ton_km": 6.5},
        )
        assert r_match.status_code == 200
        match_data = r_match.get_json()
        top3 = match_data["top_recommendations"]
        assert len(top3) >= 1
        assert len(top3) <= 3
        assert top3[0]["waste_material_id"] == created_waste_id
        assert top3[0]["compatibility_score"] >= 90.0
        assert top3[0]["economics"]["is_estimate"] is True
        assert top3[0]["economics"]["estimated_net_savings_inr"] > 0

        # Cross-industry IDOR check: generator cannot link seeker's requirement_id
        r_idor_req = gen_client.post(
            "/api/exchanges",
            json={
                "waste_material_id": 1,
                "requirement_id": created_req_id,
                "requested_quantity_tons": 5,
            },
        )
        assert r_idor_req.status_code == 403

        # STEP 9: Submit exchange request
        r_ex = seek_client.post(
            "/api/exchanges",
            json={
                "waste_material_id": created_waste_id,
                "requirement_id": created_req_id,
                "requested_quantity_tons": 120,
                "transport_rate_per_ton_km": 6.5,
                "notes": "End-to-end automated verification",
            },
        )
        assert r_ex.status_code == 201
        created_exchange_id = r_ex.get_json()["exchange"]["id"]

        # STEP 10: Exchange appears in generator's dashboard/exchanges
        r_gen_ex = gen_client.get("/api/exchanges")
        assert r_gen_ex.status_code == 200
        assert any(e["id"] == created_exchange_id for e in r_gen_ex.get_json()["exchanges"])

        # Reject/cancel state transition guard: cannot complete an unaccepted (pending) exchange directly
        r_premature = gen_client.patch(
            f"/api/exchanges/{created_exchange_id}/status",
            json={"status": "completed"},
        )
        assert r_premature.status_code == 400

        # STEP 11: Supplier accepts and marks completed -> updates impact_records & waste stock
        r_acc = gen_client.patch(
            f"/api/exchanges/{created_exchange_id}/status",
            json={"status": "accepted"},
        )
        assert r_acc.status_code == 200

        r_comp = gen_client.patch(
            f"/api/exchanges/{created_exchange_id}/status",
            json={"status": "completed"},
        )
        assert r_comp.status_code == 200

        # Verify waste quantity reduced from 200 -> 80
        updated_waste = fetch_one("SELECT quantity_tons FROM waste_materials WHERE id = %s", (created_waste_id,))
        assert float(updated_waste["quantity_tons"]) == 80.0

        # Verify impact_records row created as verified_completed
        imp_row = fetch_one(
            "SELECT * FROM impact_records WHERE exchange_request_id = %s",
            (created_exchange_id,),
        )
        assert imp_row is not None
        assert imp_row["impact_status"] == "verified_completed"
        assert float(imp_row["reused_quantity_tons"]) == 120.0
        assert float(imp_row["co2e_saved_kg"]) > 0

        r_imp_dash = seek_client.get("/api/dashboard/impact")
        assert r_imp_dash.status_code == 200
        assert any(
            r["exchange_request_id"] == created_exchange_id
            for r in r_imp_dash.get_json()["verified_completed"]["records"]
        )
    finally:
        # Clean up test records so seeded demo database remains clean
        if created_exchange_id:
            execute_write("DELETE FROM impact_records WHERE exchange_request_id = %s", (created_exchange_id,), False)
            execute_write("DELETE FROM exchange_requests WHERE id = %s", (created_exchange_id,), False)
        if created_req_id:
            execute_write("DELETE FROM matching_results WHERE requirement_id = %s", (created_req_id,), False)
            execute_write("DELETE FROM material_requirements WHERE id = %s", (created_req_id,), False)
        if created_waste_id:
            execute_write("DELETE FROM waste_materials WHERE id = %s", (created_waste_id,), False)
        for uid in created_user_ids:
            execute_write("DELETE FROM users WHERE id = %s", (uid,), False)
