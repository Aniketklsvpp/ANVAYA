"""Notification dispatch, history, retry, readiness, and delivery webhook endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response, status
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.enums import NotificationStatus
from app.core.config import Settings, get_settings
from app.core.dependencies import (
    TenantContext,
    get_service_principal,
    get_tenant_context,
    require_any_scope,
    require_scopes,
)
from app.core.exceptions import AppError
from app.core.security import ServicePrincipal
from app.database.session import get_db_session
from app.notifications import service as notification_service
from app.notifications.providers import build_messaging_readiness
from app.schemas.notifications import (
    NotificationDeliveryWebhookRequest,
    NotificationDeliveryWebhookResponse,
    NotificationListResponse,
    NotificationReadinessResponse,
    NotificationRequest,
    NotificationResponse,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get(
    "",
    response_model=NotificationListResponse,
    dependencies=[Depends(require_any_scope("notifications:read", "supervisor:read"))],
)
async def list_notifications(
    patient_id: UUID | None = Query(default=None),
    status_filter: NotificationStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db_session),
) -> NotificationListResponse:
    return await notification_service.list_notifications(
        db,
        hospital_id=tenant.hospital_id,
        patient_id=patient_id,
        status_filter=status_filter,
        limit=limit,
    )


@router.get(
    "/readiness",
    response_model=NotificationReadinessResponse,
    dependencies=[Depends(require_any_scope("notifications:read", "supervisor:read"))],
)
async def get_notification_readiness(
    settings: Settings = Depends(get_settings),
) -> NotificationReadinessResponse:
    return NotificationReadinessResponse(**build_messaging_readiness(settings))


@router.post(
    "",
    response_model=NotificationResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_scopes("notifications:create"))],
)
async def send_notification(
    request: Request,
    payload: NotificationRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    provider = getattr(request.app.state, "notification_provider", None)
    status_code, body = await notification_service.send_notification(
        db,
        hospital_id=tenant.hospital_id,
        payload=payload,
        idempotency_key=idempotency_key,
        actor_id=principal.subject,
        settings=settings,
        provider=provider,
    )
    return JSONResponse(status_code=status_code, content=body)


@router.post(
    "/{notification_id}/retry",
    response_model=NotificationResponse,
    dependencies=[Depends(require_any_scope("notifications:create", "supervisor:write"))],
)
async def retry_notification(
    request: Request,
    notification_id: UUID,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> NotificationResponse:
    provider = getattr(request.app.state, "notification_provider", None)
    return await notification_service.retry_notification(
        db,
        hospital_id=tenant.hospital_id,
        notification_id=notification_id,
        actor_id=principal.subject,
        settings=settings,
        provider=provider,
    )


@router.get("/webhooks/whatsapp")
async def verify_whatsapp_webhook(
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
    settings: Settings = Depends(get_settings),
) -> Response:
    expected = settings.whatsapp_verify_token.strip()
    if hub_mode == "subscribe" and expected and hub_verify_token == expected:
        return PlainTextResponse(content=hub_challenge, status_code=status.HTTP_200_OK)
    raise AppError(
        status.HTTP_403_FORBIDDEN,
        "WEBHOOK_VERIFICATION_FAILED",
        "Invalid WhatsApp webhook verification token.",
    )


@router.post(
    "/webhooks/delivery",
    response_model=NotificationDeliveryWebhookResponse,
)
async def handle_delivery_webhook(
    request: Request,
    payload: NotificationDeliveryWebhookRequest,
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    x_anvaya_signature: str | None = Header(default=None, alias="X-Anvaya-Signature"),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> NotificationDeliveryWebhookResponse:
    raw_body = await request.body()
    signature = x_hub_signature_256 or x_anvaya_signature
    return await notification_service.process_delivery_webhook(
        db,
        raw_body=raw_body,
        signature_header=signature,
        payload=payload,
        settings=settings,
    )
