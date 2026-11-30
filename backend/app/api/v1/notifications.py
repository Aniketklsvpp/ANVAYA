"""Notification dispatch endpoint."""

from fastapi import APIRouter, Depends, Header, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.dependencies import TenantContext, get_service_principal, get_tenant_context
from app.core.security import ServicePrincipal
from app.database.session import get_db_session
from app.notifications import service as notification_service
from app.schemas.notifications import NotificationRequest, NotificationResponse

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.post("", response_model=NotificationResponse, status_code=status.HTTP_202_ACCEPTED)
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
