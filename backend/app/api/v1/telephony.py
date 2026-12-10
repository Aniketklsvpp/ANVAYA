"""Telephony readiness, signed inbound webhooks, and human escalation transfer endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.dependencies import (
    TenantContext,
    get_service_principal,
    get_tenant_context,
    require_roles,
    require_scopes,
)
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
    x_anvaya_signature: str | None = Header(default=None, alias="X-Anvaya-Signature"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> InboundTelephonyWebhookResponse:
    raw_body = await request.body()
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
    dependencies=[Depends(require_roles("supervisor")), Depends(require_scopes("supervisor:write"))],
)
async def request_escalation_transfer(
    request: Request,
    escalation_id: UUID,
    payload: TransferRequestPayload,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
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
        settings=settings,
        adapter=adapter,
        broker=broker,
    )


@router.post("/webhooks/transfer-status", response_model=TransferStatusResponse)
async def receive_transfer_status_webhook(
    request: Request,
    payload: TransferWebhookStatusRequest,
    x_anvaya_signature: str | None = Header(default=None, alias="X-Anvaya-Signature"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> TransferStatusResponse:
    raw_body = await request.body()
    return await telephony_service.process_transfer_status_webhook(
        db,
        raw_body=raw_body,
        signature_header=x_anvaya_signature,
        payload=payload,
        settings=settings,
    )
