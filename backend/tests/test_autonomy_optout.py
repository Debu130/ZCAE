"""Tests for deterministic opt-out detection, autonomy routing, rate warnings, and inbound simulation."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from app.config import Settings
from app.main import create_app
from app.services.autonomy import detect_opt_out, evaluate_rate_warning, route_outbound_action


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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Please STOP emailing me.", True),
        ("stop", True),
        ("stop.", True),
        ("please stop", True),
        ("stop emailing me", True),
        ("spam", True),
        ("this is spam", True),
        ("mark as spam", True),
        ("Unsubscribe me from this list", True),
        ("Remove me immediately", True),
        ("Do not contact again", True),
        ("Not interested right now", True),
        ("Bhai please band karo messages", True),
        ("Humein mat bhejo ye email", True),
        ("Service nahi chahiye.", True),
        ("We work nonstop on weekends", False),
        ("unstoppable", False),
        ("We want to stop losing customers every month.", False),
        ("Our business can't stop growing, need automation.", False),
        ("Your email landed in my spam folder, please resend.", False),
        ("Not interested in cheap agencies, send your premium deck.", False),
        ("Thanks, tell me more about your website package!", False),
        ("What is the price for a chatbot?", False),
    ],
)
def test_detect_opt_out_keywords(text: str, expected: bool) -> None:
    flagged, kw = detect_opt_out(text)
    assert flagged is expected
    if expected:
        assert kw is not None
    else:
        assert kw is None


def test_detect_opt_out_custom_keyword() -> None:
    flagged, kw = detect_opt_out("Please blacklist our domain", extra_keywords=["blacklist"])
    assert flagged is True
    assert kw == "blacklist"


def test_route_outbound_action_rules() -> None:
    # Opted out always blocked
    assert route_outbound_action(is_opted_out=True).mode == "block_dnc"

    # Guardrail violations go to approval queue
    d = route_outbound_action(guardrails={"below_floor": True})
    assert d.mode == "queue_approval"
    assert d.action_type == "guardrail_violation"
    assert "below_floor_price" in d.risk_flags

    # Contract & discount go to approval queue
    assert route_outbound_action(has_contract=True).action_type == "contract"
    assert route_outbound_action(has_discount=True).action_type == "discount"

    # Pricing & initial outreach go to approval queue
    assert route_outbound_action(has_pricing=True).action_type == "pricing"
    assert route_outbound_action(is_initial_outreach=True).action_type == "initial_outreach"

    # Paused or daily cap reached -> approval queue instead of auto-send
    assert route_outbound_action(outreach_paused=True).mode == "queue_approval"
    assert route_outbound_action(sends_today=100, daily_send_limit=100).mode == "queue_approval"

    # Standard reply -> autonomous send eligible
    assert route_outbound_action(intent="general_reply").mode == "send_autonomous"


def test_evaluate_rate_warning_levels() -> None:
    assert evaluate_rate_warning(sent_today=10, safe_threshold=40, daily_cap=100).level == "none"
    assert evaluate_rate_warning(sent_today=30, safe_threshold=40, daily_cap=100).level == "caution"
    high = evaluate_rate_warning(sent_today=42, safe_threshold=40, daily_cap=100)
    assert high.level == "high"
    assert "42" in high.message
    cap = evaluate_rate_warning(sent_today=100, safe_threshold=40, daily_cap=100)
    assert cap.level == "high"
    assert "cap reached" in cap.message.lower()


@pytest.mark.asyncio
async def test_inbound_simulate_opt_out_sets_dnc_before_ai(client: httpx.AsyncClient) -> None:
    lead_resp = await client.post(
        "/api/leads",
        json={"business_name": "Sunrise Bakery", "email": "owner@sunrise.example", "phone": "+919876543210"},
    )
    assert lead_resp.status_code == 201
    lead_id = lead_resp.json()["id"]

    sim_resp = await client.post(
        "/api/messages/inbound/simulate",
        json={
            "lead_id": lead_id,
            "channel": "gmail",
            "body": "Please unsubscribe and band karo sending messages.",
            "external_message_id": "<ext-optout-1@example.com>",
        },
    )
    assert sim_resp.status_code == 200
    data = sim_resp.json()
    assert data["opted_out"] is True
    assert data["approval"] is None
    assert data["outbound_message"] is None

    # Verify lead is now marked do_not_contact
    lead_check = await client.get(f"/api/leads/{lead_id}")
    assert lead_check.status_code == 200
    assert lead_check.json()["do_not_contact"] is True

    # Verify duplicate external_message_id is deduplicated
    dup_resp = await client.post(
        "/api/messages/inbound/simulate",
        json={
            "lead_id": lead_id,
            "channel": "gmail",
            "body": "Please unsubscribe",
            "external_message_id": "<ext-optout-1@example.com>",
        },
    )
    assert dup_resp.status_code == 200
    assert dup_resp.json()["deduplicated"] is True

    # Verify outbound drafting is blocked for opted-out lead
    draft_resp = await client.post(
        "/api/messages/draft",
        json={"lead_id": lead_id, "channel": "whatsapp_click", "body": "Hi again!"},
    )
    assert draft_resp.status_code == 409
