"""Tests for channel adapters, Baileys client, Gmail OAuth mock, alerts, and Approval Queue."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from app.config import Settings
from app.main import create_app
from app.services.alerts import AlertService, EventBus
from app.services.channels.baileys_client import BaileysSidecarClient
from app.services.channels.base import OutboundMessage
from app.services.channels.gmail_oauth import GmailOAuthClient, build_oauth_consent_url
from app.services.channels.social_dm import SocialDMAdapter
from app.services.channels.stubs import AndroidSmsStubAdapter, TelegramStubAdapter
from app.services.channels.whatsapp_click import build_wame_url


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


def test_wame_url_builder_strips_non_digits() -> None:
    url = build_wame_url("+91 (98765) 432-10", "Hi there! Want a website?")
    assert url.startswith("https://wa.me/919876543210?text=")
    assert "Hi%20there%21" in url


@pytest.mark.asyncio
async def test_social_dm_and_phase2_stubs() -> None:
    ig = SocialDMAdapter("instagram_dm")
    res = await ig.send(OutboundMessage(to="@my_bakery", body="Love your cakes!"))
    assert res.ok is True
    assert res.status == "draft"
    assert res.action_url == "https://www.instagram.com/my_bakery/"

    tg = await TelegramStubAdapter().send(OutboundMessage(to="@someone", body="Hi"))
    assert tg.ok is False
    assert tg.status == "stub"

    sms = await AndroidSmsStubAdapter().send(OutboundMessage(to="+919876543210", body="Hi"))
    assert sms.ok is False
    assert sms.status == "stub"


@pytest.mark.asyncio
async def test_gmail_oauth_consent_exchange_and_send() -> None:
    url = build_oauth_consent_url(
        client_id="cid-123",
        redirect_uri="http://127.0.0.1:8000/api/channels/gmail/oauth/callback",
        state="csrf-state",
    )
    assert "accounts.google.com/o/oauth2/v2/auth" in url
    assert "client_id=cid-123" in url
    assert "state=csrf-state" in url

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "acc-1", "refresh_token": "ref-1"})
        if request.url.path.endswith("/messages/send"):
            assert request.headers.get("Authorization") == "Bearer acc-1"
            body = json.loads(request.content.decode())
            assert "raw" in body
            return httpx.Response(200, json={"id": "gmail-msg-1", "threadId": "thr-1"})
        return httpx.Response(404)

    oauth = GmailOAuthClient(
        client_id="cid-123",
        client_secret="sec-123",
        redirect_uri="http://127.0.0.1:8000/api/channels/gmail/oauth/callback",
        transport=httpx.MockTransport(handler),
    )
    tokens = await oauth.exchange_code("auth-code-1")
    assert tokens["access_token"] == "acc-1"
    send_res = await oauth.send(
        OutboundMessage(to="lead@example.com", subject="Hello", body="Pitch text")
    )
    assert send_res.ok is True
    assert send_res.status == "sent"
    assert send_res.external_message_id == "gmail-msg-1"


@pytest.mark.asyncio
async def test_baileys_client_disabled_and_connected() -> None:
    disabled = BaileysSidecarClient(enabled=False)
    st = await disabled.get_status()
    assert st["state"] == "disabled"
    assert st["enabled"] is False
    send_disabled = await disabled.send(OutboundMessage(to="919876543210", body="Hi"))
    assert send_disabled.ok is False

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("X-Sidecar-Token") == "secret-tok"
        if request.url.path == "/status":
            return httpx.Response(
                200,
                json={"enabled": True, "state": "connected", "pairedPhone": "+919999999999"},
            )
        if request.url.path == "/send":
            return httpx.Response(200, json={"sent": True, "waMessageId": "wa-123"})
        return httpx.Response(404)

    enabled = BaileysSidecarClient(
        enabled=True,
        token="secret-tok",
        transport=httpx.MockTransport(handler),
    )
    st_ok = await enabled.get_status()
    assert st_ok["reachable"] is True
    assert st_ok["state"] == "connected"
    res = await enabled.send(OutboundMessage(to="919876543210", body="Hello"))
    assert res.ok is True
    assert res.external_message_id == "wa-123"


@pytest.mark.asyncio
async def test_alert_service_telegram_dispatch() -> None:
    called = {}

    def handler(request: httpx.Request) -> httpx.Response:
        called["url"] = str(request.url)
        called["body"] = json.loads(request.content.decode())
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    alerts = AlertService(EventBus(), transport=httpx.MockTransport(handler))
    res = await alerts.send_telegram_alert(
        "Approval Needed",
        "Check draft",
        bot_token="123:abc",
        chat_id="999",
    )
    assert res["ok"] is True
    assert "bot123:abc/sendMessage" in called["url"]
    assert called["body"]["chat_id"] == "999"


@pytest.mark.asyncio
async def test_channels_status_and_approval_queue_flow(client: httpx.AsyncClient) -> None:
    ch_resp = await client.get("/api/channels/status")
    assert ch_resp.status_code == 200
    ch_data = ch_resp.json()
    names = {c["name"] for c in ch_data["channels"]}
    assert {"gmail", "whatsapp_click", "linkedin_dm", "instagram_dm", "whatsapp_baileys", "telegram_stub", "sms_stub"} <= names
    assert "deferred" in ch_data["pstn_voice_note"].lower()

    # Alerts test endpoint works cleanly
    alert_resp = await client.post("/api/settings/alerts/test?channel=sse")
    assert alert_resp.status_code == 200
    assert alert_resp.json()["results"]["sse"]["ok"] is True

    # Create lead & draft a whatsapp_click message -> queued in approval_queue
    lead_resp = await client.post(
        "/api/leads",
        json={"business_name": "Metro Dental", "phone": "+919876500001"},
    )
    lead_id = lead_resp.json()["id"]

    draft_resp = await client.post(
        "/api/messages/draft",
        json={
            "lead_id": lead_id,
            "channel": "whatsapp_click",
            "body": "Hi Metro Dental, quick idea for your online bookings.",
        },
    )
    assert draft_resp.status_code == 201
    draft_data = draft_resp.json()
    assert draft_data["action_url"].startswith("https://wa.me/919876500001?text=")
    approval_id = draft_data["approval"]["id"]

    # Edit-approve flow
    edit_resp = await client.post(
        f"/api/approvals/{approval_id}/edit-approve",
        json={"body": "Hi Metro Dental, updated custom note!", "note": "Looks great"},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["approval"]["status"] == "edited_approved"
    assert edit_resp.json()["dispatch"]["action_url"].startswith("https://wa.me/919876500001?text=")

    # Draft another & reject it
    draft2 = await client.post(
        "/api/messages/draft",
        json={"lead_id": lead_id, "channel": "linkedin_dm", "body": "Second draft"},
    )
    approval2_id = draft2.json()["approval"]["id"]
    rej_resp = await client.post(
        f"/api/approvals/{approval2_id}/reject",
        json={"note": "Not a fit"},
    )
    assert rej_resp.status_code == 200
    assert rej_resp.json()["approval"]["status"] == "rejected"


@pytest.mark.asyncio
async def test_messages_draft_without_body_uses_sales_brain(client: httpx.AsyncClient) -> None:
    lead_resp = await client.post(
        "/api/leads",
        json={
            "business_name": "Kiran Sweets",
            "contact_name": "Kiran",
            "email": "kiran@sweets.example",
            "city": "Jaipur",
            "category": "Bakery & Sweets",
        },
    )
    assert lead_resp.status_code == 201
    lead_id = lead_resp.json()["id"]

    draft_resp = await client.post(
        "/api/messages/draft",
        json={"lead_id": lead_id, "channel": "gmail"},
    )
    assert draft_resp.status_code == 201
    data = draft_resp.json()
    assert data["message"]["body"].strip() != ""
    assert data["message"]["subject"].strip() != ""
    assert data["approval"] is not None
    assert data["approval"]["status"] == "pending"

