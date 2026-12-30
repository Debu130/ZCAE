"""Deals pipeline endpoints (list, get, patch)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_repos, require_auth
from app.repositories.base import RepositorySet
from app.schemas.deals import (
    DealDetailResponse,
    DealListResponse,
    DealResponse,
    DealUpdateRequest,
)

router = APIRouter(prefix="/deals", tags=["deals"], dependencies=[Depends(require_auth)])


@router.get("", response_model=DealListResponse)
async def list_deals(
    lead_id: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    service_id: str | None = Query(default=None),
    strategy_tag: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    repos: RepositorySet = Depends(get_repos),
) -> DealListResponse:
    items, total = await repos.deals.list(
        lead_id=lead_id,
        stage=stage,
        service_id=service_id,
        strategy_tag=strategy_tag,
        limit=limit,
        offset=offset,
    )
    return DealListResponse(
        items=[DealResponse(**item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{deal_id}", response_model=DealDetailResponse)
async def get_deal(
    deal_id: str,
    repos: RepositorySet = Depends(get_repos),
) -> DealDetailResponse:
    deal = await repos.deals.get(deal_id)
    if not deal:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deal not found.")
    lead = await repos.leads.get(deal["lead_id"])
    messages, _ = await repos.messages.list(deal_id=deal_id, limit=100)
    return DealDetailResponse(**deal, lead=lead, messages=messages)


@router.patch("/{deal_id}", response_model=DealResponse)
async def update_deal(
    deal_id: str,
    payload: DealUpdateRequest,
    repos: RepositorySet = Depends(get_repos),
) -> DealResponse:
    existing = await repos.deals.get(deal_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deal not found.")

    patch = payload.model_dump(exclude_unset=True)
    updated = await repos.deals.update(deal_id, patch)

    new_stage = patch.get("stage")
    if new_stage and new_stage != existing["stage"]:
        if new_stage == "meeting_booked":
            await repos.analytics.record_event(
                {
                    "event_type": "meeting",
                    "service_id": updated["service_id"],
                    "strategy_tag": updated["strategy_tag"],
                    "lead_id": updated["lead_id"],
                    "deal_id": deal_id,
                }
            )
        elif new_stage == "closed_won":
            await repos.analytics.record_event(
                {
                    "event_type": "close_won",
                    "service_id": updated["service_id"],
                    "strategy_tag": updated["strategy_tag"],
                    "lead_id": updated["lead_id"],
                    "deal_id": deal_id,
                    "value": updated["deal_value"] or updated["quoted_price"] or 0.0,
                }
            )
        elif new_stage == "closed_lost":
            await repos.analytics.record_event(
                {
                    "event_type": "close_lost",
                    "service_id": updated["service_id"],
                    "strategy_tag": updated["strategy_tag"],
                    "lead_id": updated["lead_id"],
                    "deal_id": deal_id,
                }
            )

    await repos.audit.log(
        actor="user",
        action="deal_updated",
        entity_type="deal",
        entity_id=deal_id,
        details={"fields": sorted(patch.keys())},
    )
    return DealResponse(**updated)
