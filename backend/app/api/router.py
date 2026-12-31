"""Top-level /api router aggregating all v1 MVP routes."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.routes import (
    ai,
    analytics,
    approvals,
    auth,
    channels,
    chat,
    deals,
    events,
    health,
    jobs,
    leads,
    messages,
    oauth_chatgpt,
    services,
    settings,
)

api_router = APIRouter(prefix="/api")

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(settings.router)
api_router.include_router(services.router)
api_router.include_router(leads.router)
api_router.include_router(jobs.router)
api_router.include_router(deals.router)
api_router.include_router(ai.router)
api_router.include_router(chat.router)
api_router.include_router(oauth_chatgpt.router)
api_router.include_router(messages.router)
api_router.include_router(approvals.router)
api_router.include_router(channels.router)
api_router.include_router(analytics.router)
api_router.include_router(events.router)
