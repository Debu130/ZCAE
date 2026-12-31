"""Regression tests for Phase 6 second independent re-audit fixes (Findings 1, 2, 3, 4, 6)."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
import pytest
from app.config import Settings
from app.dependencies import DEFAULT_ADMIN_ID
from app.main import create_app
from app.services.ai_hub.hub import AIHub
from app.services.chat_service import ChatService
from app.services.openai_oauth import (
    SIWC_SCOPES,
    ChatGPTOAuthState,
    OpenAIOAuthError,
    OpenAIOAuthService,
)


def _make_settings(tmp_path: Path, **overrides: object) -> Settings:
    data_dir = tmp_path / "data"
    return Settings(
        data_dir=data_dir,
        db_path=data_dir / "test.db",
        upload_dir=data_dir / "uploads",
        master_key_path=data_dir / ".master.key",
        app_port=8000,
        **overrides,
    )


def _make_jwt(payload: dict) -> str:
    header = base64.urlsafe_b64encode(b'{"alg":"RS256","typ":"JWT"}').rstrip(b"=").decode("ascii")
    body = (
        base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        .rstrip(b"=")
        .decode("ascii")
    )
    return f"{header}.{body}.fakesig"


@pytest.mark.asyncio
async def test_finding1_unauthenticated_logout_all_cannot_revoke_admin(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8000",
    ) as client:
        # Enable admin password authentication.
        pw_resp = await client.put("/api/auth/password", json={"new_password": "StrongPassword123!"})
        assert pw_resp.status_code == 200

        login_resp = await client.post("/api/auth/login", json={"password": "StrongPassword123!"})
        assert login_resp.status_code == 200
        admin_token = login_resp.json()["access_token"]
        admin_headers = {"Authorization": f"Bearer {admin_token}"}

        # Unauthenticated logout-all MUST return 401 and preserve admin session.
        client.cookies.clear()
        unauth_all = await client.post("/api/auth/logout-all")
        assert unauth_all.status_code == 401

        # Invalid Bearer token logout-all MUST return 401 and preserve admin session.
        bad_all = await client.post(
            "/api/auth/logout-all",
            headers={"Authorization": "Bearer totally-invalid-token"},
        )
        assert bad_all.status_code == 401

        # Unauthenticated logout?all_sessions=true MUST NOT touch admin token_version.
        unauth_q = await client.post("/api/auth/logout?all_sessions=true")
        assert unauth_q.status_code == 200

        # Invalid Bearer token logout?all_sessions=true MUST NOT touch admin token_version.
        bad_q = await client.post(
            "/api/auth/logout?all_sessions=true",
            headers={"Authorization": "Bearer totally-invalid-token"},
        )
        assert bad_q.status_code == 200

        # Admin token MUST still be valid.
        status_after_attacks = await client.get("/api/auth/status", headers=admin_headers)
        assert status_after_attacks.status_code == 200
        assert status_after_attacks.json()["authenticated"] is True

        # Authenticated admin logout-all MUST revoke the admin token.
        real_all = await client.post("/api/auth/logout-all", headers=admin_headers)
        assert real_all.status_code == 200
        status_after_real = await client.get("/api/auth/status", headers=admin_headers)
        assert status_after_real.status_code == 200
        assert status_after_real.json()["authenticated"] is False


@pytest.mark.asyncio
async def test_finding2_id_token_missing_nonce_is_rejected(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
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
            return httpx.Response(
                200,
                json={
                    "access_token": _make_jwt(
                        {
                            "sub": "user-missing-nonce",
                            "scope": SIWC_SCOPES,
                            "https://api.openai.com/auth": {"chatgpt_plan_type": "plus"},
                        }
                    ),
                    "refresh_token": "rt-missing-nonce",
                    # Deliberately omit `nonce` claim from id_token.
                    "id_token": _make_jwt(
                        {
                            "sub": "user-missing-nonce",
                            "email": "nonceless@example.com",
                        }
                    ),
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "scope": SIWC_SCOPES,
                    "client_id": "dyn-client-nonce",
                },
            )
        return httpx.Response(404)

    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        oauth = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            transport=httpx.MockTransport(handler),
        )
        started = await oauth.start_authorization(DEFAULT_ADMIN_ID)
        with pytest.raises(OpenAIOAuthError) as exc_info:
            await oauth.handle_callback(code="auth-code-123", state=started["oauth_state"])
        assert exc_info.value.code == "invalid_nonce"
        assert exc_info.value.status_code == 400
        assert "nonce missing" in str(exc_info.value).lower()

        conn = await app.state.repos.oauth.get_connection(DEFAULT_ADMIN_ID, "chatgpt")
        assert conn is not None
        assert conn["state"] == ChatGPTOAuthState.CONNECTION_FAILED.value
        assert conn["has_plan_usage_scope"] is False


@pytest.mark.asyncio
async def test_finding3_stream_message_reuses_failed_assistant_row(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        oauth = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
        )
        hub = AIHub(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            oauth_service=oauth,
        )
        chat = ChatService(repos=app.state.repos, ai_hub=hub)

        conv = await app.state.repos.conversations.create_conversation(
            {
                "user_id": DEFAULT_ADMIN_ID,
                "title": "Retry stream test",
                "provider": "manual_handoff",
            }
        )
        await app.state.repos.conversations.add_message(
            {
                "conversation_id": conv["id"],
                "user_id": DEFAULT_ADMIN_ID,
                "role": "user",
                "content": "Hello retry",
                "provider": "manual_handoff",
                "status": "completed",
            }
        )
        failed_assistant = await app.state.repos.conversations.add_message(
            {
                "conversation_id": conv["id"],
                "user_id": DEFAULT_ADMIN_ID,
                "role": "assistant",
                "content": "",
                "provider": "manual_handoff",
                "status": "failed",
                "error_message": "Previous stream failed",
            }
        )

        events: list[str] = []
        async for chunk in chat.stream_message(
            user_id=DEFAULT_ADMIN_ID,
            conversation_id=conv["id"],
            provider="manual_handoff",
            model=None,
            message="Hello retry",
            retry_message_id=failed_assistant["id"],
        ):
            events.append(chunk)

        assert any("event: meta" in e for e in events)
        assert any("event: done" in e for e in events)

        msgs = await app.state.repos.conversations.list_messages(DEFAULT_ADMIN_ID, conv["id"])
        assistants = [m for m in msgs if m["role"] == "assistant"]
        assert len(assistants) == 1
        assert assistants[0]["id"] == failed_assistant["id"]
        assert assistants[0]["status"] == "completed"
        assert assistants[0]["error_message"] is None


@pytest.mark.asyncio
async def test_finding4_register_rate_limit_not_reset_on_success(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path, zcae_allow_registration=True))
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8000",
    ) as client:
        statuses: list[int] = []
        for idx in range(7):
            resp = await client.post(
                "/api/auth/register",
                json={
                    "username": f"alice_{idx}",
                    "email": f"alice_{idx}@example.com",
                    "password": "ValidPassword123!",
                },
            )
            statuses.append(resp.status_code)

        # Default LoginRateLimiter allows 5 attempts per window; subsequent attempts must be 429.
        assert statuses[:5] == [201, 201, 201, 201, 201]
        assert 429 in statuses[5:]


@pytest.mark.asyncio
async def test_finding6_free_plan_rejection_sets_has_plan_usage_scope_false(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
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
            return httpx.Response(
                200,
                json={
                    "access_token": _make_jwt(
                        {
                            "sub": "user-free-plan",
                            "scope": SIWC_SCOPES,
                            "https://api.openai.com/auth": {"chatgpt_plan_type": "free"},
                        }
                    ),
                    "refresh_token": "rt-free-plan",
                    "id_token": _make_jwt(
                        {
                            "sub": "user-free-plan",
                            "email": "free@example.com",
                            "nonce": request.extensions.get("expected_nonce"),
                        }
                    ),
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "scope": SIWC_SCOPES,
                    "client_id": "dyn-client-free",
                },
            )
        return httpx.Response(404)

    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        nonce_holder = {"nonce": ""}

        def handler_with_nonce(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/accounts/oauth/token":
                return httpx.Response(
                    200,
                    json={
                        "access_token": _make_jwt(
                            {
                                "sub": "user-free-plan",
                                "scope": SIWC_SCOPES,
                                "https://api.openai.com/auth": {"chatgpt_plan_type": "free"},
                            }
                        ),
                        "refresh_token": "rt-free-plan",
                        "id_token": _make_jwt(
                            {
                                "sub": "user-free-plan",
                                "email": "free@example.com",
                                "nonce": nonce_holder["nonce"],
                            }
                        ),
                        "token_type": "Bearer",
                        "expires_in": 3600,
                        "scope": SIWC_SCOPES,
                        "client_id": "dyn-client-free",
                    },
                )
            return handler(request)

        oauth = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            transport=httpx.MockTransport(handler_with_nonce),
        )
        started = await oauth.start_authorization(DEFAULT_ADMIN_ID)
        from urllib.parse import parse_qs, urlsplit

        nonce_holder["nonce"] = parse_qs(urlsplit(started["authorization_url"]).query)["nonce"][0]
        result = await oauth.handle_callback(code="auth-code-free", state=started["oauth_state"])
        assert result["state"] == ChatGPTOAuthState.CONNECTION_FAILED.value
        assert result["has_plan_usage_scope"] is False

        stored = await app.state.repos.oauth.get_connection(DEFAULT_ADMIN_ID, "chatgpt")
        assert stored is not None
        assert stored["state"] == ChatGPTOAuthState.CONNECTION_FAILED.value
        assert stored["has_plan_usage_scope"] is False
