"""Official OpenAI 'Sign in with ChatGPT' (SIWC) OAuth 2.0 + PKCE (S256) service.

Implements both documented tracks:
- open_source_local (default): dynamic client registration (`dynamic_agent_client` +
  persistent `ext_agent_host_id`) and strict `http://127.0.0.1:<port>/auth/callback`.
- registered_client: pre-registered `OPENAI_SIWC_CLIENT_ID` and configured redirect URI
  (approval-gated commercial track).

SECURITY INVARIANTS:
- NEVER asks users for OpenAI API keys.
- NEVER collects ChatGPT passwords or browser cookies.
- NEVER calls internal `chatgpt.com/backend-api/*` endpoints.
- NEVER silently falls back to paid API billing.
- NEVER fakes a `connected` state without a real token exchange and scope verification.
- NEVER stores plaintext tokens in `oauth_connections` or returns them in API responses.
  Tokens live exclusively in the Fernet `secrets` vault keyed by `user_id`.
"""

from __future__ import annotations

import asyncio
import base64
import hmac
import json
import logging
import time
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx

from app.config import Settings
from app.repositories.base import RepositorySet
from app.security.crypto import SecretVault, SecretVaultError
from app.security.oauth_pkce import (
    RedirectURIError,
    compute_code_challenge,
    generate_code_verifier,
    generate_ext_agent_host_id,
    generate_nonce,
    generate_state,
    hash_state,
    validate_redirect_uri,
)

logger = logging.getLogger(__name__)

PROVIDER_NAME = "chatgpt"
DYNAMIC_CLIENT_ID = "dynamic_agent_client"
PLAN_USAGE_SCOPE = "chatgpt.tokens.use.direct"
SIWC_SCOPES = f"openid profile email offline_access resource.invoke {PLAN_USAGE_SCOPE}"
SIWC_RESOURCE = "https://api.openai.com/v1"
DEFAULT_APPROVAL_URL = "https://openai.com/form/sign-in-with-chatgpt-interest/"
PENDING_STATE_TTL_SECONDS = 600
DISCOVERY_CACHE_TTL_SECONDS = 3600

ELIGIBLE_PLANS = frozenset({"go", "plus", "pro", "business", "team", "enterprise"})
INELIGIBLE_PLANS = frozenset({"free"})


class ChatGPTOAuthState(StrEnum):
    NOT_CONNECTED = "not_connected"
    CONNECTING = "connecting"
    AUTHORIZATION_REQUIRED = "authorization_required"
    CONNECTED = "connected"
    EXPIRED = "expired"
    CONNECTION_FAILED = "connection_failed"
    DISCONNECTED = "disconnected"


class OpenAIOAuthError(RuntimeError):
    """Structured error raised during OpenAI SIWC OAuth operations."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "oauth_error",
        status_code: int = 400,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def access_token_vault_key(user_id: str) -> str:
    return f"oauth:{PROVIDER_NAME}:{user_id}:access_token"


def refresh_token_vault_key(user_id: str) -> str:
    return f"oauth:{PROVIDER_NAME}:{user_id}:refresh_token"


def id_token_vault_key(user_id: str) -> str:
    return f"oauth:{PROVIDER_NAME}:{user_id}:id_token"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt
    except Exception:
        return None


def _decode_jwt_payload(jwt_token: str | None) -> dict[str, Any]:
    """Decode JWT payload claims (base64url) without logging raw token contents.

    Note: Tokens are received directly over TLS from OpenAI's official token endpoint.
    """
    if not jwt_token or "." not in jwt_token:
        return {}
    parts = jwt_token.split(".")
    if len(parts) < 2:
        return {}
    try:
        payload_b64 = parts[1]
        padding = "=" * (-len(payload_b64) % 4)
        raw = base64.urlsafe_b64decode((payload_b64 + padding).encode("ascii"))
        parsed = json.loads(raw.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _extract_scopes(raw_scope: Any) -> list[str]:
    if isinstance(raw_scope, list):
        return [str(s).strip() for s in raw_scope if str(s).strip()]
    if isinstance(raw_scope, str):
        return [part.strip() for part in raw_scope.split() if part.strip()]
    return []


def _extract_claims(
    id_token: str | None, access_token: str | None
) -> tuple[str | None, str | None, str | None]:
    """Extract (account_email, account_sub, plan_type) from OIDC ID token / access token claims."""
    id_claims = _decode_jwt_payload(id_token)
    access_claims = _decode_jwt_payload(access_token)

    email = id_claims.get("email") or access_claims.get("email")
    sub = id_claims.get("sub") or access_claims.get("sub")

    auth_ns = id_claims.get("https://api.openai.com/auth")
    if not isinstance(auth_ns, dict):
        auth_ns = access_claims.get("https://api.openai.com/auth")
    if not isinstance(auth_ns, dict):
        auth_ns = {}

    plan_type = (
        auth_ns.get("chatgpt_plan_type")
        or auth_ns.get("plan_type")
        or id_claims.get("plan_type")
        or access_claims.get("plan_type")
    )
    return (
        str(email).strip().lower() if email else None,
        str(sub).strip() if sub else None,
        str(plan_type).strip().lower() if plan_type else None,
    )


def _evaluate_plan_eligibility(plan_type: str | None) -> tuple[bool | None, str]:
    """Return (eligible_bool_or_none, human_readable_note)."""
    if not plan_type:
        return (
            None,
            "Plan tier not reported in token claims. Eligible plans for plan-backed usage: Go, Plus, Pro, Business.",
        )
    norm = plan_type.strip().lower()
    if norm in ELIGIBLE_PLANS:
        return (
            True,
            f"ChatGPT '{plan_type}' plan is eligible for plan-backed requests (subject to your OpenAI app usage limits).",
        )
    if norm in INELIGIBLE_PLANS:
        return (
            False,
            "ChatGPT 'Free' plan is not eligible for plan-backed API requests. "
            "ZCAE will NOT fall back to paid API-key billing. Upgrade to Go, Plus, Pro, or Business, "
            "or choose a local/free provider (Ollama, Gemini, Groq, OpenRouter).",
        )
    return (
        None,
        f"Unrecognized ChatGPT plan tier '{plan_type}'. Verify eligibility in ChatGPT Settings > Usage > App limits.",
    )


def _validate_discovery_endpoint(url: str | None, issuer_host: str, fallback: str) -> str:
    if not url or not isinstance(url, str):
        return fallback
    parsed = urlsplit(url.strip())
    if parsed.scheme != "https" or not parsed.hostname:
        return fallback
    host = parsed.hostname.lower()
    if host == issuer_host or host.endswith(f".{issuer_host}"):
        return url.strip()
    return fallback


class OpenAIOAuthService:
    """Manages per-user OpenAI SIWC OAuth connections, discovery, PKCE, refresh rotation, and revocation."""

    def __init__(
        self,
        *,
        repos: RepositorySet,
        vault: SecretVault,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.repos = repos
        self.vault = vault
        self.settings = settings
        self._transport = transport
        self._refresh_locks: dict[str, asyncio.Lock] = {}
        self._discovery_cache: dict[str, Any] | None = None
        self._discovery_cached_at: float = 0.0

    def _get_refresh_lock(self, user_id: str) -> asyncio.Lock:
        lock = self._refresh_locks.get(user_id)
        if lock is None:
            if len(self._refresh_locks) >= 256:
                stale_keys = [k for k, lk in self._refresh_locks.items() if not lk.locked()]
                for k in stale_keys:
                    self._refresh_locks.pop(k, None)
            lock = asyncio.Lock()
            self._refresh_locks[user_id] = lock
        return lock

    @property
    def mode(self) -> str:
        raw = (self.settings.openai_siwc_mode or "open_source_local").strip().lower()
        return raw if raw in {"open_source_local", "registered_client"} else "open_source_local"

    @property
    def issuer(self) -> str:
        return (self.settings.openai_siwc_issuer or "https://auth.openai.com").strip().rstrip("/")

    @property
    def api_base_url(self) -> str:
        return (self.settings.openai_siwc_api_base_url or "https://api.openai.com/v1").strip().rstrip("/")

    @property
    def approval_url(self) -> str:
        return (self.settings.openai_siwc_approval_url or DEFAULT_APPROVAL_URL).strip()

    @property
    def requires_approval(self) -> bool:
        return self.mode == "registered_client" and not bool(self.settings.openai_siwc_client_id.strip())

    def default_callback_url(self) -> str:
        configured = (self.settings.openai_siwc_redirect_uri or "").strip()
        if configured:
            return configured
        port = int(self.settings.app_port or 8000)
        return f"http://127.0.0.1:{port}/auth/callback"

    def is_runtime_configured(self) -> bool:
        if self.mode == "open_source_local":
            return True
        return bool(self.settings.openai_siwc_client_id.strip() and self.settings.openai_siwc_redirect_uri.strip())

    def _fallback_discovery(self) -> dict[str, str]:
        base = self.issuer
        return {
            "issuer": base,
            "authorization_endpoint": f"{base}/api/accounts/authorize",
            "token_endpoint": f"{base}/api/accounts/oauth/token",
            "revocation_endpoint": f"{base}/oauth/revoke",
            "jwks_uri": f"{base}/.well-known/jwks.json",
        }

    async def discover_metadata(self, *, force_refresh: bool = False) -> dict[str, str]:
        """Resolve OIDC endpoints dynamically from `/.well-known/openid-configuration`."""
        now = time.monotonic()
        if (
            not force_refresh
            and self._discovery_cache is not None
            and (now - self._discovery_cached_at) < DISCOVERY_CACHE_TTL_SECONDS
        ):
            return dict(self._discovery_cache)

        fallbacks = self._fallback_discovery()
        discovery_url = f"{self.issuer}/.well-known/openid-configuration"
        issuer_host = (urlsplit(self.issuer).hostname or "auth.openai.com").lower()

        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(10.0, connect=5.0),
                transport=self._transport,
            ) as client:
                resp = await client.get(discovery_url, headers={"Accept": "application/json"})
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, dict):
                    resolved = {
                        "issuer": str(data.get("issuer") or fallbacks["issuer"]),
                        "authorization_endpoint": _validate_discovery_endpoint(
                            data.get("authorization_endpoint"),
                            issuer_host,
                            fallbacks["authorization_endpoint"],
                        ),
                        "token_endpoint": _validate_discovery_endpoint(
                            data.get("token_endpoint"),
                            issuer_host,
                            fallbacks["token_endpoint"],
                        ),
                        "revocation_endpoint": _validate_discovery_endpoint(
                            data.get("revocation_endpoint"),
                            issuer_host,
                            fallbacks["revocation_endpoint"],
                        ),
                        "jwks_uri": _validate_discovery_endpoint(
                            data.get("jwks_uri"),
                            issuer_host,
                            fallbacks["jwks_uri"],
                        ),
                    }
                    self._discovery_cache = resolved
                    self._discovery_cached_at = now
                    return dict(resolved)
        except Exception as exc:
            logger.warning("OIDC discovery failed (%s); using documented fallback endpoints.", exc)

        self._discovery_cache = fallbacks
        self._discovery_cached_at = now
        return dict(fallbacks)

    async def _store_token(self, key: str, value: str | None) -> None:
        if value:
            await self.repos.settings.set_secret_ciphertext(
                key,
                self.vault.encrypt(value),
                self.vault.mask(value),
            )

    async def _load_token(self, key: str) -> str | None:
        pair = await self.repos.settings.get_secret_ciphertext(key)
        if not pair:
            return None
        ciphertext, _hint = pair
        try:
            return self.vault.decrypt(ciphertext)
        except SecretVaultError:
            return None

    async def _wipe_tokens(self, user_id: str) -> None:
        await self.repos.settings.delete_secret(access_token_vault_key(user_id))
        await self.repos.settings.delete_secret(refresh_token_vault_key(user_id))
        await self.repos.settings.delete_secret(id_token_vault_key(user_id))

    def _format_status(self, conn: dict[str, Any] | None) -> dict[str, Any]:
        callback_url = self.default_callback_url()
        configured = self.is_runtime_configured()
        if conn is None:
            return {
                "state": ChatGPTOAuthState.NOT_CONNECTED.value,
                "provider": PROVIDER_NAME,
                "configured": configured,
                "mode": self.mode,
                "account_email": None,
                "plan_type": None,
                "eligible": None,
                "eligibility_note": (
                    "Commercial hosted mode requires OpenAI partner approval."
                    if self.requires_approval
                    else "Open-source local-runtime track: Go, Plus, Pro, and Business plans are eligible. No API key required."
                ),
                "granted_scopes": [],
                "has_plan_usage_scope": False,
                "expires_at": None,
                "earliest_refresh_at": None,
                "last_verified_at": None,
                "last_error": None,
                "requires_approval": self.requires_approval,
                "approval_url": self.approval_url,
                "callback_url": callback_url,
            }

        state = str(conn.get("state") or ChatGPTOAuthState.NOT_CONNECTED.value)
        plan_type = conn.get("plan_type")
        eligible, eligibility_note = _evaluate_plan_eligibility(plan_type)
        if self.requires_approval:
            eligibility_note = (
                "Commercial hosted mode requires a pre-registered OpenAI OAuth client ID "
                f"(apply at {self.approval_url})."
            )

        return {
            "state": state,
            "provider": PROVIDER_NAME,
            "configured": configured,
            "mode": str(conn.get("mode") or self.mode),
            "account_email": conn.get("account_email"),
            "plan_type": plan_type,
            "eligible": eligible,
            "eligibility_note": eligibility_note,
            "granted_scopes": list(conn.get("granted_scopes") or []),
            "has_plan_usage_scope": bool(conn.get("has_plan_usage_scope")),
            "expires_at": conn.get("expires_at"),
            "earliest_refresh_at": conn.get("earliest_refresh_at"),
            "last_verified_at": conn.get("last_verified_at"),
            "last_error": conn.get("last_error"),
            "requires_approval": self.requires_approval,
            "approval_url": self.approval_url,
            "callback_url": callback_url,
        }

    async def get_status(self, user_id: str) -> dict[str, Any]:
        conn = await self.repos.oauth.get_connection(user_id, PROVIDER_NAME)
        return self._format_status(conn)

    async def start_authorization(
        self,
        user_id: str,
        *,
        redirect_uri_override: str | None = None,
    ) -> dict[str, Any]:
        """Initiate an OAuth 2.0 Authorization Code + PKCE (S256) flow for `user_id`."""
        if not self.is_runtime_configured():
            await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "mode": self.mode,
                    "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                    "last_error": (
                        "OpenAI registered_client mode requires OPENAI_SIWC_CLIENT_ID and "
                        "OPENAI_SIWC_REDIRECT_URI. Apply for approval at the provided approval URL."
                    ),
                },
            )
            raise OpenAIOAuthError(
                "Registered client mode is not configured. Set OPENAI_SIWC_CLIENT_ID and "
                "OPENAI_SIWC_REDIRECT_URI, or use open_source_local mode.",
                code="not_configured",
                status_code=400,
            )

        raw_redirect = (redirect_uri_override or self.default_callback_url()).strip()
        expected_uri = (
            self.settings.openai_siwc_redirect_uri.strip()
            if self.mode == "registered_client" and self.settings.openai_siwc_redirect_uri.strip()
            else None
        )
        try:
            redirect_uri = validate_redirect_uri(
                raw_redirect,
                mode=self.mode,
                expected_uri=expected_uri,
            )
        except RedirectURIError as exc:
            raise OpenAIOAuthError(str(exc), code="invalid_redirect_uri", status_code=400) from exc

        existing = await self.repos.oauth.get_connection(user_id, PROVIDER_NAME)
        ext_agent_host_id: str | None = None
        if self.mode == "open_source_local":
            ext_agent_host_id = (
                str(existing["ext_agent_host_id"])
                if existing and existing.get("ext_agent_host_id")
                else generate_ext_agent_host_id()
            )
            client_id = (
                str(existing["client_id"])
                if existing and existing.get("client_id")
                else DYNAMIC_CLIENT_ID
            )
        else:
            client_id = self.settings.openai_siwc_client_id.strip()

        await self.repos.oauth.upsert_connection(
            user_id,
            PROVIDER_NAME,
            {
                "mode": self.mode,
                "state": ChatGPTOAuthState.CONNECTING.value,
                "client_id": client_id,
                "ext_agent_host_id": ext_agent_host_id,
                "last_error": None,
            },
        )

        discovery = await self.discover_metadata()
        verifier = generate_code_verifier(64)
        challenge = compute_code_challenge(verifier)
        oauth_state = generate_state(32)
        nonce = generate_nonce(24)
        expires_at = (_utc_now() + timedelta(seconds=PENDING_STATE_TTL_SECONDS)).isoformat()

        await self.repos.oauth.cleanup_expired_states(_utc_now().isoformat())
        await self.repos.oauth.create_pending_state(
            {
                "state_hash": hash_state(oauth_state),
                "user_id": user_id,
                "provider": PROVIDER_NAME,
                "redirect_uri": redirect_uri,
                "code_verifier_ciphertext": self.vault.encrypt(verifier),
                "nonce": nonce,
                "client_id": client_id,
                "ext_agent_host_id": ext_agent_host_id,
                "mode": self.mode,
                "expires_at": expires_at,
            }
        )

        params: dict[str, str] = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": SIWC_SCOPES,
            "resource": SIWC_RESOURCE,
            "state": oauth_state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        if ext_agent_host_id:
            params["ext_agent_host_id"] = ext_agent_host_id
        if self.mode == "open_source_local":
            if client_id == DYNAMIC_CLIENT_ID:
                params["agent_name_hint"] = "ZCAE"
            else:
                # Reauthorization: omit agent_name_hint and attach retained hints per OpenAI SIWC spec
                retained_id_token = await self._load_token(id_token_vault_key(user_id))
                if retained_id_token:
                    params["id_token_hint"] = retained_id_token
                if existing and existing.get("account_email"):
                    params["login_hint"] = str(existing["account_email"])

        authorization_url = f"{discovery['authorization_endpoint']}?{urlencode(params)}"

        await self.repos.oauth.upsert_connection(
            user_id,
            PROVIDER_NAME,
            {
                "mode": self.mode,
                "state": ChatGPTOAuthState.AUTHORIZATION_REQUIRED.value,
                "client_id": client_id,
                "ext_agent_host_id": ext_agent_host_id,
                "last_error": None,
            },
        )

        return {
            "state": ChatGPTOAuthState.AUTHORIZATION_REQUIRED.value,
            "status": ChatGPTOAuthState.AUTHORIZATION_REQUIRED.value,
            "authorization_url": authorization_url,
            "callback_url": redirect_uri,
            "oauth_state": oauth_state,
            "mode": self.mode,
            "requires_approval": self.requires_approval,
            "approval_url": self.approval_url,
        }

    async def handle_callback(
        self,
        *,
        code: str | None = None,
        state: str | None = None,
        error: str | None = None,
        error_description: str | None = None,
        expected_user_id: str | None = None,
        callback_client_id: str | None = None,
    ) -> dict[str, Any]:
        """Validate CSRF state, exchange authorization code with PKCE verifier, and verify scopes."""
        if not state or not state.strip():
            raise OpenAIOAuthError(
                "Missing OAuth state parameter.",
                code="missing_state",
                status_code=400,
            )

        now_iso = _utc_now().isoformat()
        pending = await self.repos.oauth.consume_pending_state(
            hash_state(state.strip()),
            now_iso=now_iso,
            expected_user_id=expected_user_id,
        )
        if pending is None:
            raise OpenAIOAuthError(
                "Invalid, expired, or already-used OAuth state parameter.",
                code="invalid_state",
                status_code=400,
            )

        user_id = str(pending["user_id"])

        if error:
            detail = (error_description or error).strip()[:400]
            conn = await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                    "last_error": f"Authorization denied or failed: {detail}",
                    "has_plan_usage_scope": False,
                },
            )
            return self._format_status(conn)

        if not code or not code.strip():
            conn = await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                    "last_error": "Authorization callback did not include an authorization code.",
                    "has_plan_usage_scope": False,
                },
            )
            return self._format_status(conn)

        try:
            code_verifier = self.vault.decrypt(pending["code_verifier_ciphertext"])
        except SecretVaultError as exc:
            conn = await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                    "last_error": "Failed to decrypt PKCE verifier from vault.",
                    "has_plan_usage_scope": False,
                },
            )
            raise OpenAIOAuthError(
                "Failed to decrypt PKCE verifier.",
                code="vault_error",
                status_code=500,
            ) from exc

        exchange_client_id = (
            callback_client_id.strip()
            if callback_client_id and callback_client_id.strip()
            else str(pending["client_id"])
        )
        discovery = await self.discover_metadata()
        form_data = {
            "grant_type": "authorization_code",
            "code": code.strip(),
            "redirect_uri": pending["redirect_uri"],
            "client_id": exchange_client_id,
            "code_verifier": code_verifier,
        }

        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(15.0, connect=5.0),
                transport=self._transport,
            ) as client:
                resp = await client.post(
                    discovery["token_endpoint"],
                    data=form_data,
                    headers={
                        "Content-Type": "application/x-www-form-urlencoded",
                        "Accept": "application/json",
                    },
                )
        except httpx.HTTPError as exc:
            conn = await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                    "last_error": f"Token exchange network error: {exc}",
                    "has_plan_usage_scope": False,
                },
            )
            raise OpenAIOAuthError(
                f"Token exchange failed due to network error: {exc}",
                code="token_exchange_network_error",
                status_code=502,
            ) from exc

        if resp.status_code >= 400:
            err_msg = self._extract_oauth_error(resp)
            conn = await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                    "last_error": f"Token exchange failed (HTTP {resp.status_code}): {err_msg}",
                    "has_plan_usage_scope": False,
                },
            )
            raise OpenAIOAuthError(
                f"Token exchange failed: {err_msg}",
                code="token_exchange_failed",
                status_code=502,
            )

        try:
            token_data = resp.json()
        except Exception as exc:
            await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                    "last_error": "Token endpoint returned invalid JSON.",
                    "has_plan_usage_scope": False,
                },
            )
            raise OpenAIOAuthError(
                "Token endpoint returned invalid JSON.",
                code="invalid_token_response",
                status_code=502,
            ) from exc

        access_token = str(token_data.get("access_token") or "").strip()
        refresh_token = str(token_data.get("refresh_token") or "").strip()
        id_token = str(token_data.get("id_token") or "").strip() or None
        if not access_token:
            await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                    "last_error": "Token response did not include an access_token.",
                    "has_plan_usage_scope": False,
                },
            )
            raise OpenAIOAuthError(
                "Token response missing access_token.",
                code="missing_access_token",
                status_code=502,
            )

        issued_client_id = str(token_data.get("client_id") or exchange_client_id).strip()
        granted_scopes = _extract_scopes(token_data.get("scope"))
        has_plan_usage = PLAN_USAGE_SCOPE in granted_scopes

        expires_in = int(token_data.get("expires_in") or 3600)
        expires_at = (_utc_now() + timedelta(seconds=max(60, expires_in))).isoformat()
        earliest_refresh_raw = token_data.get("earliest_refresh_at")
        earliest_refresh_at = (
            str(earliest_refresh_raw)
            if isinstance(earliest_refresh_raw, str) and earliest_refresh_raw
            else None
        )

        expected_nonce = str(pending.get("nonce") or "").strip()
        if id_token and expected_nonce:
            id_claims = _decode_jwt_payload(id_token)
            token_nonce = id_claims.get("nonce")
            if not token_nonce or not hmac.compare_digest(
                str(token_nonce), expected_nonce
            ):
                nonce_err = (
                    "OIDC nonce missing in ID token."
                    if not token_nonce
                    else "OIDC nonce mismatch in ID token."
                )
                await self.repos.oauth.upsert_connection(
                    user_id,
                    PROVIDER_NAME,
                    {
                        "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                        "last_error": f"{nonce_err} Authorization rejected for security.",
                        "has_plan_usage_scope": False,
                    },
                )
                raise OpenAIOAuthError(
                    nonce_err,
                    code="invalid_nonce",
                    status_code=400,
                )

        account_email, account_sub, plan_type = _extract_claims(id_token, access_token)
        eligible, eligibility_note = _evaluate_plan_eligibility(plan_type)

        # Strict honesty: if user unchecked chatgpt.tokens.use.direct, DO NOT mark connected
        # and do not persist unusable inference tokens in the vault.
        if not has_plan_usage:
            await self._wipe_tokens(user_id)
            next_state = ChatGPTOAuthState.AUTHORIZATION_REQUIRED.value
            last_error = (
                "Identity sign-in succeeded, but 'Use your ChatGPT plan' "
                f"({PLAN_USAGE_SCOPE}) was not granted. Re-authorize and keep plan usage enabled "
                "to use ChatGPT as your AI brain. ZCAE will NOT fall back to paid API-key billing."
            )
        elif eligible is False:
            await self._wipe_tokens(user_id)
            next_state = ChatGPTOAuthState.CONNECTION_FAILED.value
            last_error = eligibility_note
        else:
            # Store tokens encrypted in Fernet vault (NEVER in oauth_connections).
            await self._store_token(access_token_vault_key(user_id), access_token)
            if refresh_token:
                await self._store_token(refresh_token_vault_key(user_id), refresh_token)
            if id_token:
                await self._store_token(id_token_vault_key(user_id), id_token)
            next_state = ChatGPTOAuthState.CONNECTED.value
            last_error = None

        effective_plan_usage_scope = has_plan_usage and (eligible is not False)
        conn = await self.repos.oauth.upsert_connection(
            user_id,
            PROVIDER_NAME,
            {
                "mode": pending["mode"],
                "state": next_state,
                "client_id": issued_client_id,
                "ext_agent_host_id": pending.get("ext_agent_host_id"),
                "account_email": account_email,
                "account_sub": account_sub,
                "plan_type": plan_type,
                "granted_scopes": granted_scopes,
                "has_plan_usage_scope": effective_plan_usage_scope,
                "expires_at": expires_at,
                "earliest_refresh_at": earliest_refresh_at,
                "connected_at": now_iso if effective_plan_usage_scope else None,
                "disconnected_at": None,
                "last_error": last_error,
            },
        )
        await self.repos.audit.log(
            actor=user_id,
            action="oauth_chatgpt_callback",
            entity_type="oauth_connection",
            entity_id=conn["id"],
            details={
                "state": next_state,
                "has_plan_usage_scope": effective_plan_usage_scope,
                "plan_type": plan_type,
            },
        )
        return self._format_status(conn)

    async def refresh_tokens(
        self,
        user_id: str,
        *,
        force: bool = False,
        observed_token: str | None = None,
    ) -> dict[str, Any]:
        """Serialize rotating token refresh per user_id using an asyncio.Lock."""
        lock = self._get_refresh_lock(user_id)
        async with lock:
            conn = await self.repos.oauth.get_connection(user_id, PROVIDER_NAME)
            if conn is None:
                raise OpenAIOAuthError(
                    "ChatGPT account is not connected.",
                    code="not_connected",
                    status_code=400,
                )

            current_access = await self._load_token(access_token_vault_key(user_id))
            # Double-check pattern: if another coroutine already refreshed while we waited for the lock,
            # return the freshly refreshed connection instead of re-sending a spent rotating refresh token!
            if observed_token and current_access and current_access != observed_token:
                return self._format_status(conn)

            if not force:
                earliest = _parse_iso(conn.get("earliest_refresh_at"))
                if earliest is not None and _utc_now() < earliest and current_access:
                    return self._format_status(conn)

            refresh_token = await self._load_token(refresh_token_vault_key(user_id))
            if not refresh_token:
                await self._wipe_tokens(user_id)
                updated = await self.repos.oauth.upsert_connection(
                    user_id,
                    PROVIDER_NAME,
                    {
                        "state": ChatGPTOAuthState.EXPIRED.value,
                        "has_plan_usage_scope": False,
                        "last_error": "No refresh token available. Please reconnect your ChatGPT account.",
                    },
                )
                return self._format_status(updated)

            client_id = str(conn.get("client_id") or self.settings.openai_siwc_client_id or DYNAMIC_CLIENT_ID)
            discovery = await self.discover_metadata()

            try:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(15.0, connect=5.0),
                    transport=self._transport,
                ) as client:
                    resp = await client.post(
                        discovery["token_endpoint"],
                        data={
                            "grant_type": "refresh_token",
                            "refresh_token": refresh_token,
                            "client_id": client_id,
                            "resource": SIWC_RESOURCE,
                        },
                        headers={
                            "Content-Type": "application/x-www-form-urlencoded",
                            "Accept": "application/json",
                        },
                    )
            except httpx.HTTPError as exc:
                updated = await self.repos.oauth.upsert_connection(
                    user_id,
                    PROVIDER_NAME,
                    {
                        "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                        "last_error": f"Token refresh network error: {exc}",
                    },
                )
                raise OpenAIOAuthError(
                    f"Token refresh failed due to network error: {exc}",
                    code="refresh_network_error",
                    status_code=502,
                ) from exc

            if resp.status_code >= 400:
                err_msg = self._extract_oauth_error(resp)
                is_revoked = resp.status_code in {400, 401} or "invalid_grant" in err_msg.lower()
                if is_revoked:
                    await self._wipe_tokens(user_id)
                    updated = await self.repos.oauth.upsert_connection(
                        user_id,
                        PROVIDER_NAME,
                        {
                            "state": ChatGPTOAuthState.EXPIRED.value,
                            "has_plan_usage_scope": False,
                            "last_error": f"ChatGPT session expired or revoked: {err_msg}",
                        },
                    )
                    raise OpenAIOAuthError(
                        f"ChatGPT session expired or revoked: {err_msg}",
                        code="expired",
                        status_code=401,
                    )
                updated = await self.repos.oauth.upsert_connection(
                    user_id,
                    PROVIDER_NAME,
                    {
                        "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                        "last_error": f"Token refresh failed (HTTP {resp.status_code}): {err_msg}",
                    },
                )
                raise OpenAIOAuthError(
                    f"Token refresh failed: {err_msg}",
                    code="refresh_failed",
                    status_code=502,
                )

            token_data = resp.json()
            new_access = str(token_data.get("access_token") or "").strip()
            new_refresh = str(token_data.get("refresh_token") or "").strip()
            new_id = str(token_data.get("id_token") or "").strip() or None
            if not new_access:
                raise OpenAIOAuthError(
                    "Refresh response did not include an access_token.",
                    code="missing_access_token",
                    status_code=502,
                )

            # Persist replacement tokens immediately (rotating refresh token!).
            await self._store_token(access_token_vault_key(user_id), new_access)
            if new_refresh:
                await self._store_token(refresh_token_vault_key(user_id), new_refresh)
            if new_id:
                await self._store_token(id_token_vault_key(user_id), new_id)

            expires_in = int(token_data.get("expires_in") or 3600)
            expires_at = (_utc_now() + timedelta(seconds=max(60, expires_in))).isoformat()
            earliest_raw = token_data.get("earliest_refresh_at")
            earliest_refresh_at = (
                str(earliest_raw)
                if isinstance(earliest_raw, str) and earliest_raw
                else conn.get("earliest_refresh_at")
            )

            scopes = (
                _extract_scopes(token_data.get("scope"))
                if token_data.get("scope") is not None
                else list(conn.get("granted_scopes") or [])
            )
            has_plan_usage = PLAN_USAGE_SCOPE in scopes
            account_email, account_sub, plan_type = _extract_claims(new_id, new_access)

            next_state = (
                ChatGPTOAuthState.CONNECTED.value
                if has_plan_usage
                else ChatGPTOAuthState.AUTHORIZATION_REQUIRED.value
            )
            updated = await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "state": next_state,
                    "client_id": str(token_data.get("client_id") or client_id).strip(),
                    "account_email": account_email or conn.get("account_email"),
                    "account_sub": account_sub or conn.get("account_sub"),
                    "plan_type": plan_type or conn.get("plan_type"),
                    "granted_scopes": scopes,
                    "has_plan_usage_scope": has_plan_usage,
                    "expires_at": expires_at,
                    "earliest_refresh_at": earliest_refresh_at,
                    "last_error": None if has_plan_usage else f"Missing {PLAN_USAGE_SCOPE} scope.",
                },
            )
            return self._format_status(updated)

    async def get_valid_access_token(self, user_id: str) -> tuple[str, dict[str, Any]]:
        """Return a valid Bearer access token for `user_id`, refreshing once if expiring/expired."""
        conn = await self.repos.oauth.get_connection(user_id, PROVIDER_NAME)
        if conn is None:
            raise OpenAIOAuthError(
                "ChatGPT account is not connected. Please connect your ChatGPT account first.",
                code="not_connected",
                status_code=401,
            )

        state = str(conn.get("state") or "")
        if state in {
            ChatGPTOAuthState.NOT_CONNECTED.value,
            ChatGPTOAuthState.DISCONNECTED.value,
        }:
            raise OpenAIOAuthError(
                "ChatGPT account is disconnected. Please reconnect to continue.",
                code="not_connected",
                status_code=401,
            )

        if not conn.get("has_plan_usage_scope"):
            raise OpenAIOAuthError(
                "Your ChatGPT connection does not include plan-usage permission "
                f"({PLAN_USAGE_SCOPE}). Re-authorize with plan usage enabled.",
                code="missing_scope",
                status_code=403,
            )

        access_token = await self._load_token(access_token_vault_key(user_id))
        expires_at = _parse_iso(conn.get("expires_at"))
        needs_refresh = (
            not access_token
            or state == ChatGPTOAuthState.EXPIRED.value
            or (expires_at is not None and _utc_now() >= expires_at - timedelta(seconds=60))
        )
        if needs_refresh:
            await self.refresh_tokens(user_id, force=True, observed_token=access_token)
            conn = await self.repos.oauth.get_connection(user_id, PROVIDER_NAME)
            access_token = await self._load_token(access_token_vault_key(user_id))

        if not access_token or conn is None:
            raise OpenAIOAuthError(
                "ChatGPT session expired. Please reconnect your ChatGPT account.",
                code="expired",
                status_code=401,
            )
        return access_token, conn

    async def verify_connection(self, user_id: str) -> tuple[bool, list[str], dict[str, Any]]:
        """Verify current access token against official `GET /v1/models` and update state."""
        try:
            access_token, _conn = await self.get_valid_access_token(user_id)
        except OpenAIOAuthError:
            status = await self.get_status(user_id)
            return False, [], status

        url = f"{self.api_base_url}/models"
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(12.0, connect=5.0),
                transport=self._transport,
            ) as client:
                resp = await client.get(
                    url,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Accept": "application/json",
                    },
                )
        except httpx.HTTPError as exc:
            updated = await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                    "last_error": f"Verification network error: {exc}",
                },
            )
            return False, [], self._format_status(updated)

        if resp.status_code == 401:
            # Retry once after forced refresh.
            try:
                await self.refresh_tokens(user_id, force=True, observed_token=access_token)
                refreshed = await self._load_token(access_token_vault_key(user_id))
                if refreshed:
                    async with httpx.AsyncClient(
                        timeout=httpx.Timeout(12.0, connect=5.0),
                        transport=self._transport,
                    ) as client:
                        resp = await client.get(
                            url,
                            headers={
                                "Authorization": f"Bearer {refreshed}",
                                "Accept": "application/json",
                            },
                        )
            except OpenAIOAuthError:
                return False, [], await self.get_status(user_id)

        if resp.status_code == 401:
            await self._wipe_tokens(user_id)
            updated = await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "state": ChatGPTOAuthState.EXPIRED.value,
                    "has_plan_usage_scope": False,
                    "last_error": "Access token rejected (HTTP 401). Please reconnect ChatGPT.",
                },
            )
            return False, [], self._format_status(updated)

        if resp.status_code >= 400:
            err_msg = self._extract_oauth_error(resp)
            updated = await self.repos.oauth.upsert_connection(
                user_id,
                PROVIDER_NAME,
                {
                    "state": ChatGPTOAuthState.CONNECTION_FAILED.value,
                    "last_error": f"Verification failed (HTTP {resp.status_code}): {err_msg}",
                },
            )
            return False, [], self._format_status(updated)

        models: list[str] = []
        try:
            payload = resp.json()
            for item in payload.get("data") or []:
                if isinstance(item, dict) and item.get("id"):
                    models.append(str(item["id"]))
        except Exception:
            models = []

        updated = await self.repos.oauth.upsert_connection(
            user_id,
            PROVIDER_NAME,
            {
                "state": ChatGPTOAuthState.CONNECTED.value,
                "last_verified_at": _utc_now().isoformat(),
                "last_error": None,
            },
        )
        return True, models, self._format_status(updated)

    async def disconnect(self, user_id: str) -> dict[str, Any]:
        """Revoke refresh token at OpenAI's revocation endpoint (best-effort) and wipe vault."""
        conn = await self.repos.oauth.get_connection(user_id, PROVIDER_NAME)
        refresh_token = await self._load_token(refresh_token_vault_key(user_id))
        client_id = (
            str(conn.get("client_id"))
            if conn and conn.get("client_id")
            else (self.settings.openai_siwc_client_id or DYNAMIC_CLIENT_ID)
        )

        if refresh_token:
            discovery = await self.discover_metadata()
            revocation_url = discovery.get("revocation_endpoint")
            if revocation_url:
                try:
                    async with httpx.AsyncClient(
                        timeout=httpx.Timeout(10.0, connect=5.0),
                        transport=self._transport,
                    ) as client:
                        await client.post(
                            revocation_url,
                            data={
                                "token": refresh_token,
                                "token_type_hint": "refresh_token",
                                "client_id": client_id,
                            },
                            headers={"Content-Type": "application/x-www-form-urlencoded"},
                        )
                except Exception as exc:
                    logger.warning("Best-effort token revocation failed: %s", exc)

        await self._wipe_tokens(user_id)
        updated = await self.repos.oauth.upsert_connection(
            user_id,
            PROVIDER_NAME,
            {
                "state": ChatGPTOAuthState.DISCONNECTED.value,
                "account_email": None,
                "account_sub": None,
                "plan_type": None,
                "granted_scopes": [],
                "has_plan_usage_scope": False,
                "expires_at": None,
                "earliest_refresh_at": None,
                "last_error": None,
                "disconnected_at": _utc_now().isoformat(),
            },
        )
        await self.repos.audit.log(
            actor=user_id,
            action="oauth_chatgpt_disconnected",
            entity_type="oauth_connection",
            entity_id=updated["id"],
        )
        return self._format_status(updated)

    @staticmethod
    def _extract_oauth_error(resp: httpx.Response) -> str:
        try:
            body = resp.json()
            if isinstance(body, dict):
                err = body.get("error")
                if isinstance(err, dict):
                    return str(err.get("message") or err.get("code") or resp.text)[:300]
                desc = body.get("error_description") or body.get("message")
                if err and desc:
                    return f"{err}: {desc}"[:300]
                if err or desc:
                    return str(err or desc)[:300]
        except Exception:
            pass
        return (resp.text or f"HTTP {resp.status_code}")[:300]
