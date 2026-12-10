"""Safety evaluation endpoint."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.dependencies import (
    TenantContext,
    get_service_principal,
    get_tenant_context,
    require_scopes,
)
from app.core.security import ServicePrincipal
from app.dashboard.events import default_event_broker
from app.database.session import get_db_session
from app.safety import service as safety_service
from app.schemas.safety import SafetyEvaluateRequest, SafetyEvaluateResponse

router = APIRouter(prefix="/safety", tags=["Safety"])


@router.post(
    "/evaluate",
    response_model=SafetyEvaluateResponse,
    dependencies=[Depends(require_scopes("safety:evaluate"))],
)
async def evaluate_safety(
    request: Request,
    payload: SafetyEvaluateRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> SafetyEvaluateResponse:
    broker = getattr(request.app.state, "event_broker", default_event_broker)
    return await safety_service.evaluate_safety(
        db,
        hospital_id=tenant.hospital_id,
        payload=payload,
        settings=settings,
        actor_id=principal.subject,
        broker=broker,
    )
