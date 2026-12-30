"""Tests for conversion analytics overview, by-service, and by-strategy endpoints."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from app.config import Settings
from app.main import create_app


@pytest_asyncio.fixture
async def app_instance(tmp_path: Path):
    settings = Settings(
        data_dir=tmp_path / "data",
        db_path=tmp_path / "data" / "test.db",
        upload_dir=tmp_path / "data" / "uploads",
        master_key_path=tmp_path / "data" / ".master.key",
        dashboard_password="",
    )
    app = create_app(settings_override=settings)
    async with app.router.lifespan_context(app):
        yield app


@pytest_asyncio.fixture
async def client(app_instance) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app_instance)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as ac:
        yield ac


@pytest.mark.asyncio
async def test_analytics_conversion_rates_by_service_and_strategy(app_instance, client: httpx.AsyncClient) -> None:
    repos = app_instance.state.repos
    services = await repos.services.list()
    assert len(services) >= 1
    svc = services[0]

    # Record 4 sends, 2 replies, 1 meeting, 1 close_won (revenue 50000)
    for _ in range(4):
        await repos.analytics.record_event(
            {
                "event_type": "send",
                "channel": "gmail",
                "service_id": svc["id"],
                "strategy_tag": "value_audit",
            }
        )
    for _ in range(2):
        await repos.analytics.record_event(
            {
                "event_type": "reply",
                "channel": "gmail",
                "service_id": svc["id"],
                "strategy_tag": "value_audit",
            }
        )
    await repos.analytics.record_event(
        {
            "event_type": "meeting",
            "channel": "gmail",
            "service_id": svc["id"],
            "strategy_tag": "value_audit",
        }
    )
    await repos.analytics.record_event(
        {
            "event_type": "close_won",
            "channel": "gmail",
            "service_id": svc["id"],
            "strategy_tag": "value_audit",
            "value": 50000.0,
        }
    )

    overview = await client.get("/api/analytics/overview")
    assert overview.status_code == 200
    ov = overview.json()
    assert ov["sent_count"] == 4
    assert ov["reply_count"] == 2
    assert ov["meeting_count"] == 1
    assert ov["close_won_count"] == 1
    assert ov["reply_rate_pct"] == 50.0
    assert ov["meeting_rate_pct"] == 25.0
    assert ov["close_rate_pct"] == 25.0
    assert ov["gmail_sends_today"] == 4

    by_svc = await client.get("/api/analytics/by-service")
    assert by_svc.status_code == 200
    svc_rows = by_svc.json()
    target = next(r for r in svc_rows if r["service_id"] == svc["id"])
    assert target["reply_rate_pct"] == 50.0
    assert target["close_rate_pct"] == 25.0
    assert target["revenue"] == 50000.0

    by_strat = await client.get("/api/analytics/by-strategy")
    assert by_strat.status_code == 200
    strat_rows = by_strat.json()
    assert len(strat_rows) >= 1
    srow = next(r for r in strat_rows if r["strategy_tag"] == "value_audit")
    assert srow["channel"] == "gmail"
    assert srow["sent_count"] == 4
    assert srow["reply_rate_pct"] == 50.0
    assert srow["revenue"] == 50000.0
