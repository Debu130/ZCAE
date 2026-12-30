"""Conversion analytics endpoints (overview, by-service, by-strategy)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.dependencies import get_analytics_service, require_auth
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    ServiceConversionRow,
    StrategyConversionRow,
)
from app.services.analytics import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"], dependencies=[Depends(require_auth)])


@router.get("/overview", response_model=AnalyticsOverviewResponse)
async def analytics_overview(
    analytics: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsOverviewResponse:
    return await analytics.get_overview()


@router.get("/by-service", response_model=list[ServiceConversionRow])
async def analytics_by_service(
    analytics: AnalyticsService = Depends(get_analytics_service),
) -> list[ServiceConversionRow]:
    return await analytics.get_by_service()


@router.get("/by-strategy", response_model=list[StrategyConversionRow])
async def analytics_by_strategy(
    analytics: AnalyticsService = Depends(get_analytics_service),
) -> list[StrategyConversionRow]:
    return await analytics.get_by_strategy()
