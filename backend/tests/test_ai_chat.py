"""Comprehensive tests for ChatGPT OAuth AI provider, /api/ai/providers, conversations, chat & SSE streaming."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from app.config import Settings
from app.main import create_app
from app.services.ai_hub.hub import AIHub
from app.services.chat_service import ChatService
from app.services.openai_oauth import (
    SIWC_SCOPES,
    OpenAIOAuthService,
    access_token_vault_key,
    refresh_token_vault_key,
)


def _make_settings(tmp_path: Path) -> Settings:
    data_dir = tmp_path / "data"
    return Settings(
        data_dir=data_dir,
        db_path=data_dir / "test.db",
        upload_dir=data_dir / "uploads",
        master_key_path=data_dir / ".master.key",
        app_port=8000,
    )


async def _seed_chatgpt_connection(
    app,
    user_id: str,
    *,
    access_token: str = "valid-oauth-tok",
    plan_type: str = "plus",
    has_scope: bool = True,
    state: str = "connected",
) -> None:
    await app.state.repos.settings.set_secret_ciphertext(
        access_token_vault_key(user_id),
        app.state.vault.encrypt(access_token),
        "****-tok",
    )
    await app.state.repos.settings.set_secret_ciphertext(
        refresh_token_vault_key(user_id),
        app.state.vault.encrypt("valid-rt"),
        "****d-rt",
    )
    await app.state.repos.oauth.upsert_connection(
        user_id,
        "chatgpt",
        {
            "mode": "open_source_local",
            "state": state,
            "client_id": "dyn-client-1",
            "account_email": f"{user_id}@example.com",
            "plan_type": plan_type,
            "granted_scopes": SIWC_SCOPES.split() if has_scope else ["openid", "profile", "email"],
            "has_plan_usage_scope": has_scope,
            "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
    )


@pytest.mark.asyncio
async def test_ai_providers_includes_chatgpt_oauth_and_preferred_selection(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8000",
    ) as client:
        resp = await client.get("/api/ai/providers")
        assert resp.status_code == 200
        data = resp.json()
        names = [p["name"] for p in data["providers"]]
        assert "chatgpt_oauth" in names
        assert "manual_handoff" in names

        cgpt = next(p for p in data["providers"] if p["name"] == "chatgpt_oauth")
        assert cgpt["connection_state"] == "not_connected"
        assert cgpt["requires_api_key"] is False
        assert cgpt["approval_url"] == "https://openai.com/form/sign-in-with-chatgpt-interest/"

        upd = await client.put("/api/ai/providers", json={"preferred_provider": "chatgpt_oauth"})
        assert upd.status_code == 200
        assert upd.json()["preferred_provider"] == "chatgpt_oauth"


@pytest.mark.asyncio
async def test_chat_routes_to_responses_api_with_store_false_and_streaming(tmp_path: Path) -> None:
    captured_requests: list[tuple[str, dict, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        captured_requests.append(
            (str(request.url), body, request.headers.get("authorization") or "")
        )
        assert "chatgpt.com/backend-api" not in str(request.url)

        if request.url.path == "/v1/responses":
            if body.get("stream"):
                sse = (
                    'event: response.output_text.delta\n'
                    'data: {"type":"response.output_text.delta","delta":"Hello "}\n\n'
                    'event: response.output_text.delta\n'
                    'data: {"type":"response.output_text.delta","delta":"world!"}\n\n'
                    'data: [DONE]\n\n'
                )
                return httpx.Response(
                    200,
                    text=sse,
                    headers={"Content-Type": "text/event-stream"},
                )
            return httpx.Response(
                200,
                json={
                    "id": "resp_123",
                    "model": "gpt-5",
                    "output": [
                        {
                            "type": "message",
                            "content": [{"type": "output_text", "text": "Hi from ChatGPT!"}],
                        }
                    ],
                    "usage": {"input_tokens": 12, "output_tokens": 5},
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        oauth = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            transport=transport,
        )
        hub = AIHub(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            oauth_service=oauth,
            transport=transport,
        )
        app.state.openai_oauth_service = oauth
        app.state.ai_hub = hub
        app.state.chat_service = ChatService(repos=app.state.repos, ai_hub=hub)

        await _seed_chatgpt_connection(app, "default-admin", access_token="tok-real-123")

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client:
            # 1. Non-streaming chat
            chat_resp = await client.post(
                "/api/ai/chat",
                json={"provider": "chatgpt_oauth", "message": "Say hi"},
            )
            assert chat_resp.status_code == 200
            chat_data = chat_resp.json()
            assert chat_data["assistant_message"]["content"] == "Hi from ChatGPT!"
            assert chat_data["provider"] == "chatgpt_oauth"
            conv_id = chat_data["conversation"]["id"]

            # Verify exact endpoint, Bearer token, and store: false
            url, body, auth_hdr = captured_requests[0]
            assert url == "https://api.openai.com/v1/responses"
            assert body["store"] is False
            assert auth_hdr == "Bearer tok-real-123"

            # 2. Streaming SSE chat in same conversation
            stream_resp = await client.post(
                "/api/ai/chat/stream",
                json={
                    "conversation_id": conv_id,
                    "provider": "chatgpt_oauth",
                    "message": "Stream a greeting",
                },
            )
            assert stream_resp.status_code == 200
            assert "text/event-stream" in stream_resp.headers.get("content-type", "")
            raw_sse = stream_resp.text
            assert "event: meta" in raw_sse
            assert "event: delta" in raw_sse
            assert "event: done" in raw_sse
            assert "Hello " in raw_sse
            assert "world!" in raw_sse

            # 3. Conversation history persisted with all 4 messages
            detail = (await client.get(f"/api/ai/conversations/{conv_id}")).json()
            assert len(detail["messages"]) == 4
            assert detail["messages"][3]["content"] == "Hello world!"
            assert detail["messages"][3]["status"] == "completed"


@pytest.mark.asyncio
async def test_conversation_multi_user_isolation(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8000",
    ) as client:
        ra = await client.post(
            "/api/auth/register",
            json={"username": "user_a", "password": "PasswordA123!"},
        )
        rb = await client.post(
            "/api/auth/register",
            json={"username": "user_b", "password": "PasswordB123!"},
        )
        headers_a = {"Authorization": f"Bearer {ra.json()['access_token']}"}
        headers_b = {"Authorization": f"Bearer {rb.json()['access_token']}"}

        conv_a = (
            await client.post(
                "/api/ai/conversations",
                json={"title": "Alice private chat"},
                headers=headers_a,
            )
        ).json()

        # User B cannot see, delete, or post into User A's conversation
        assert (
            await client.get(f"/api/ai/conversations/{conv_a['id']}", headers=headers_b)
        ).status_code == 404
        assert (
            await client.delete(f"/api/ai/conversations/{conv_a['id']}", headers=headers_b)
        ).status_code == 404
        assert (
            await client.post(
                "/api/ai/chat",
                json={"conversation_id": conv_a["id"], "message": "peek"},
                headers=headers_b,
            )
        ).status_code == 404

        list_b = (await client.get("/api/ai/conversations", headers=headers_b)).json()
        assert list_b["total"] == 0


@pytest.mark.asyncio
async def test_unconnected_missing_scope_no_paid_fallback_and_retry(tmp_path: Path) -> None:
    should_fail = True
    fallback_called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal fallback_called
        if "generativelanguage.googleapis.com" in str(request.url):
            fallback_called = True
            return httpx.Response(500)
        if request.url.path == "/v1/responses":
            if should_fail:
                return httpx.Response(
                    429,
                    json={"error": {"message": "Weekly app limit reached"}},
                )
            return httpx.Response(
                200,
                json={
                    "model": "gpt-5",
                    "output": [{"type": "message", "content": [{"type": "output_text", "text": "Recovered!"}]}],
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        # Even if another provider has an API key configured, chatgpt_oauth must NEVER fall back to it!
        await app.state.repos.settings.set_secret_ciphertext(
            "gemini_api_key",
            app.state.vault.encrypt("AIza-fake-key"),
            "****-key",
        )
        oauth = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            transport=transport,
        )
        hub = AIHub(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            oauth_service=oauth,
            transport=transport,
        )
        app.state.openai_oauth_service = oauth
        app.state.ai_hub = hub
        app.state.chat_service = ChatService(repos=app.state.repos, ai_hub=hub)

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client:
            # 1. Unconnected returns 401 with clear message and NO fallback
            r1 = await client.post(
                "/api/ai/chat",
                json={"provider": "chatgpt_oauth", "message": "Hello"},
            )
            assert r1.status_code == 401
            assert "not connected" in r1.json()["detail"].lower()
            assert fallback_called is False

            # 2. Connected WITHOUT plan-usage scope returns 403
            await _seed_chatgpt_connection(app, "default-admin", has_scope=False)
            r2 = await client.post(
                "/api/ai/chat",
                json={"provider": "chatgpt_oauth", "message": "Hello"},
            )
            assert r2.status_code == 403
            assert fallback_called is False

            # 3. Connected with scope, first hits 429 rate limit, then retry succeeds
            await _seed_chatgpt_connection(app, "default-admin", has_scope=True, plan_type="plus")
            r3 = await client.post(
                "/api/ai/chat",
                json={"provider": "chatgpt_oauth", "message": "Try me"},
            )
            assert r3.status_code == 429
            assert "not fall back to paid api billing" in r3.json()["detail"].lower()
            assert fallback_called is False

            convs = (await client.get("/api/ai/conversations")).json()["items"]
            latest_conv = convs[0]["id"]
            msgs = (await client.get(f"/api/ai/conversations/{latest_conv}")).json()["messages"]
            failed_msg = next(m for m in msgs if m["status"] == "failed")

            should_fail = False
            retry_resp = await client.post(
                "/api/ai/chat",
                json={
                    "conversation_id": latest_conv,
                    "provider": "chatgpt_oauth",
                    "message": "Try me",
                    "retry_message_id": failed_msg["id"],
                },
            )
            assert retry_resp.status_code == 200
            assert retry_resp.json()["assistant_message"]["content"] == "Recovered!"


@pytest.mark.asyncio
async def test_chatgpt_oauth_401_refresh_retry_succeeds_once(tmp_path: Path) -> None:
    responses_calls = 0
    refresh_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal responses_calls, refresh_calls
        if request.url.path == "/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": "https://auth.openai.com",
                    "authorization_endpoint": "https://auth.openai.com/api/accounts/authorize",
                    "token_endpoint": "https://auth.openai.com/api/accounts/oauth/token",
                    "revocation_endpoint": "https://auth.openai.com/oauth/revoke",
                },
            )
        if request.url.path == "/api/accounts/oauth/token":
            refresh_calls += 1
            return httpx.Response(
                200,
                json={
                    "access_token": "fresh-oauth-tok",
                    "refresh_token": "fresh-rt",
                    "expires_in": 3600,
                    "scope": SIWC_SCOPES,
                },
            )
        if request.url.path == "/v1/responses":
            responses_calls += 1
            auth = request.headers.get("authorization")
            if auth == "Bearer stale-oauth-tok":
                return httpx.Response(401, json={"error": {"message": "Token expired"}})
            assert auth == "Bearer fresh-oauth-tok"
            return httpx.Response(
                200,
                json={
                    "model": "gpt-5",
                    "output": [
                        {
                            "type": "message",
                            "content": [{"type": "output_text", "text": "After refresh!"}],
                        }
                    ],
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        oauth = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            transport=transport,
        )
        hub = AIHub(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            oauth_service=oauth,
            transport=transport,
        )
        app.state.openai_oauth_service = oauth
        app.state.ai_hub = hub
        app.state.chat_service = ChatService(repos=app.state.repos, ai_hub=hub)

        await _seed_chatgpt_connection(app, "default-admin", access_token="stale-oauth-tok")

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client:
            resp = await client.post(
                "/api/ai/chat",
                json={"provider": "chatgpt_oauth", "message": "Hello after expiry"},
            )
            assert resp.status_code == 200
            assert resp.json()["assistant_message"]["content"] == "After refresh!"
            assert responses_calls == 2
            assert refresh_calls == 1


@pytest.mark.asyncio
async def test_stream_logs_ai_runs_and_failed_retry_reuses_row(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8")) if request.content else {}
        if request.url.path == "/v1/responses":
            if body.get("stream"):
                sse = (
                    'event: response.output_text.delta\n'
                    'data: {"type":"response.output_text.delta","delta":"OK"}\n\n'
                    'data: [DONE]\n\n'
                )
                return httpx.Response(200, text=sse, headers={"Content-Type": "text/event-stream"})
            return httpx.Response(503, json={"error": {"message": "Upstream busy"}})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        oauth = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            transport=transport,
        )
        hub = AIHub(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            oauth_service=oauth,
            transport=transport,
        )
        app.state.openai_oauth_service = oauth
        app.state.ai_hub = hub
        app.state.chat_service = ChatService(repos=app.state.repos, ai_hub=hub)
        await _seed_chatgpt_connection(app, "default-admin")

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client:
            # 1. Streaming chat logs an ai_run row
            s_resp = await client.post(
                "/api/ai/chat/stream",
                json={"provider": "chatgpt_oauth", "message": "Stream telemetry check"},
            )
            assert s_resp.status_code == 200
            runs = await app.state.repos.analytics.list_ai_runs(limit=10, offset=0)
            assert any(r["provider"] == "chatgpt_oauth" and r["status"] == "success" for r in runs)

            # 2. Repeated failed retry reuses the same failed assistant message row
            r1 = await client.post(
                "/api/ai/chat",
                json={"provider": "chatgpt_oauth", "message": "Retry me"},
            )
            assert r1.status_code == 503
            convs = (await client.get("/api/ai/conversations")).json()["items"]
            conv_id = convs[0]["id"]
            msgs1 = (await client.get(f"/api/ai/conversations/{conv_id}")).json()["messages"]
            failed1 = [m for m in msgs1 if m["status"] == "failed"]
            assert len(failed1) == 1

            r2 = await client.post(
                "/api/ai/chat",
                json={
                    "conversation_id": conv_id,
                    "provider": "chatgpt_oauth",
                    "message": "Retry me",
                    "retry_message_id": failed1[0]["id"],
                },
            )
            assert r2.status_code == 503
            msgs2 = (await client.get(f"/api/ai/conversations/{conv_id}")).json()["messages"]
            failed2 = [m for m in msgs2 if m["status"] == "failed"]
            assert len(failed2) == 1
            assert failed2[0]["id"] == failed1[0]["id"]

