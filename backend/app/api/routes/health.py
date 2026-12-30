"""Health check endpoint."""

from __future__ import annotations

import shutil
import time

from fastapi import APIRouter, Depends, Request

from app import __version__
from app.db.connection import DatabaseManager
from app.dependencies import get_db, get_repos
from app.repositories.base import RepositorySet

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(
    request: Request,
    db: DatabaseManager = Depends(get_db),
    repos: RepositorySet = Depends(get_repos),
) -> dict:
    """Return service liveness, DB status, seeded services count, Tesseract status, and pause state."""
    db_ok = await db.ping()
    journal_mode = await db.get_journal_mode() if db_ok else "unavailable"
    services_count = await repos.services.count() if db_ok else 0
    paused = bool(await repos.settings.get("outreach_paused", False)) if db_ok else False
    started_at = getattr(request.app.state, "started_at", time.monotonic())
    uptime_seconds = round(max(0.0, time.monotonic() - started_at), 2)
    tesseract_path = shutil.which("tesseract")

    return {
        "status": "ok" if db_ok else "degraded",
        "version": __version__,
        "db_status": "ok" if db_ok else "error",
        "db_backend": "sqlite",
        "db_journal_mode": journal_mode,
        "seeded_services_count": services_count,
        "tesseract_available": bool(tesseract_path),
        "tesseract_path": tesseract_path,
        "outreach_paused": paused,
        "uptime_seconds": uptime_seconds,
    }
