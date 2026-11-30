"""Department and doctor discovery endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.appointments import service as appt_service
from app.core.dependencies import TenantContext, get_tenant_context
from app.database.session import get_db_session
from app.schemas.appointments import DepartmentListResponse, DoctorListResponse

router = APIRouter(tags=["Discovery"])


@router.get("/departments", response_model=DepartmentListResponse)
async def list_departments(
    query: str | None = Query(default=None),
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db_session),
) -> DepartmentListResponse:
    return await appt_service.list_departments(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        query=query,
    )


@router.get("/doctors", response_model=DoctorListResponse)
async def list_doctors(
    department_id: UUID | None = Query(default=None),
    language: str | None = Query(default=None),
    query: str | None = Query(default=None),
    accepting_new_patients: bool | None = Query(default=None),
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db_session),
) -> DoctorListResponse:
    return await appt_service.list_doctors(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        department_id=department_id,
        language=language,
        query=query,
        accepting_new_patients=accepting_new_patients,
    )
