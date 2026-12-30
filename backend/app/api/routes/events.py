"""Server-Sent Events (SSE) stream endpoint for real-time dashboard updates."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.dependencies import get_event_bus, require_auth
from app.services.alerts import EventBus

router = APIRouter(tags=["events"], dependencies=[Depends(require_auth)])


@router.get("/events")
async def stream_events(event_bus: EventBus = Depends(get_event_bus)) -> StreamingResponse:
    """Open an SSE stream receiving live alerts, job progress, and state updates."""
    return StreamingResponse(
        event_bus.stream(heartbeat_seconds=15.0),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
