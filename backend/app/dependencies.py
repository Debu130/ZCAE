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
    if not token or verify_session_token(token, signing_key) is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
