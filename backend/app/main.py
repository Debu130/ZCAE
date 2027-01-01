"""FastAPI application factory with CORS, lifespan DB init, and API routing."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.router import api_router
from app.api.routes.oauth_chatgpt import process_oauth_callback
from app.config import Settings, get_settings
from app.db.connection import DatabaseManager
from app.db.migrations import run_migrations
from app.dependencies import AUTH_PASSWORD_HASH_SETTING
from app.repositories.factory import get_repositories
from app.security.auth import LoginRateLimiter, hash_password
from app.security.crypto import SecretVault
from app.services.ai_hub.hub import AIHub
from app.services.alerts import AlertService, EventBus
from app.services.analytics import AnalyticsService
from app.services.autonomy import AutonomyEngine
from app.services.chat_service import ChatService
from app.services.openai_oauth import OpenAIOAuthService
from app.services.sales_brain import SalesBrain
from app.workers.followup_worker import FollowupWorker
from app.workers.gmail_poller import GmailPollerWorker
from app.workers.lead_worker import LeadWorker
from app.workers.manager import WorkerManager


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = settings_override or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings.ensure_dirs()
        app.state.started_at = time.monotonic()
        app.state.settings = settings

        vault = SecretVault.from_config(settings.master_key_path, settings.app_secret_key)
        db = DatabaseManager(settings.db_path)
        await db.connect()
        await run_migrations(db)

        repos = get_repositories(db, backend=settings.db_backend)

        # Seed initial dashboard password from env if configured and not already stored.
        if settings.dashboard_password:
            existing_hash = await repos.settings.get(AUTH_PASSWORD_HASH_SETTING)
            if not existing_hash:
                await repos.settings.set(
                    AUTH_PASSWORD_HASH_SETTING,
                    hash_password(settings.dashboard_password),
                )

        event_bus = EventBus()
        alert_service = AlertService(event_bus, repos=repos, vault=vault)
        openai_oauth_service = OpenAIOAuthService(repos=repos, vault=vault, settings=settings)
        ai_hub = AIHub(
            repos=repos,
            vault=vault,
            settings=settings,
            oauth_service=openai_oauth_service,
        )
        chat_service = ChatService(repos=repos, ai_hub=ai_hub)
        sales_brain = SalesBrain(repos=repos, ai_hub=ai_hub)
        autonomy_engine = AutonomyEngine(
            repos=repos,
            sales_brain=sales_brain,
            alerts=alert_service,
        )
        analytics_service = AnalyticsService(repos=repos)
        lead_worker = LeadWorker(
            repos=repos,
            settings=settings,
            event_bus=event_bus,
            sales_brain=sales_brain,
        )
        gmail_poller = GmailPollerWorker(
            repos=repos,
            vault=vault,
            settings=settings,
            autonomy=autonomy_engine,
        )
        followup_worker = FollowupWorker(
            repos=repos,
            vault=vault,
            settings=settings,
            alerts=alert_service,
        )
        worker_manager = WorkerManager(
            lead_worker=lead_worker,
            gmail_poller=gmail_poller,
            followup_worker=followup_worker,
        )

        app.state.vault = vault
        app.state.db = db
        app.state.repos = repos
        app.state.login_rate_limiter = LoginRateLimiter(max_attempts=5, window_seconds=60)
        app.state.event_bus = event_bus
        app.state.alert_service = alert_service
        app.state.openai_oauth_service = openai_oauth_service
        app.state.ai_hub = ai_hub
        app.state.chat_service = chat_service
        app.state.sales_brain = sales_brain
        app.state.autonomy_engine = autonomy_engine
        app.state.analytics_service = analytics_service
        app.state.lead_worker = lead_worker
        app.state.gmail_poller = gmail_poller
        app.state.followup_worker = followup_worker
        app.state.worker_manager = worker_manager

        await worker_manager.start_all()
        try:
            yield
        finally:
            await worker_manager.stop_all()
            await db.close()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description="Local-first, zero-cost autonomous AI Sales & Deal Closing Executive API.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    @app.get("/auth/callback", include_in_schema=False)
    async def loopback_oauth_callback(
        request: Request,
        code: str | None = Query(default=None),
        state: str | None = Query(default=None),
        client_id: str | None = Query(default=None),
        error: str | None = Query(default=None),
        error_description: str | None = Query(default=None),
        format: str | None = Query(default=None),
    ) -> Any:
        """Loopback OAuth callback endpoint matching `http://127.0.0.1:<port>/auth/callback`."""
        return await process_oauth_callback(
            request=request,
            oauth_service=request.app.state.openai_oauth_service,
            code=code,
            state=state,
            client_id=client_id,
            error=error,
            error_description=error_description,
            response_format=format,
        )

    return app


app = create_app()
