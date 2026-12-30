"""Due follow-up scheduler worker respecting pause, DNC, max_followups, and daily caps."""

from __future__ import annotations

import asyncio
import contextlib
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import Settings
from app.repositories.base import RepositorySet
from app.repositories.sqlite._utils import utc_now_iso
from app.security.crypto import SecretVault
from app.services.alerts import AlertService
from app.services.channels.dispatcher import dispatch_outbound_message
from app.services.language import resolve_lead_language


def _build_followup_text(lead: dict[str, Any], step: int) -> tuple[str, str]:
    name = (lead.get("contact_name") or lead.get("business_name") or "there").strip()
    business = (lead.get("business_name") or "your business").strip()
    lang = resolve_lead_language(lead)
    if lang == "hi":
        return (
            f"{business} ke liye quick follow-up (#{step})",
            f"Namaste {name}, maine pehle {business} ke growth aur automation options ke baare mein likha tha. "
            "Kya aap is hafte 10-minute call ke liye available hain?",
        )
    if lang == "hinglish":
        return (
            f"Quick follow-up for {business} (#{step})",
            f"Hi {name}, bas ek quick follow-up {business} ke baare mein. "
            "Agar convenient ho to kya hum is week ek short 10-min call schedule kar sakte hain?",
        )
    return (
        f"Quick follow-up for {business}",
        f"Hi {name}, just following up on my previous note regarding {business}. "
        "Would you be open to a quick 10-minute chat this week to explore how we can help?",
    )


class FollowupWorker:
    """Schedules and executes routine follow-ups within safety caps."""

    def __init__(
        self,
        *,
        repos: RepositorySet,
        vault: SecretVault,
        settings: Settings,
        alerts: AlertService,
        poll_interval: float = 60.0,
    ) -> None:
        self.repos = repos
        self.vault = vault
        self.settings = settings
        self.alerts = alerts
        self.poll_interval = poll_interval
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop(), name="followup-worker")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait_for(self._task, timeout=5.0)
            self._task = None

    async def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            with contextlib.suppress(Exception):
                await self.process_due_followups()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.poll_interval)

    async def process_due_followups(self, *, dry_run: bool = False) -> dict[str, Any]:
        """Process all currently due follow-up deals respecting pause, DNC, and caps."""
        async with self._lock:
            if await self.repos.settings.get("outreach_paused", False):
                return {"ok": True, "skipped": True, "reason": "outreach_paused", "processed": 0}
            if not await self.repos.settings.get("auto_followup_enabled", True):
                return {"ok": True, "skipped": True, "reason": "auto_followup_disabled", "processed": 0}

            daily_limit = int(await self.repos.settings.get("daily_send_limit", 100))
            today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
            sends_today = await self.repos.analytics.count_events_since(
                event_type="send",
                since_iso=today_start,
            )
            if sends_today >= daily_limit:
                return {"ok": True, "skipped": True, "reason": "daily_limit_reached", "processed": 0}

            due_deals = await self.repos.deals.list_due_followups(utc_now_iso(), limit=25)
            processed = 0
            drafted = 0
            sent = 0
            skipped_dnc = 0
            skipped_max = 0

            for deal in due_deals:
                if sends_today >= daily_limit:
                    break
                lead = await self.repos.leads.get(deal["lead_id"])
                if not lead or lead.get("do_not_contact"):
                    await self.repos.deals.update(deal["id"], {"next_followup_at": None})
                    skipped_dnc += 1
                    continue

                count = int(deal.get("followup_count") or 0)
                max_f = int(deal.get("max_followups") or 3)
                if count >= max_f:
                    await self.repos.deals.update(deal["id"], {"next_followup_at": None})
                    skipped_max += 1
                    continue

                next_step = count + 1
                subject, body = _build_followup_text(lead, next_step)
                channel = str(deal.get("channel") or "gmail")
                if channel == "gmail" and not lead.get("email"):
                    channel = "whatsapp_click"

                result = await dispatch_outbound_message(
                    repos=self.repos,
                    vault=self.vault,
                    settings=self.settings,
                    channel=channel,
                    lead=lead,
                    subject=subject,
                    body=body,
                    dry_run=dry_run,
                )

                msg_status = result.status if result.ok else "failed"
                await self.repos.messages.create(
                    {
                        "lead_id": lead["id"],
                        "deal_id": deal["id"],
                        "channel": channel,
                        "direction": "outbound",
                        "status": msg_status,
                        "subject": subject,
                        "body": body,
                        "language": resolve_lead_language(lead),
                        "external_message_id": result.external_message_id,
                        "thread_id": result.thread_id,
                        "intent": "followup",
                        "is_autonomous": True,
                        "error_message": result.error,
                        "sent_at": utc_now_iso() if msg_status == "sent" else None,
                        "metadata": {"followup_step": next_step, **result.metadata},
                    }
                )

                next_at = (
                    (datetime.now(UTC) + timedelta(days=3)).isoformat()
                    if next_step < max_f
                    else None
                )
                await self.repos.deals.update(
                    deal["id"],
                    {"followup_count": next_step, "next_followup_at": next_at},
                )

                if msg_status == "sent":
                    sent += 1
                    sends_today += 1
                    await self.repos.analytics.record_event(
                        {
                            "event_type": "send",
                            "channel": channel,
                            "service_id": deal.get("service_id"),
                            "strategy_tag": deal.get("strategy_tag"),
                            "lead_id": lead["id"],
                            "deal_id": deal["id"],
                        }
                    )
                else:
                    drafted += 1
                processed += 1

            return {
                "ok": True,
                "skipped": False,
                "processed": processed,
                "sent": sent,
                "drafted": drafted,
                "skipped_dnc": skipped_dnc,
                "skipped_max": skipped_max,
            }
