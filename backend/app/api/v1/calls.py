"""Call session endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.calls import service as call_service
from app.core.dependencies import (
    TenantContext,
    get_service_principal,
    get_tenant_context,
    require_scopes,
)
from app.core.security import ServicePrincipal
from app.database.session import get_db_session
from app.schemas.calls import CallSessionResponse, EndCallRequest, StartCallRequest

router = APIRouter(prefix="/calls", tags=["Calls"])


@router.post(
    "",
    response_model=CallSessionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_scopes("calls:write"))],
)
async def start_call_session(
    payload: StartCallRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=8, max_length=128
    ),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    status_code, body = await call_service.start_call_session(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        payload=payload,
        actor_id=principal.subject,
        idempotency_key=idempotency_key,
    )
    return JSONResponse(status_code=status_code, content=body)


@router.get("/{call_id}", response_model=CallSessionResponse)
async def get_call_session(
    call_id: UUID,
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db_session),
) -> CallSessionResponse:
    return await call_service.get_call_session(
        db,
        hospital_id=tenant.hospital_id,
        call_id=call_id,
    )


@router.post(
    "/{call_id}/end",
    response_model=CallSessionResponse,
    dependencies=[Depends(require_scopes("calls:write"))],
)
async def end_call_session(
    call_id: UUID,
    payload: EndCallRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    db: AsyncSession = Depends(get_db_session),
) -> CallSessionResponse:
    return await call_service.end_call_session(
        db,
        hospital_id=tenant.hospital_id,
        call_id=call_id,
        payload=payload,
        actor_id=principal.subject,
    )
