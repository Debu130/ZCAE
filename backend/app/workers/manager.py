"""Unified WorkerManager orchestrating all background workers cleanly."""

from __future__ import annotations

from app.workers.followup_worker import FollowupWorker
from app.workers.gmail_poller import GmailPollerWorker
from app.workers.lead_worker import LeadWorker


class WorkerManager:
    """Starts and stops lead, Gmail polling, and follow-up workers together."""

    def __init__(
        self,
        *,
        lead_worker: LeadWorker,
        gmail_poller: GmailPollerWorker,
        followup_worker: FollowupWorker,
    ) -> None:
        self.lead_worker = lead_worker
        self.gmail_poller = gmail_poller
        self.followup_worker = followup_worker

    async def start_all(self) -> None:
        await self.lead_worker.start()
        await self.gmail_poller.start()
        await self.followup_worker.start()

    async def stop_all(self) -> None:
        await self.followup_worker.stop()
        await self.gmail_poller.stop()
        await self.lead_worker.stop()
