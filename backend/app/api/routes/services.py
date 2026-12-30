"""Service Catalog & Negotiation Playbook CRUD endpoints."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_repos, require_auth
from app.repositories.base import RepositorySet
from app.schemas.services import (
    ServiceCreateRequest,
    ServiceDeleteResponse,
    ServiceResponse,
    ServiceUpdateRequest,
)

router = APIRouter(prefix="/services", tags=["services"], dependencies=[Depends(require_auth)])


@router.get("", response_model=list[ServiceResponse])
async def list_services(
    active_only: bool = Query(default=False),
    repos: RepositorySet = Depends(get_repos),
) -> list[ServiceResponse]:
    """List all default and custom services with pricing and playbook scripts."""
    rows = await repos.services.list(active_only=active_only)
    return [ServiceResponse(**row) for row in rows]


@router.get("/{service_id}", response_model=ServiceResponse)
async def get_service(
    service_id: str,
    repos: RepositorySet = Depends(get_repos),
) -> ServiceResponse:
    row = await repos.services.get(service_id)
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found.")
    return ServiceResponse(**row)


@router.post("", response_model=ServiceResponse, status_code=status.HTTP_201_CREATED)
async def create_service(
    payload: ServiceCreateRequest,
    repos: RepositorySet = Depends(get_repos),
) -> ServiceResponse:
    """Create a custom service entry in the catalog."""
    if payload.floor_price > payload.target_price:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="floor_price cannot exceed target_price.",
        )

    data = payload.model_dump()
    data["is_custom"] = True
    try:
        created = await repos.services.create(data)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A service with that slug already exists.",
        ) from exc

    await repos.audit.log(
        actor="user",
        action="service_created",
        entity_type="service",
        entity_id=created["id"],
        details={"slug": created["slug"], "name": created["name"]},
    )
    return ServiceResponse(**created)


@router.put("/{service_id}", response_model=ServiceResponse)
async def update_service(
    service_id: str,
    payload: ServiceUpdateRequest,
    repos: RepositorySet = Depends(get_repos),
) -> ServiceResponse:
    """Update pricing, currency, delivery time, FAQs, or objection scripts."""
    existing = await repos.services.get(service_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found.")

    patch = payload.model_dump(exclude_unset=True)
    effective_target = patch.get("target_price", existing["target_price"])
    effective_floor = patch.get("floor_price", existing["floor_price"])
    if effective_floor > effective_target:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="floor_price cannot exceed target_price.",
        )

    try:
        updated = await repos.services.update(service_id, patch)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A service with that slug already exists.",
        ) from exc

    await repos.audit.log(
        actor="user",
        action="service_updated",
        entity_type="service",
        entity_id=service_id,
        details={"fields": sorted(patch.keys())},
    )
    return ServiceResponse(**updated)


@router.delete("/{service_id}", response_model=ServiceDeleteResponse)
async def delete_service(
    service_id: str,
    repos: RepositorySet = Depends(get_repos),
) -> ServiceDeleteResponse:
    """Hard-delete custom services; soft-deactivate seeded default services."""
    ok, action = await repos.services.delete(service_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found.")
    await repos.audit.log(
        actor="user",
        action=f"service_{action}",
        entity_type="service",
        entity_id=service_id,
    )
    return ServiceDeleteResponse(id=service_id, action=action)  # type: ignore[arg-type]
