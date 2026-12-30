"""Periodic Gmail IMAP / OAuth reply poller respecting pause state."""

from __future__ import annotations

import asyncio
import contextlib
from typing import Any

from app.config import Settings
from app.repositories.base import RepositorySet
from app.security.crypto import SecretVault
from app.services.autonomy import AutonomyEngine
from app.services.channels.dispatcher import build_gmail_oauth_client, build_gmail_smtp_adapter


class GmailPollerWorker:
    """Polls Gmail (OAuth or IMAP) periodically and routes replies through AutonomyEngine."""

    def __init__(
        self,
        *,
        repos: RepositorySet,
        vault: SecretVault,
        settings: Settings,
        autonomy: AutonomyEngine,
        poll_interval: float = 60.0,
    ) -> None:
        self.repos = repos
        self.vault = vault
        self.settings = settings
        self.autonomy = autonomy
        self.poll_interval = poll_interval
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop(), name="gmail-poller")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait_for(self._task, timeout=5.0)
            self._task = None

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            with contextlib.suppress(Exception):
                await self.poll_once()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.poll_interval)

    async def poll_once(self, *, force: bool = False) -> dict[str, Any]:
        """Execute a single Gmail reply poll cycle."""
        async with self._lock:
            if not force and await self.repos.settings.get("outreach_paused", False):
                return {"ok": True, "skipped": True, "reason": "outreach_paused", "processed": 0}

            oauth_client = await build_gmail_oauth_client(self.repos, self.vault, self.settings)
            inbound_messages = []
            source = "none"

            if oauth_client.is_configured:
                source = "gmail_oauth"
                inbound_messages = await oauth_client.poll_replies(max_results=20)
            else:
                imap_adapter = await build_gmail_smtp_adapter(self.repos, self.vault)
                if not imap_adapter.is_configured:
                    return {
                        "ok": True,
                        "skipped": True,
                        "reason": "gmail_not_configured",
                        "source": source,
                        "processed": 0,
                    }
                source = "imap"
                inbound_messages = await imap_adapter.poll_replies(limit=25, unseen_only=True)

            processed = 0
            deduplicated = 0
            opted_out = 0
            unmatched = 0

            for msg in inbound_messages:
                existing = await self.repos.messages.get_by_external_id(msg.external_message_id)
                if existing:
                    deduplicated += 1
                    continue

                lead = await self._match_lead(msg.in_reply_to, msg.references, msg.sender)
                if not lead:
                    unmatched += 1
                    continue

                deals, _ = await self.repos.deals.list(lead_id=lead["id"], limit=1)
                deal_id = deals[0]["id"] if deals else None

                result = await self.autonomy.handle_inbound_message(
                    lead=lead,
                    channel="gmail",
                    body=msg.body,
                    subject=msg.subject,
                    deal_id=deal_id,
                    external_message_id=msg.external_message_id,
                    thread_id=msg.thread_id,
                    in_reply_to=msg.in_reply_to,
                    metadata=msg.metadata,
                )
                if result.get("deduplicated"):
                    deduplicated += 1
                else:
                    processed += 1
                    if result.get("opted_out"):
                        opted_out += 1

            return {
                "ok": True,
                "skipped": False,
                "source": source,
                "fetched": len(inbound_messages),
                "processed": processed,
                "deduplicated": deduplicated,
                "opted_out": opted_out,
                "unmatched": unmatched,
            }

    async def _match_lead(
        self,
        in_reply_to: str | None,
        references: list[str],
        sender_email: str,
    ) -> dict[str, Any] | None:
        for ref_id in [in_reply_to, *references]:
            if not ref_id:
                continue
            ref_msg = await self.repos.messages.get_by_external_id(ref_id)
            if ref_msg:
                lead = await self.repos.leads.get(ref_msg["lead_id"])
                if lead:
                    return lead
        if sender_email:
            return await self.repos.leads.find_by_email(sender_email.strip().lower())
        return None
