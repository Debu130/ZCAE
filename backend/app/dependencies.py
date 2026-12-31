"""FastAPI dependency providers for repositories, vault, auth, and event bus."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status

from app.config import Settings
from app.db.connection import DatabaseManager
from app.repositories.base import RepositorySet
from app.security.auth import (
    SESSION_COOKIE_NAME,
    LoginRateLimiter,
    derive_signing_key,
    extract_token_from_request,
    verify_session_token,
)
from app.security.crypto import SecretVault
from app.services.ai_hub.hub import AIHub
from app.services.alerts import AlertService, EventBus
from app.services.analytics import AnalyticsService
from app.services.autonomy import AutonomyEngine
from app.services.sales_brain import SalesBrain
from app.workers.followup_worker import FollowupWorker
from app.workers.gmail_poller import GmailPollerWorker
from app.workers.lead_worker import LeadWorker
from app.workers.manager import WorkerManager

AUTH_PASSWORD_HASH_SETTING = "dashboard_password_hash"
AUTH_TOKEN_VERSION_SETTING = "auth_token_version"
DEFAULT_ADMIN_ID = "default-admin"


async def get_auth_token_version(repos: RepositorySet) -> int:
    raw = await repos.settings.get(AUTH_TOKEN_VERSION_SETTING, 0)
    try:
        return int(raw or 0)
    except (TypeError, ValueError):
        return 0


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> DatabaseManager:
    return request.app.state.db


def get_repos(request: Request) -> RepositorySet:
    return request.app.state.repos


def get_vault(request: Request) -> SecretVault:
    return request.app.state.vault


def get_signing_key(request: Request) -> bytes:
    vault: SecretVault = request.app.state.vault
    return derive_signing_key(vault.raw_key_bytes)


def get_rate_limiter(request: Request) -> LoginRateLimiter:
    return request.app.state.login_rate_limiter


def get_event_bus(request: Request) -> EventBus:
    return request.app.state.event_bus


def get_alert_service(request: Request) -> AlertService:
    return request.app.state.alert_service


def get_ai_hub(request: Request) -> AIHub:
    return request.app.state.ai_hub


def get_openai_oauth_service(request: Request):
    return request.app.state.openai_oauth_service


def get_chat_service(request: Request):
    return request.app.state.chat_service


def get_sales_brain(request: Request) -> SalesBrain:
    return request.app.state.sales_brain


def get_lead_worker(request: Request) -> LeadWorker:
    return request.app.state.lead_worker


def get_autonomy_engine(request: Request) -> AutonomyEngine:
    return request.app.state.autonomy_engine


def get_analytics_service(request: Request) -> AnalyticsService:
    return request.app.state.analytics_service


def get_gmail_poller(request: Request) -> GmailPollerWorker:
    return request.app.state.gmail_poller


def get_followup_worker(request: Request) -> FollowupWorker:
    return request.app.state.followup_worker


def get_worker_manager(request: Request) -> WorkerManager:
    return request.app.state.worker_manager


async def is_auth_enabled(repos: RepositorySet = Depends(get_repos)) -> bool:
    stored_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
    return bool(stored_hash and isinstance(stored_hash, str))


async def _resolve_user_from_token(
    token: str,
    repos: RepositorySet,
    signing_key: bytes,
) -> dict | None:
    """Validate HMAC token signature, expiry, and per-user token_version."""
    payload = verify_session_token(token, signing_key)
    if payload is None:
        return None

    user_id = str(payload.get("uid") or DEFAULT_ADMIN_ID)
    token_ver = int(payload.get("ver", 0))

    if user_id == DEFAULT_ADMIN_ID:
        expected_ver = await get_auth_token_version(repos)
        user = await repos.users.get(DEFAULT_ADMIN_ID)
        user_ver = int(user["token_version"]) if user else 0
        if token_ver != expected_ver or (user and user_ver != token_ver and user_ver > expected_ver):
            return None
        if user is not None:
            if not user["is_active"]:
                return None
            return user
        return {
            "id": DEFAULT_ADMIN_ID,
            "username": "admin",
            "email": "admin@localhost",
            "role": "admin",
            "is_active": True,
            "token_version": expected_ver,
            "preferred_ai_provider": None,
        }

    user = await repos.users.get(user_id)
    if user is None or not user["is_active"]:
        return None
    if int(user["token_version"]) != token_ver:
        return None
    return user


async def get_current_user(
    request: Request,
    repos: RepositorySet = Depends(get_repos),
    signing_key: bytes = Depends(get_signing_key),
) -> dict:
    """Resolve the active authenticated user for this request.

    - If a valid session token (Bearer or cookie) is provided, returns that user.
    - If no token is provided and global dashboard password auth is disabled,
      returns the default local owner account ('default-admin').
    - Otherwise raises HTTP 401.
    """
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    auth_header = request.headers.get("authorization")
    token = extract_token_from_request(cookie_token, auth_header)

    if token:
        user = await _resolve_user_from_token(token, repos, signing_key)
        if user is not None:
            return user
        # When dashboard auth is enabled OR an invalid Bearer token was explicitly sent, reject.
        stored_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
        if stored_hash or auth_header:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    stored_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
    if not stored_hash:
        admin_user = await repos.users.get(DEFAULT_ADMIN_ID)
        if admin_user is not None:
            return admin_user
        return {
            "id": DEFAULT_ADMIN_ID,
            "username": "admin",
            "email": "admin@localhost",
            "role": "admin",
            "is_active": True,
            "token_version": 0,
            "preferred_ai_provider": None,
        }

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def require_auth(
    request: Request,
    repos: RepositorySet = Depends(get_repos),
    signing_key: bytes = Depends(get_signing_key),
) -> None:
    """Enforce session auth when a dashboard password is configured.

    Passes through transparently in local passwordless mode.
    """
    stored_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
    if not stored_hash:
        return

    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    auth_header = request.headers.get("authorization")
    token = extract_token_from_request(cookie_token, auth_header)
    if not token or await _resolve_user_from_token(token, repos, signing_key) is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def require_admin(
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Enforce administrator role for global configuration and secrets mutations."""
    if str(current_user.get("role") or "").lower() != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return current_user

