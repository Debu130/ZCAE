"""AI Hub provider management, health tests, manual handoff, and run telemetry endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import (
    get_ai_hub,
    get_alert_service,
    get_current_user,
    get_repos,
    get_vault,
    require_auth,
)
from app.repositories.base import RepositorySet
from app.schemas.ai import (
    AIProvidersResponse,
    AIProviderStatus,
    AIProvidersUpdateRequest,
    AIProviderTestResponse,
    AIRunListResponse,
    AIRunResponse,
    ManualHandoffBuildRequest,
    ManualHandoffBuildResponse,
    ManualHandoffImportRequest,
)
from app.security.crypto import SecretVault
from app.security.ssrf import SSRFError, validate_ai_base_url
from app.services.ai_hub.hub import (
    ALL_PROVIDER_NAMES,
    DEFAULT_FALLBACK_ORDER,
    PROVIDER_SECRET_KEYS,
    AIHub,
)
from app.services.ai_hub.manual_handoff import (
    build_manual_handoff_prompt,
    parse_manual_handoff_response,
)
from app.services.alerts import AlertService
from app.services.sales_brain import select_best_service, validate_pricing_guardrails

router = APIRouter(prefix="/ai", tags=["ai"], dependencies=[Depends(require_auth)])


@router.get("/providers", response_model=AIProvidersResponse)
async def get_providers(
    ai_hub: AIHub = Depends(get_ai_hub),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> AIProvidersResponse:
    """Return configured AI provider statuses (never returning plaintext API keys or tokens)."""
    status_data = await ai_hub.get_providers_status(user_id=current_user["id"])
    return AIProvidersResponse(
        fallback_order=status_data["fallback_order"],
        preferred_provider=status_data.get("preferred_provider"),
        providers=[AIProviderStatus(**item) for item in status_data["providers"]],
    )


@router.put("/providers", response_model=AIProvidersResponse)
async def update_providers(
    payload: AIProvidersUpdateRequest,
    repos: RepositorySet = Depends(get_repos),
    vault: SecretVault = Depends(get_vault),
    ai_hub: AIHub = Depends(get_ai_hub),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> AIProvidersResponse:
    """Update AI provider fallback order, preferred active brain, model settings, and API keys."""
    settings_patch: dict[str, Any] = {}

    has_global_mutation = any(
        val is not None
        for val in (
            payload.fallback_order,
            payload.ollama_base_url,
            payload.ollama_model,
            payload.gemini_model,
            payload.groq_model,
            payload.openrouter_model,
            payload.custom_openai_base_url,
            payload.custom_openai_model,
        )
    ) or bool(payload.api_keys)
    if has_global_mutation and str(current_user.get("role") or "").lower() != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required to modify global AI provider settings or API keys.",
        )

    if payload.preferred_provider is not None:
        pref = payload.preferred_provider.strip().lower()
        if pref and pref not in ALL_PROVIDER_NAMES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown preferred provider '{payload.preferred_provider}'.",
            )
        await repos.users.update(current_user["id"], {"preferred_ai_provider": pref or None})

    if payload.fallback_order is not None:
        valid = [p.strip().lower() for p in payload.fallback_order if p.strip().lower() in DEFAULT_FALLBACK_ORDER]
        if not valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="fallback_order must contain at least one valid provider name.",
            )
        settings_patch["ai_fallback_order"] = valid

    if payload.ollama_base_url is not None:
        settings_patch["ollama_base_url"] = payload.ollama_base_url.strip().rstrip("/")
    if payload.ollama_model is not None:
        settings_patch["ollama_model"] = payload.ollama_model.strip()
    if payload.gemini_model is not None:
        settings_patch["gemini_model"] = payload.gemini_model.strip()
    if payload.groq_model is not None:
        settings_patch["groq_model"] = payload.groq_model.strip()
    if payload.openrouter_model is not None:
        settings_patch["openrouter_model"] = payload.openrouter_model.strip()
    if payload.custom_openai_base_url is not None:
        raw_custom_url = payload.custom_openai_base_url.strip().rstrip("/")
        if raw_custom_url:
            try:
                settings_patch["custom_openai_base_url"] = validate_ai_base_url(
                    raw_custom_url, allow_loopback=True, resolve_dns=False
                )
            except SSRFError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid custom OpenAI base URL: {exc}",
                ) from exc
        else:
            settings_patch["custom_openai_base_url"] = ""
    if payload.custom_openai_model is not None:
        settings_patch["custom_openai_model"] = payload.custom_openai_model.strip()

    if settings_patch:
        await repos.settings.set_many(settings_patch)

    updated_keys: list[str] = []
    for raw_name, raw_value in (payload.api_keys or {}).items():
        norm_name = raw_name.strip().lower()
        secret_key = PROVIDER_SECRET_KEYS.get(norm_name) or (
            norm_name if norm_name in PROVIDER_SECRET_KEYS.values() else None
        )
        if not secret_key:
            continue
        if raw_value is None or raw_value.strip() == "":
            await repos.settings.delete_secret(secret_key)
            updated_keys.append(secret_key)
        else:
            cleaned = raw_value.strip()
            await repos.settings.set_secret_ciphertext(
                secret_key,
                vault.encrypt(cleaned),
                vault.mask(cleaned),
            )
            updated_keys.append(secret_key)

    await repos.audit.log(
        actor=current_user["id"],
        action="ai_providers_updated",
        entity_type="ai_hub",
        details={"settings_keys": sorted(settings_patch.keys()), "secret_keys": sorted(updated_keys)},
    )

    status_data = await ai_hub.get_providers_status(user_id=current_user["id"])
    return AIProvidersResponse(
        fallback_order=status_data["fallback_order"],
        preferred_provider=status_data.get("preferred_provider"),
        providers=[AIProviderStatus(**item) for item in status_data["providers"]],
    )


@router.post("/providers/{name}/test", response_model=AIProviderTestResponse)
async def test_provider(
    name: str,
    ai_hub: AIHub = Depends(get_ai_hub),
    current_user: dict[str, Any] = Depends(get_current_user),
) -> AIProviderTestResponse:
    """Run a live healthcheck against a configured AI provider."""
    norm = name.strip().lower()
    if norm not in ALL_PROVIDER_NAMES:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown AI provider '{name}'.",
        )
    result = await ai_hub.test_provider(norm, user_id=current_user["id"])
    return AIProviderTestResponse(**result)


@router.post("/manual-handoff/build", response_model=ManualHandoffBuildResponse)
async def build_manual_handoff(
    payload: ManualHandoffBuildRequest,
    repos: RepositorySet = Depends(get_repos),
) -> ManualHandoffBuildResponse:
    """Build a 1-click copy-ready prompt + ChatGPT/Gemini URLs for a lead."""
    lead = await repos.leads.get(payload.lead_id)
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")

    services = await repos.services.list(active_only=True)
    service = select_best_service(lead, services, explicit_service_id=payload.service_id)

    built = build_manual_handoff_prompt(
        lead=lead,
        service=service,
        task_type=payload.task_type,
        channel=payload.channel,
        inbound_message=payload.inbound_message,
    )
    return ManualHandoffBuildResponse(**built)


@router.post("/manual-handoff/import", status_code=status.HTTP_201_CREATED)
async def import_manual_handoff(
    payload: ManualHandoffImportRequest,
    repos: RepositorySet = Depends(get_repos),
    alerts: AlertService = Depends(get_alert_service),
) -> dict[str, Any]:
    """Import a pasted ChatGPT/Gemini response, validate pricing guardrails, and save as draft."""
    lead = await repos.leads.get(payload.lead_id)
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")

    services = await repos.services.list(active_only=True)
    service = select_best_service(lead, services, explicit_service_id=payload.service_id)

    parsed = parse_manual_handoff_response(
        payload.raw_response,
        fallback_subject=payload.subject,
        explicit_price=payload.proposed_price,
    )

    guardrail_dict: dict[str, Any] = {}
    requires_approval = False
    if service is not None:
        gr = validate_pricing_guardrails(
            service=service,
            proposed_price=parsed.get("proposed_price"),
            currency=str(service.get("currency") or "INR"),
        )
        guardrail_dict = gr.to_dict()
        requires_approval = gr.requires_approval

    deal_id = payload.deal_id
    if not deal_id and service is not None:
        existing_deals, _ = await repos.deals.list(lead_id=lead["id"], limit=1)
        if existing_deals:
            deal_id = existing_deals[0]["id"]
        else:
            deal = await repos.deals.create(
                {
                    "lead_id": lead["id"],
                    "service_id": service["id"],
                    "strategy_tag": parsed.get("strategy_tag") or "manual_handoff",
                    "strategy_summary": parsed.get("strategy_summary") or "Imported via manual AI handoff.",
                    "pitch_angle": parsed.get("pitch_angle") or "",
                    "stage": "draft",
                    "currency": service.get("currency") or "INR",
                    "quoted_price": parsed.get("proposed_price"),
                }
            )
            deal_id = deal["id"]

    msg_status = "pending_approval" if requires_approval else "draft"
    message = await repos.messages.create(
        {
            "lead_id": lead["id"],
            "deal_id": deal_id,
            "channel": payload.channel,
            "direction": "outbound",
            "status": msg_status,
            "subject": parsed.get("subject"),
            "body": parsed["body"],
            "language": lead.get("language") or "en",
            "is_autonomous": False,
            "metadata": {
                "source": "manual_handoff",
                "guardrails": guardrail_dict,
                "parsed_json": parsed.get("parsed_json", False),
            },
        }
    )

    approval_item: dict[str, Any] | None = None
    if requires_approval:
        approval_item = await repos.approvals.create(
            {
                "lead_id": lead["id"],
                "deal_id": deal_id,
                "message_id": message["id"],
                "action_type": "guardrail_violation"
                if (guardrail_dict.get("below_floor") or guardrail_dict.get("exceeds_max_discount"))
                else "pricing",
                "reason": "Manual handoff draft includes pricing/discount requiring approval.",
                "risk_flags": guardrail_dict.get("risk_flags") or [],
                "proposed_payload": {
                    "subject": message.get("subject"),
                    "body": message.get("body"),
                    "proposed_price": parsed.get("proposed_price"),
                },
                "status": "pending",
            }
        )

    await repos.analytics.log_ai_run(
        {
            "provider": "manual_handoff",
            "model": "external-browser",
            "task_type": "manual_handoff",
            "lead_id": lead["id"],
            "status": "success",
            "latency_ms": 0,
            "prompt_tokens_est": 0,
            "completion_tokens_est": max(1, len(payload.raw_response) // 4),
        }
    )
    await repos.audit.log(
        actor="user",
        action="manual_handoff_imported",
        entity_type="message",
        entity_id=message["id"],
        details={"lead_id": lead["id"], "requires_approval": requires_approval},
    )
    await alerts.emit_event(
        "manual_handoff_imported",
        {"lead_id": lead["id"], "message_id": message["id"], "requires_approval": requires_approval},
    )

    return {
        "lead_id": lead["id"],
        "deal_id": deal_id,
        "message": message,
        "guardrails": guardrail_dict,
        "approval": approval_item,
    }


@router.get("/runs", response_model=AIRunListResponse)
async def list_ai_runs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    repos: RepositorySet = Depends(get_repos),
) -> AIRunListResponse:
    """List recent AI Hub execution telemetry records."""
    rows = await repos.analytics.list_ai_runs(limit=limit, offset=offset)
    return AIRunListResponse(
        items=[AIRunResponse(**row) for row in rows],
        metadata={"limit": limit, "offset": offset, "count": len(rows)},
    )
