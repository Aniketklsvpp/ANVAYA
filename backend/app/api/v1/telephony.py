"""Telephony readiness, signed inbound webhooks, and human escalation transfer endpoints."""

import json
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.webhook_security import verify_webhook_hmac
from app.core.config import Settings, get_settings
from app.core.dependencies import (
    TenantContext,
    get_service_principal,
    get_tenant_context,
    require_roles,
    require_scopes,
)
from app.core.exceptions import AppError
from app.core.security import ServicePrincipal
from app.dashboard.events import default_event_broker
from app.database.session import get_db_session
from app.schemas.telephony import (
    InboundTelephonyWebhookRequest,
    InboundTelephonyWebhookResponse,
    TelephonyReadinessResponse,
    TransferRequestPayload,
    TransferStatusResponse,
    TransferWebhookStatusRequest,
)
from app.telephony import service as telephony_service

router = APIRouter(prefix="/telephony", tags=["Telephony"])


async def _require_transfer_requester(
    principal: ServicePrincipal = Depends(get_service_principal),
) -> ServicePrincipal:
    if principal.role == "supervisor" and "supervisor:write" in principal.scopes:
        return principal
    if principal.role == "voice_agent" and "escalations:create" in principal.scopes:
        return principal
    raise AppError(
        status.HTTP_403_FORBIDDEN,
        "INSUFFICIENT_ROLE",
        "Caller lacks role/scope required to request escalation transfer.",
    )


async def _verify_webhook_signature_before_body_parse(
    request: Request,
    x_anvaya_signature: str | None = Header(default=None, alias="X-Anvaya-Signature"),
    settings: Settings = Depends(get_settings),
) -> bytes:
    """Verify webhook signature before Pydantic JSON parsing so invalid signatures fail with 401."""
    raw_body = await request.body()
    ts_epoch: int | None = None
    try:
        parsed = json.loads(raw_body)
        if isinstance(parsed, dict) and isinstance(parsed.get("timestamp_epoch"), int):
            ts_epoch = parsed["timestamp_epoch"]
    except (ValueError, TypeError):
        ts_epoch = None
    adapter = getattr(request.app.state, "telephony_adapter", None)
    verify_fn = getattr(adapter, "verify_webhook_signature", None) if adapter is not None else None
    if callable(verify_fn):
        verify_fn(
            raw_body=raw_body,
            signature_header=x_anvaya_signature,
            secret=settings.telephony_webhook_secret,
            timestamp_epoch=ts_epoch,
            replay_ttl_seconds=settings.telephony_replay_ttl_seconds,
        )
    else:
        verify_webhook_hmac(
            raw_body=raw_body,
            signature_header=x_anvaya_signature,
            secret=settings.telephony_webhook_secret,
            timestamp_epoch=ts_epoch,
            replay_ttl_seconds=settings.telephony_replay_ttl_seconds,
            require_timestamp=False,
        )
    return raw_body


@router.get(
    "/readiness",
    response_model=TelephonyReadinessResponse,
    dependencies=[Depends(require_roles("supervisor")), Depends(require_scopes("supervisor:read"))],
)
async def get_telephony_readiness(
    request: Request,
    settings: Settings = Depends(get_settings),
    _tenant: TenantContext = Depends(get_tenant_context),
) -> TelephonyReadinessResponse:
    adapter = getattr(request.app.state, "telephony_adapter", None)
    return telephony_service.get_telephony_readiness(settings, adapter=adapter)


@router.post("/webhooks/inbound", response_model=InboundTelephonyWebhookResponse)
async def receive_inbound_telephony_webhook(
    request: Request,
    payload: InboundTelephonyWebhookRequest,
    raw_body: bytes = Depends(_verify_webhook_signature_before_body_parse),
    x_anvaya_signature: str | None = Header(default=None, alias="X-Anvaya-Signature"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> InboundTelephonyWebhookResponse:
    adapter = getattr(request.app.state, "telephony_adapter", None)
    return await telephony_service.handle_inbound_telephony_webhook(
        db,
        raw_body=raw_body,
        signature_header=x_anvaya_signature,
        payload=payload,
        settings=settings,
        adapter=adapter,
    )


@router.post(
    "/escalations/{escalation_id}/transfer",
    response_model=TransferStatusResponse,
)
async def request_escalation_transfer(
    request: Request,
    escalation_id: UUID,
    payload: TransferRequestPayload,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(_require_transfer_requester),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> TransferStatusResponse:
    adapter = getattr(request.app.state, "telephony_adapter", None)
    broker = getattr(request.app.state, "event_broker", default_event_broker)
    return await telephony_service.request_escalation_transfer(
        db,
        hospital_id=tenant.hospital_id,
        escalation_id=escalation_id,
        payload=payload,
        actor_id=principal.subject,
        actor_role=principal.role,
        settings=settings,
        adapter=adapter,
        broker=broker,
    )


@router.post("/webhooks/transfer-status", response_model=TransferStatusResponse)
async def receive_transfer_status_webhook(
    request: Request,
    payload: TransferWebhookStatusRequest,
    raw_body: bytes = Depends(_verify_webhook_signature_before_body_parse),
    x_anvaya_signature: str | None = Header(default=None, alias="X-Anvaya-Signature"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> TransferStatusResponse:
    adapter = getattr(request.app.state, "telephony_adapter", None)
    broker = getattr(request.app.state, "event_broker", default_event_broker)
    return await telephony_service.process_transfer_status_webhook(
        db,
        raw_body=raw_body,
        signature_header=x_anvaya_signature,
        payload=payload,
        settings=settings,
        adapter=adapter,
        broker=broker,
    )
