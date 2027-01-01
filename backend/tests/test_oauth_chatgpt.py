"""Comprehensive tests for OpenAI SIWC OAuth, PKCE S256, 7 states, refresh rotation lock, and user isolation."""

from __future__ import annotations

import asyncio
import base64
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from app.config import Settings
from app.main import create_app
from app.security.oauth_pkce import (
    RedirectURIError,
    compute_code_challenge,
    generate_code_verifier,
    hash_state,
    validate_redirect_uri,
    verify_code_challenge,
    verify_state,
)
from app.services.openai_oauth import (
    PLAN_USAGE_SCOPE,
    SIWC_SCOPES,
    ChatGPTOAuthState,
    OpenAIOAuthError,
    OpenAIOAuthService,
    access_token_vault_key,
    refresh_token_vault_key,
)


def _make_jwt(payload: dict) -> str:
    header = base64.urlsafe_b64encode(b'{"alg":"RS256","typ":"JWT"}').rstrip(b"=").decode("ascii")
    body = (
        base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        .rstrip(b"=")
        .decode("ascii")
    )
    return f"{header}.{body}.fakesig"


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


def test_pkce_s256_generation_and_verification() -> None:
    verifier = generate_code_verifier(64)
    assert 43 <= len(verifier) <= 128
    challenge = compute_code_challenge(verifier)
    assert challenge != verifier
    assert "=" not in challenge
    assert verify_code_challenge(verifier, challenge) is True
    assert verify_code_challenge("x" * 64, challenge) is False
    assert verify_code_challenge("", challenge) is False
    assert verify_state("abc123", "abc123") is True
    assert verify_state("abc123", "abc124") is False


def test_redirect_uri_validation_strict_loopback_and_registered() -> None:
    valid = validate_redirect_uri(
        "http://127.0.0.1:8000/auth/callback",
        mode="open_source_local",
    )
    assert valid == "http://127.0.0.1:8000/auth/callback"

    # MUST reject localhost in open_source_local mode
    with pytest.raises(RedirectURIError, match="localhost"):
        validate_redirect_uri("http://localhost:8000/auth/callback", mode="open_source_local")

    # MUST reject foreign host
    with pytest.raises(RedirectURIError):
        validate_redirect_uri("https://evil.example/auth/callback", mode="open_source_local")

    # MUST reject wrong path / query / fragment / userinfo
    with pytest.raises(RedirectURIError):
        validate_redirect_uri("http://127.0.0.1:8000/other", mode="open_source_local")
    with pytest.raises(RedirectURIError):
        validate_redirect_uri("http://127.0.0.1:8000/auth/callback?x=1", mode="open_source_local")
    with pytest.raises(RedirectURIError):
        validate_redirect_uri("http://127.0.0.1:8000/auth/callback#frag", mode="open_source_local")
    with pytest.raises(RedirectURIError):
        validate_redirect_uri("http://user@127.0.0.1:8000/auth/callback", mode="open_source_local")

    # Registered client exact HTTPS match
    assert (
        validate_redirect_uri(
            "https://app.example.com/api/oauth/chatgpt/callback",
            mode="registered_client",
            expected_uri="https://app.example.com/api/oauth/chatgpt/callback",
        )
        == "https://app.example.com/api/oauth/chatgpt/callback"
    )
    with pytest.raises(RedirectURIError):
        validate_redirect_uri(
            "https://attacker.example.com/callback",
            mode="registered_client",
            expected_uri="https://app.example.com/api/oauth/chatgpt/callback",
        )


def test_all_seven_canonical_states_exist() -> None:
    expected = {
        "not_connected",
        "connecting",
        "authorization_required",
        "connected",
        "expired",
        "connection_failed",
        "disconnected",
    }
    assert {s.value for s in ChatGPTOAuthState} == expected


@pytest.mark.asyncio
async def test_oauth_full_lifecycle_encrypted_vault_and_revocation(tmp_path: Path) -> None:
    calls: list[tuple[str, str, str]] = []
    plain_access = "sk-oauth-access-super-secret-value-1111"
    plain_refresh = "rt-oauth-refresh-super-secret-value-2222"
    nonce_holder = {"nonce": ""}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url), request.content.decode("utf-8")))
        if request.url.path == "/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": "https://auth.openai.com",
                    "authorization_endpoint": "https://auth.openai.com/api/accounts/authorize",
                    "token_endpoint": "https://auth.openai.com/api/accounts/oauth/token",
                    "revocation_endpoint": "https://auth.openai.com/oauth/revoke",
                    "jwks_uri": "https://auth.openai.com/.well-known/jwks.json",
                },
            )
        if request.url.path == "/api/accounts/oauth/token":
            id_tok = _make_jwt(
                {
                    "sub": "user_sub_abc",
                    "email": "alice@example.com",
                    "nonce": nonce_holder["nonce"],
                    "https://api.openai.com/auth": {"chatgpt_plan_type": "plus"},
                }
            )
            return httpx.Response(
                200,
                json={
                    "access_token": plain_access,
                    "refresh_token": plain_refresh,
                    "id_token": id_tok,
                    "client_id": "issued-dyn-client-99",
                    "expires_in": 3600,
                    "scope": SIWC_SCOPES,
                    "token_type": "Bearer",
                },
            )
        if request.url.path == "/v1/models":
            assert request.headers.get("authorization") == f"Bearer {plain_access}"
            return httpx.Response(200, json={"data": [{"id": "gpt-5"}, {"id": "gpt-5-mini"}]})
        if request.url.path == "/oauth/revoke":
            return httpx.Response(200)
        return httpx.Response(404)

    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        oauth = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            transport=httpx.MockTransport(handler),
        )
        app.state.openai_oauth_service = oauth

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client:
            # 1. Initially not_connected
            st0 = (await client.get("/api/oauth/chatgpt/status")).json()
            assert st0["state"] == "not_connected"
            assert st0["approval_url"] == "https://openai.com/form/sign-in-with-chatgpt-interest/"
            assert st0["callback_url"] == "http://127.0.0.1:8000/auth/callback"

            # 2. Start authorization (PKCE S256 + state)
            start_resp = await client.post("/api/oauth/chatgpt/start", json={})
            assert start_resp.status_code == 200
            start_data = start_resp.json()
            assert start_data["state"] == "authorization_required"
            assert start_data["status"] == "authorization_required"
            parsed = urlsplit(start_data["authorization_url"])
            qs = parse_qs(parsed.query)
            assert qs["code_challenge_method"] == ["S256"]
            assert qs["client_id"] == ["dynamic_agent_client"]
            assert qs["resource"] == ["https://api.openai.com/v1"]
            assert PLAN_USAGE_SCOPE in qs["scope"][0]
            assert "ext_agent_host_id" in qs
            oauth_state = qs["state"][0]
            nonce_holder["nonce"] = qs["nonce"][0]

            # 3. Callback exchanges code and transitions to connected
            cb_resp = await client.get(
                f"/auth/callback?code=auth-code-123&state={oauth_state}&format=json"
            )
            assert cb_resp.status_code == 200
            cb_data = cb_resp.json()
            assert cb_data["state"] == "connected"
            assert cb_data["account_email"] == "alice@example.com"
            assert cb_data["plan_type"] == "plus"
            assert cb_data["eligible"] is True
            assert cb_data["has_plan_usage_scope"] is True
            # NEVER expose tokens in API response
            assert plain_access not in json.dumps(cb_data)
            assert plain_refresh not in json.dumps(cb_data)

            # 4. Replay of same state MUST fail
            replay = await client.get(
                f"/api/oauth/chatgpt/callback?code=auth-code-123&state={oauth_state}&format=json"
            )
            assert replay.status_code == 400

            # 5. Verify NO plaintext token in SQLite DB
            async with app.state.db.read() as db_conn:
                cur = await db_conn.execute("SELECT * FROM oauth_connections;")
                raw_conn = str([dict(r) for r in await cur.fetchall()])
                await cur.close()
                cur2 = await db_conn.execute("SELECT * FROM oauth_pending_states;")
                raw_pending = str([dict(r) for r in await cur2.fetchall()])
                await cur2.close()
                cur3 = await db_conn.execute("SELECT * FROM secrets;")
                raw_secrets = str([dict(r) for r in await cur3.fetchall()])
                await cur3.close()
            for dump in (raw_conn, raw_pending, raw_secrets):
                assert plain_access not in dump
                assert plain_refresh not in dump

            # 6. Verify calls GET /v1/models
            ver_resp = await client.post("/api/oauth/chatgpt/verify")
            assert ver_resp.status_code == 200
            ver_data = ver_resp.json()
            assert ver_data["ok"] is True
            assert ver_data["models"] == ["gpt-5", "gpt-5-mini"]
            assert ver_data["status"]["state"] == "connected"

            # 7. Disconnect revokes refresh token & wipes vault
            disc_resp = await client.post("/api/oauth/chatgpt/disconnect")
            assert disc_resp.status_code == 200
            assert disc_resp.json()["state"] == "disconnected"
            assert any(c[1].endswith("/oauth/revoke") for c in calls)
            assert (
                await app.state.repos.settings.get_secret_ciphertext(
                    access_token_vault_key("default-admin")
                )
                is None
            )
            assert (
                await app.state.repos.settings.get_secret_ciphertext(
                    refresh_token_vault_key("default-admin")
                )
                is None
            )


@pytest.mark.asyncio
async def test_partial_consent_without_plan_usage_scope_and_free_plan_warning(tmp_path: Path) -> None:
    nonce_holder = {"nonce": ""}

    def make_handler(scope: str, plan: str):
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
                        "access_token": f"tok-{plan}",
                        "refresh_token": f"rt-{plan}",
                        "id_token": _make_jwt(
                            {
                                "sub": f"sub-{plan}",
                                "email": f"{plan}@example.com",
                                "nonce": nonce_holder["nonce"],
                                "https://api.openai.com/auth": {"chatgpt_plan_type": plan},
                            }
                        ),
                        "expires_in": 3600,
                        "scope": scope,
                    },
                )
            return httpx.Response(404)

        return handler

    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        # Unchecked chatgpt.tokens.use.direct
        oauth_partial = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            transport=httpx.MockTransport(make_handler("openid profile email", "plus")),
        )
        start = await oauth_partial.start_authorization("default-admin")
        nonce_holder["nonce"] = parse_qs(urlsplit(start["authorization_url"]).query)["nonce"][0]
        cb = await oauth_partial.handle_callback(code="c1", state=start["oauth_state"])
        assert cb["has_plan_usage_scope"] is False
        assert cb["state"] == "authorization_required"
        assert "not fall back to paid api-key billing" in cb["last_error"].lower()
        assert (
            await app.state.repos.settings.get_secret_ciphertext(
                access_token_vault_key("default-admin")
            )
            is None
        )

        # Ineligible Free plan (even with scope) MUST NOT be marked connected
        oauth_free = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            transport=httpx.MockTransport(make_handler(SIWC_SCOPES, "free")),
        )
        start2 = await oauth_free.start_authorization("default-admin")
        nonce_holder["nonce"] = parse_qs(urlsplit(start2["authorization_url"]).query)["nonce"][0]
        cb2 = await oauth_free.handle_callback(code="c2", state=start2["oauth_state"])
        assert cb2["state"] == "connection_failed"
        assert cb2["has_plan_usage_scope"] is False
        assert cb2["plan_type"] == "free"
        assert cb2["eligible"] is False
        assert "free" in cb2["eligibility_note"].lower()
        assert "not fall back to paid api-key billing" in cb2["eligibility_note"].lower()
        assert (
            await app.state.repos.settings.get_secret_ciphertext(
                access_token_vault_key("default-admin")
            )
            is None
        )


@pytest.mark.asyncio
async def test_csrf_state_mismatch_and_expired_state_rejected(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        oauth = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
        )
        await oauth.start_authorization("default-admin")
        with pytest.raises(OpenAIOAuthError, match="Invalid, expired"):
            await oauth.handle_callback(code="c1", state="totally-wrong-state")

        # Expired pending state
        expired_state = "expired-state-token-xyz-123456"
        await app.state.repos.oauth.create_pending_state(
            {
                "state_hash": hash_state(expired_state),
                "user_id": "default-admin",
                "provider": "chatgpt",
                "redirect_uri": "http://127.0.0.1:8000/auth/callback",
                "code_verifier_ciphertext": app.state.vault.encrypt("v" * 64),
                "nonce": "nonce123",
                "client_id": "dynamic_agent_client",
                "ext_agent_host_id": "host1",
                "mode": "open_source_local",
                "expires_at": (datetime.now(UTC) - timedelta(seconds=10)).isoformat(),
            }
        )
        with pytest.raises(OpenAIOAuthError, match="Invalid, expired"):
            await oauth.handle_callback(code="c1", state=expired_state)


@pytest.mark.asyncio
async def test_concurrent_rotating_refresh_is_serialized_with_lock(tmp_path: Path) -> None:
    refresh_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal refresh_calls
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
            body = request.content.decode("utf-8")
            if "grant_type=refresh_token" in body:
                refresh_calls += 1
                assert "rt-initial" in body
                return httpx.Response(
                    200,
                    json={
                        "access_token": f"at-rotated-{refresh_calls}",
                        "refresh_token": f"rt-rotated-{refresh_calls}",
                        "expires_in": 3600,
                        "scope": SIWC_SCOPES,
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
        # Seed initial connected state with an old token
        await app.state.repos.settings.set_secret_ciphertext(
            access_token_vault_key("default-admin"),
            app.state.vault.encrypt("at-initial"),
            "****tial",
        )
        await app.state.repos.settings.set_secret_ciphertext(
            refresh_token_vault_key("default-admin"),
            app.state.vault.encrypt("rt-initial"),
            "****tial",
        )
        await app.state.repos.oauth.upsert_connection(
            "default-admin",
            "chatgpt",
            {
                "mode": "open_source_local",
                "state": "connected",
                "client_id": "issued-cid",
                "has_plan_usage_scope": True,
                "granted_scopes": SIWC_SCOPES.split(),
                "expires_at": (datetime.now(UTC) - timedelta(seconds=5)).isoformat(),
            },
        )

        # Fire 5 concurrent refreshes observing the same stale token
        results = await asyncio.gather(
            *[
                oauth.refresh_tokens("default-admin", force=True, observed_token="at-initial")
                for _ in range(5)
            ]
        )
        assert refresh_calls == 1
        assert all(r["state"] == "connected" for r in results)


@pytest.mark.asyncio
async def test_multi_user_isolation_and_registration_toggle(tmp_path: Path) -> None:
    nonce_holder = {"nonce": ""}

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
                    "access_token": "alice-only-token",
                    "refresh_token": "alice-only-refresh",
                    "id_token": _make_jwt(
                        {
                            "sub": "alice-sub",
                            "email": "alice@isolated.local",
                            "nonce": nonce_holder["nonce"],
                            "https://api.openai.com/auth": {"chatgpt_plan_type": "pro"},
                        }
                    ),
                    "expires_in": 3600,
                    "scope": SIWC_SCOPES,
                },
            )
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-5"}]})
        return httpx.Response(200)

    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        oauth = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
            transport=httpx.MockTransport(handler),
        )
        app.state.openai_oauth_service = oauth

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client:
            # Register User A (alice) & User B (bob)
            ra = await client.post(
                "/api/auth/register",
                json={"username": "alice", "email": "alice@test.local", "password": "PasswordA123!"},
            )
            assert ra.status_code == 201
            assert ra.json()["user"]["role"] == "user"
            token_a = ra.json()["access_token"]

            # Duplicate username rejected with 409
            dup = await client.post(
                "/api/auth/register",
                json={"username": "alice", "email": "alice2@test.local", "password": "PasswordA123!"},
            )
            assert dup.status_code == 409

            rb = await client.post(
                "/api/auth/register",
                json={"username": "bob", "email": "bob@test.local", "password": "PasswordB123!"},
            )
            assert rb.status_code == 201
            token_b = rb.json()["access_token"]

            headers_a = {"Authorization": f"Bearer {token_a}"}
            headers_b = {"Authorization": f"Bearer {token_b}"}

            # Alice connects her ChatGPT account
            start_a = await client.post("/api/oauth/chatgpt/start", json={}, headers=headers_a)
            assert start_a.status_code == 200
            state_a = start_a.json()["oauth_state"]
            nonce_holder["nonce"] = parse_qs(urlsplit(start_a.json()["authorization_url"]).query)[
                "nonce"
            ][0]
            cb_a = await client.get(
                f"/api/oauth/chatgpt/callback?code=codeA&state={state_a}&format=json",
                headers=headers_a,
            )
            assert cb_a.status_code == 200
            assert cb_a.json()["state"] == "connected"

            # Bob sees NOT_CONNECTED and cannot verify/refresh/disconnect Alice's connection
            st_b = await client.get("/api/oauth/chatgpt/status", headers=headers_b)
            assert st_b.status_code == 200
            assert st_b.json()["state"] == "not_connected"
            assert st_b.json()["account_email"] is None

            ver_b = await client.post("/api/oauth/chatgpt/verify", headers=headers_b)
            assert ver_b.json()["ok"] is False

            ref_b = await client.post("/api/oauth/chatgpt/refresh", headers=headers_b)
            assert ref_b.status_code == 400

            await client.post("/api/oauth/chatgpt/disconnect", headers=headers_b)
            # Alice's connection MUST remain untouched and connected!
            st_a = await client.get("/api/oauth/chatgpt/status", headers=headers_a)
            assert st_a.json()["state"] == "connected"
            assert st_a.json()["account_email"] == "alice@isolated.local"

            # Login with email works; logout-all invalidates Bob's tokens without affecting Alice
            login_b = await client.post(
                "/api/auth/login",
                json={"email": "bob@test.local", "password": "PasswordB123!"},
            )
            assert login_b.status_code == 200
            token_b2 = login_b.json()["access_token"]
            await client.post(
                "/api/auth/logout-all",
                headers={"Authorization": f"Bearer {token_b2}"},
            )
            # Bob's old token is now rejected with 401
            bad_b = await client.get(
                "/api/oauth/chatgpt/status",
                headers={"Authorization": f"Bearer {token_b2}"},
            )
            assert bad_b.status_code == 401
            # Alice's token is still valid!
            still_a = await client.get("/api/oauth/chatgpt/status", headers=headers_a)
            assert still_a.status_code == 200


@pytest.mark.asyncio
async def test_registered_client_mode_reports_requires_approval(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path, openai_siwc_mode="registered_client", openai_siwc_client_id="")
    app = create_app(settings)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8000",
    ) as client:
        st = (await client.get("/api/oauth/chatgpt/status")).json()
        assert st["requires_approval"] is True
        assert st["configured"] is False
        assert st["approval_url"] == "https://openai.com/form/sign-in-with-chatgpt-interest/"

        start = await client.post("/api/oauth/chatgpt/start", json={})
        assert start.status_code == 400


@pytest.mark.asyncio
async def test_registration_disabled_returns_403(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path, zcae_allow_registration=False))
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8000",
    ) as client:
        resp = await client.post(
            "/api/auth/register",
            json={"username": "blocked_user", "password": "Password123!"},
        )
        assert resp.status_code == 403


@pytest.mark.asyncio
async def test_settings_token_version_tampering_and_non_admin_blocked(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8000",
    ) as client:
        # 1. Admin attempting to tamper with auth_token_version is rejected with 403
        tamper = await client.put(
            "/api/settings",
            json={"settings": {"auth_token_version": 999}},
        )
        assert tamper.status_code == 403

        # 2. Non-admin registered user is blocked from global settings/secrets/AI fallback mutations
        reg = await client.post(
            "/api/auth/register",
            json={"username": "regular_user", "password": "Password123!"},
        )
        assert reg.status_code == 201
        user_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        assert (
            await client.put(
                "/api/settings",
                json={"settings": {"outreach_paused": True}},
                headers=user_headers,
            )
        ).status_code == 403
        assert (
            await client.put(
                "/api/settings/secrets",
                json={"secrets": {"gemini_api_key": "fake-key"}},
                headers=user_headers,
            )
        ).status_code == 403
        assert (
            await client.put(
                "/api/ai/providers",
                json={"fallback_order": ["groq"]},
                headers=user_headers,
            )
        ).status_code == 403

        # Non-admin CAN still pick their own preferred AI brain
        own_pref = await client.put(
            "/api/ai/providers",
            json={"preferred_provider": "chatgpt_oauth"},
            headers=user_headers,
        )
        assert own_pref.status_code == 200
        assert own_pref.json()["preferred_provider"] == "chatgpt_oauth"


@pytest.mark.asyncio
async def test_oidc_nonce_mismatch_rejected(tmp_path: Path) -> None:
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
                    "access_token": "tok-nonce-test",
                    "refresh_token": "rt-nonce-test",
                    "id_token": _make_jwt(
                        {
                            "sub": "sub-1",
                            "email": "nonce@example.com",
                            "nonce": "wrong-nonce-value",
                            "https://api.openai.com/auth": {"chatgpt_plan_type": "plus"},
                        }
                    ),
                    "expires_in": 3600,
                    "scope": SIWC_SCOPES,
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
        start = await oauth.start_authorization("default-admin")
        with pytest.raises(OpenAIOAuthError, match="nonce mismatch"):
            await oauth.handle_callback(code="c-bad-nonce", state=start["oauth_state"])
        st = await oauth.get_status("default-admin")
        assert st["state"] == "connection_failed"


@pytest.mark.asyncio
async def test_cross_user_oauth_callback_rejected(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1:8000",
    ) as client:
        ra = await client.post(
            "/api/auth/register",
            json={"username": "cb_alice", "password": "PasswordA123!"},
        )
        rb = await client.post(
            "/api/auth/register",
            json={"username": "cb_bob", "password": "PasswordB123!"},
        )
        headers_a = {"Authorization": f"Bearer {ra.json()['access_token']}"}
        headers_b = {"Authorization": f"Bearer {rb.json()['access_token']}"}

        start_a = await client.post("/api/oauth/chatgpt/start", json={}, headers=headers_a)
        assert start_a.status_code == 200
        state_a = start_a.json()["oauth_state"]

        # Bob presenting Alice's OAuth state while authenticated as Bob MUST be rejected
        hijack = await client.get(
            f"/api/oauth/chatgpt/callback?code=evil&state={state_a}&format=json",
            headers=headers_b,
        )
        assert hijack.status_code == 400


@pytest.mark.asyncio
async def test_double_consume_pending_state_fails_second_attempt(tmp_path: Path) -> None:
    app = create_app(_make_settings(tmp_path))
    async with app.router.lifespan_context(app):
        oauth = OpenAIOAuthService(
            repos=app.state.repos,
            vault=app.state.vault,
            settings=app.state.settings,
        )
        start = await oauth.start_authorization("default-admin")
        s_hash = hash_state(start["oauth_state"])
        now_iso = datetime.now(UTC).isoformat()

        r1, r2 = await asyncio.gather(
            app.state.repos.oauth.consume_pending_state(s_hash, now_iso=now_iso),
            app.state.repos.oauth.consume_pending_state(s_hash, now_iso=now_iso),
        )
        consumed = [r for r in (r1, r2) if r is not None]
        assert len(consumed) == 1



@pytest.mark.asyncio
async def test_dynamic_agent_client_name_hint_and_issued_client_id_reauth(tmp_path: Path) -> None:
    """Verify official SIWC spec:
    1. First-time registration sends client_id=dynamic_agent_client, ext_agent_host_id, agent_name_hint=ZCAE.
    2. Callback accepts OpenAI-issued client_id query param and exchanges token using THAT issued ID (not dynamic_agent_client).
    3. Reauthorization omits agent_name_hint, reuses issued client_id, and attaches login_hint/id_token_hint.
    """
    captured_token_forms: list[dict[str, str]] = []
    nonce_holder = {"nonce": ""}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": "https://auth.openai.com",
                    "authorization_endpoint": "https://auth.openai.com/api/accounts/authorize",
                    "token_endpoint": "https://auth.openai.com/oauth/token",
                    "revocation_endpoint": "https://auth.openai.com/oauth/revoke",
                },
            )
        if request.url.path == "/oauth/token":
            parsed = {k: v[0] for k, v in parse_qs(request.content.decode("utf-8")).items()}
            captured_token_forms.append(parsed)
            id_tok = _make_jwt(
                {
                    "sub": "user_spec_1",
                    "email": "pro@zcae.test",
                    "nonce": nonce_holder["nonce"],
                    "https://api.openai.com/auth": {"chatgpt_plan_type": "pro"},
                }
            )
            access_tok = _make_jwt(
                {
                    "sub": "user_spec_1",
                    "scope": f"openid profile email offline_access resource.invoke {PLAN_USAGE_SCOPE}",
                }
            )
            return httpx.Response(
                200,
                json={
                    "access_token": access_tok,
                    "refresh_token": "rt_spec_1",
                    "id_token": id_tok,
                    "expires_in": 3600,
                    "scope": f"openid profile email offline_access resource.invoke {PLAN_USAGE_SCOPE}",
                },
            )
        if request.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "gpt-5"}]})
        return httpx.Response(404, json={"error": "not found"})

    settings = _make_settings(tmp_path)
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        app.state.openai_oauth_service._transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
        ) as client:
            # 1) First-time registration
            start1 = await client.post("/api/oauth/chatgpt/start", json={})
            assert start1.status_code == 200
            qs1 = parse_qs(urlsplit(start1.json()["authorization_url"]).query)
            assert qs1["client_id"] == ["dynamic_agent_client"]
            assert qs1["agent_name_hint"] == ["ZCAE"]
            assert "ext_agent_host_id" in qs1 and qs1["ext_agent_host_id"][0]
            assert qs1["code_challenge_method"] == ["S256"]

            nonce_holder["nonce"] = qs1["nonce"][0]
            state1 = qs1["state"][0]

            # 2) Callback carries OpenAI-issued client_id query param
            cb1 = await client.get(
                f"/auth/callback?code=code_spec_1&state={state1}&client_id=issued_zcae_client_99&format=json"
            )
            assert cb1.status_code == 200, cb1.text
            assert cb1.json()["state"] == "connected"
            # Token exchange MUST use issued client_id, NOT dynamic_agent_client
            assert captured_token_forms[0]["client_id"] == "issued_zcae_client_99"

            # 3) Reauthorization omits agent_name_hint and reuses issued client_id + hints
            start2 = await client.post("/api/oauth/chatgpt/start", json={})
            assert start2.status_code == 200
            qs2 = parse_qs(urlsplit(start2.json()["authorization_url"]).query)
            assert qs2["client_id"] == ["issued_zcae_client_99"]
            assert "agent_name_hint" not in qs2
            assert qs2["ext_agent_host_id"] == qs1["ext_agent_host_id"]
            assert qs2.get("login_hint") == ["pro@zcae.test"]
            assert "id_token_hint" in qs2 and qs2["id_token_hint"][0]
