"""Hospital and branch resolution endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext, get_service_principal, get_tenant_context
from app.core.security import ServicePrincipal
from app.database.session import get_db_session
from app.schemas.tenants import BranchListResponse, HospitalResolutionResponse
from app.tenants import service as tenant_service

router = APIRouter(prefix="/hospitals", tags=["Hospitals"])


@router.get("/resolve", response_model=HospitalResolutionResponse)
async def resolve_hospital(
    did_number: str | None = Query(default=None),
    hospital_code: str | None = Query(default=None),
    _: ServicePrincipal = Depends(get_service_principal),
    db: AsyncSession = Depends(get_db_session),
) -> HospitalResolutionResponse:
    return await tenant_service.resolve_hospital(
        db,
        did_number=did_number,
        hospital_code=hospital_code,
    )


@router.get("/{hospital_id}/branches", response_model=BranchListResponse)
async def list_hospital_branches(
    hospital_id: UUID,
    active_only: bool = Query(default=True),
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db_session),
) -> BranchListResponse:
    return await tenant_service.list_branches(
        db,
        hospital_id=tenant.hospital_id,
        path_hospital_id=hospital_id,
        active_only=active_only,
    )
