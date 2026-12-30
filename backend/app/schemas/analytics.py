"""Analytics & conversion tracking DTO schemas."""

from __future__ import annotations

from pydantic import BaseModel


class AnalyticsOverviewResponse(BaseModel):
    total_leads: int
    opted_out_leads: int
    total_deals: int
    pending_approvals: int
    sent_count: int
    reply_count: int
    meeting_count: int
    close_won_count: int
    close_lost_count: int
    reply_rate_pct: float
    meeting_rate_pct: float
    close_rate_pct: float
    sends_today: int
    gmail_sends_today: int
    gmail_daily_warn_threshold: int
    daily_send_limit: int
    rate_warning: str | None = None


class ServiceConversionRow(BaseModel):
    service_id: str
    service_name: str
    service_slug: str
    sent_count: int
    reply_count: int
    meeting_count: int
    close_won_count: int
    reply_rate_pct: float
    meeting_rate_pct: float
    close_rate_pct: float
    revenue: float


class StrategyConversionRow(BaseModel):
    strategy_tag: str
    channel: str
    sent_count: int
    reply_count: int
    meeting_count: int
    close_won_count: int
    reply_rate_pct: float
    meeting_rate_pct: float
    close_rate_pct: float
    revenue: float
