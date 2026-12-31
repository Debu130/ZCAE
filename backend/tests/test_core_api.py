"""Integration tests for M1 FastAPI core endpoints, auth, secrets vault, and CRUD."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from app.config import Settings
from app.main import create_app


@pytest_asyncio.fixture
async def client(tmp_path: Path) -> AsyncIterator[httpx.AsyncClient]:
    settings = Settings(
        data_dir=tmp_path / "data",
        db_path=tmp_path / "data" / "test.db",
        upload_dir=tmp_path / "data" / "uploads",
        master_key_path=tmp_path / "data" / ".master.key",
        dashboard_password="",
    )
    app = create_app(settings_override=settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as ac:
            yield ac


@pytest.mark.asyncio
async def test_health_and_seeded_services(client: httpx.AsyncClient) -> None:
    health_resp = await client.get("/api/health")
    assert health_resp.status_code == 200
    data = health_resp.json()
    assert data["status"] == "ok"
    assert data["db_status"] == "ok"
    assert data["db_journal_mode"] == "wal"
    assert data["seeded_services_count"] == 8
    assert data["outreach_paused"] is False
    assert isinstance(data["tesseract_available"], bool)

    services_resp = await client.get("/api/services")
    assert services_resp.status_code == 200
    services = services_resp.json()
    assert len(services) == 8
    slugs = {s["slug"] for s in services}
    assert slugs == {
        "website-development",
        "ai-chatbot-development",
        "ai-automation",
        "business-process-automation",
        "web-applications",
        "software-development",
        "digital-solutions",
        "online-monetization",
    }


@pytest.mark.asyncio
async def test_auth_enable_login_reject_and_logout(client: httpx.AsyncClient) -> None:
    # Initially passwordless
    status_resp = await client.get("/api/auth/status")
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["auth_enabled"] is False
    assert status_data["authenticated"] is True
    assert status_data["expose_warning"] is False
    assert status_data["allow_registration"] is True
    assert status_data["user"]["id"] == "default-admin"
    assert status_data["user"]["username"] == "admin"
    assert status_data["user"]["role"] == "admin"

    # Enable password
    enable_resp = await client.put("/api/auth/password", json={"new_password": "StrongPassword123!"})
    assert enable_resp.status_code == 200
    assert enable_resp.json()["auth_enabled"] is True

    # Logout clears cookie; protected endpoints must reject with 401
    await client.post("/api/auth/logout")
    unauth_resp = await client.get("/api/services")
    assert unauth_resp.status_code == 401

    # Wrong password rejected
    bad_login = await client.post("/api/auth/login", json={"password": "wrong"})
    assert bad_login.status_code == 401

    # Valid login sets cookie and returns Bearer token
    good_login = await client.post("/api/auth/login", json={"password": "StrongPassword123!"})
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]
    assert token

    # Cookie auth works
    authed_cookie = await client.get("/api/services")
    assert authed_cookie.status_code == 200

    # Logout then Bearer auth works
    await client.post("/api/auth/logout")
    authed_bearer = await client.get(
        "/api/services",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert authed_bearer.status_code == 200

    # Disable password requires current password
    disable_resp = await client.put(
        "/api/auth/password",
        json={"current_password": "StrongPassword123!", "disable": True},
    )
    assert disable_resp.status_code == 200
    assert disable_resp.json()["auth_enabled"] is False


@pytest.mark.asyncio
async def test_settings_secrets_encrypted_no_plaintext_leak(client: httpx.AsyncClient) -> None:
    secret_value = "gsk_live_super_secret_token_4242"
    put_resp = await client.put(
        "/api/settings/secrets",
        json={"secrets": {"groq_api_key": secret_value}},
    )
    assert put_resp.status_code == 200
    put_text = put_resp.text
    assert secret_value not in put_text
    put_json = put_resp.json()
    assert put_json["has_api_key"] is True
    assert put_json["secrets"]["groq_api_key"]["is_set"] is True
    assert put_json["secrets"]["groq_api_key"]["hint"] == "****4242"

    get_resp = await client.get("/api/settings")
    assert get_resp.status_code == 200
    assert secret_value not in get_resp.text
    get_json = get_resp.json()
    assert get_json["has_api_key"] is True
    assert get_json["secrets"]["groq_api_key"]["is_set"] is True
    assert get_json["secrets"]["groq_api_key"]["hint"] == "****4242"

    pause_resp = await client.post("/api/settings/pause", json={"paused": True, "reason": "Test pause"})
    assert pause_resp.status_code == 200
    assert pause_resp.json()["outreach_paused"] is True

    health_resp = await client.get("/api/health")
    assert health_resp.json()["outreach_paused"] is True


@pytest.mark.asyncio
async def test_service_and_lead_crud_and_opt_out(client: httpx.AsyncClient) -> None:
    # Create custom service
    create_svc = await client.post(
        "/api/services",
        json={
            "name": "Local SEO Retainer",
            "category": "Digital Solutions",
            "description": "Monthly Maps and local search growth.",
            "currency": "INR",
            "target_price": 15000,
            "floor_price": 10000,
            "max_discount_pct": 15,
            "delivery_time_days": 30,
        },
    )
    assert create_svc.status_code == 201
    svc_id = create_svc.json()["id"]
    assert create_svc.json()["is_custom"] is True

    # Update custom service
    upd_svc = await client.put(
        f"/api/services/{svc_id}",
        json={"target_price": 16000, "floor_price": 11000},
    )
    assert upd_svc.status_code == 200
    assert upd_svc.json()["target_price"] == 16000

    # Delete custom service
    del_svc = await client.delete(f"/api/services/{svc_id}")
    assert del_svc.status_code == 200
    assert del_svc.json()["action"] == "deleted"

    # Lead CRUD + dedup + opt-out
    create_lead = await client.post(
        "/api/leads",
        json={
            "business_name": "Sunrise Bakery",
            "contact_name": "Asha Verma",
            "email": "Asha@SunriseBakery.in",
            "phone": "+91 98765-43210",
            "city": "Pune",
            "category": "Bakery",
        },
    )
    assert create_lead.status_code == 201
    lead = create_lead.json()
    lead_id = lead["id"]
    assert lead["email_normalized"] == "asha@sunrisebakery.in"
    assert lead["phone_normalized"] == "919876543210"

    # Duplicate rejected with 409
    dup_lead = await client.post(
        "/api/leads",
        json={
            "business_name": "Sunrise Bakery Copy",
            "email": "asha@sunrisebakery.in",
        },
    )
    assert dup_lead.status_code == 409

    # List & filter
    list_resp = await client.get("/api/leads", params={"q": "Sunrise"})
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    # Opt-out
    opt_out_resp = await client.post(f"/api/leads/{lead_id}/opt-out", json={"reason": "Stop"})
    assert opt_out_resp.status_code == 200
    assert opt_out_resp.json()["do_not_contact"] is True
    assert opt_out_resp.json()["status"] == "opted_out"

    # Patch lead
    patch_resp = await client.patch(f"/api/leads/{lead_id}", json={"language": "hinglish", "language_override": True})
    assert patch_resp.status_code == 200
    assert patch_resp.json()["language"] == "hinglish"
    assert patch_resp.json()["language_override"] is True

    # Delete lead
    del_lead = await client.delete(f"/api/leads/{lead_id}")
    assert del_lead.status_code == 200
    assert del_lead.json()["deleted"] is True

    missing_lead = await client.get(f"/api/leads/{lead_id}")
    assert missing_lead.status_code == 404
