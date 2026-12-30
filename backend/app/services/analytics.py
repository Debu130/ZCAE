"""Conversion analytics service backed by SQLite repositories."""

from __future__ import annotations

from datetime import UTC, datetime

from app.repositories.base import RepositorySet
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    ServiceConversionRow,
    StrategyConversionRow,
)
from app.schemas.settings import DEFAULT_SETTINGS
from app.services.autonomy import evaluate_rate_warning


def _pct(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100.0, 2)


def _today_start_iso() -> str:
    return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


class AnalyticsService:
    """Computes real overview KPIs and reply/meeting/close conversion rates."""

    def __init__(self, repos: RepositorySet) -> None:
        self.repos = repos

    async def get_overview(self) -> AnalyticsOverviewResponse:
        counts = await self.repos.analytics.get_overview_counts(_today_start_iso())
        gmail_warn = int(
            await self.repos.settings.get(
                "gmail_daily_warn_threshold",
                DEFAULT_SETTINGS["gmail_daily_warn_threshold"],
            )
        )
        daily_limit = int(
            await self.repos.settings.get(
                "daily_send_limit",
                DEFAULT_SETTINGS["daily_send_limit"],
            )
        )
        sent = int(counts["sent_count"])
        gmail_today = int(counts["gmail_sends_today"])

        warning = evaluate_rate_warning(
            channel="gmail",
            sent_today=gmail_today,
            safe_threshold=gmail_warn,
            daily_cap=daily_limit,
        )

        return AnalyticsOverviewResponse(
            total_leads=int(counts["total_leads"]),
            opted_out_leads=int(counts["opted_out_leads"]),
            total_deals=int(counts["total_deals"]),
            pending_approvals=int(counts["pending_approvals"]),
            sent_count=sent,
            reply_count=int(counts["reply_count"]),
            meeting_count=int(counts["meeting_count"]),
            close_won_count=int(counts["close_won_count"]),
            close_lost_count=int(counts["close_lost_count"]),
            reply_rate_pct=_pct(int(counts["reply_count"]), sent),
            meeting_rate_pct=_pct(int(counts["meeting_count"]), sent),
            close_rate_pct=_pct(int(counts["close_won_count"]), sent),
            sends_today=int(counts["sends_today"]),
            gmail_sends_today=gmail_today,
            gmail_daily_warn_threshold=gmail_warn,
            daily_send_limit=daily_limit,
            rate_warning=warning.message or None,
        )

    async def get_by_service(self) -> list[ServiceConversionRow]:
        rows = await self.repos.analytics.get_breakdown_by_service()
        result: list[ServiceConversionRow] = []
        for row in rows:
            sent = int(row["sent_count"])
            replies = int(row["reply_count"])
            meetings = int(row["meeting_count"])
            won = int(row["close_won_count"])
            result.append(
                ServiceConversionRow(
                    service_id=row["service_id"],
                    service_name=row["service_name"],
                    service_slug=row["service_slug"],
                    sent_count=sent,
                    reply_count=replies,
                    meeting_count=meetings,
                    close_won_count=won,
                    reply_rate_pct=_pct(replies, sent),
                    meeting_rate_pct=_pct(meetings, sent),
                    close_rate_pct=_pct(won, sent),
                    revenue=float(row["revenue"]),
                )
            )
        return result

    async def get_by_strategy(self) -> list[StrategyConversionRow]:
        rows = await self.repos.analytics.get_breakdown_by_strategy()
        result: list[StrategyConversionRow] = []
        for row in rows:
            sent = int(row["sent_count"])
            replies = int(row["reply_count"])
            meetings = int(row["meeting_count"])
            won = int(row["close_won_count"])
            result.append(
                StrategyConversionRow(
                    strategy_tag=row["strategy_tag"],
                    channel=row["channel"],
                    sent_count=sent,
                    reply_count=replies,
                    meeting_count=meetings,
                    close_won_count=won,
                    reply_rate_pct=_pct(replies, sent),
                    meeting_rate_pct=_pct(meetings, sent),
                    close_rate_pct=_pct(won, sent),
                    revenue=float(row["revenue"]),
                )
            )
        return result
