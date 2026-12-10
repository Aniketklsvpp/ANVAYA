"""Human escalation creation, retrieval, and supervisor resolution endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import (
    TenantContext,
    get_service_principal,
    get_tenant_context,
    require_any_scope,
    require_roles,
    require_scopes,
)
from app.core.security import ServicePrincipal
from app.dashboard.events import default_event_broker
from app.database.session import get_db_session
from app.escalations import service as escalation_service
from app.schemas.escalations import (
    CreateEscalationRequest,
    EscalationResponse,
    ResolveEscalationRequest,
)

router = APIRouter(prefix="/escalations", tags=["Escalations"])


@router.post(
    "",
    response_model=EscalationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_scopes("escalations:create"))],
)
async def create_escalation(
    request: Request,
    payload: CreateEscalationRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    broker = getattr(request.app.state, "event_broker", default_event_broker)
    status_code, body = await escalation_service.create_escalation(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        payload=payload,
        idempotency_key=idempotency_key,
        actor_id=principal.subject,
        broker=broker,
    )
    return JSONResponse(status_code=status_code, content=body)


@router.get(
    "/{escalation_id}",
    response_model=EscalationResponse,
    dependencies=[Depends(require_any_scope("escalations:create", "supervisor:read"))],
)
async def get_escalation(
    escalation_id: UUID,
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db_session),
) -> EscalationResponse:
    return await escalation_service.get_escalation(
        db,
        hospital_id=tenant.hospital_id,
        escalation_id=escalation_id,
    )


@router.post(
    "/{escalation_id}/resolve",
    response_model=EscalationResponse,
    dependencies=[Depends(require_scopes("supervisor:write"))],
)
async def resolve_escalation(
    request: Request,
    escalation_id: UUID,
    payload: ResolveEscalationRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(require_roles("supervisor")),
    db: AsyncSession = Depends(get_db_session),
) -> EscalationResponse:
    broker = getattr(request.app.state, "event_broker", default_event_broker)
    return await escalation_service.resolve_escalation(
        db,
        hospital_id=tenant.hospital_id,
        escalation_id=escalation_id,
        payload=payload,
        actor_id=principal.subject,
        broker=broker,
    )
