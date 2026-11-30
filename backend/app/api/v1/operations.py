"""Hospital operations endpoints: OPD queues, patient billing, and report status."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import (
    TenantContext,
    VerifiedPatientContext,
    get_optional_verified_patient,
    get_required_branch_tenant_context,
    get_required_verified_patient,
    get_tenant_context,
)
from app.database.session import get_db_session
from app.operations import service as ops_service
from app.schemas.operations import (
    BillingStatusResponse,
    QueueStatusResponse,
    ReportStatusResponse,
)

router = APIRouter(prefix="/operations", tags=["Operations"])


@router.get("/queues", response_model=QueueStatusResponse)
async def get_queue_status(
    department_id: UUID | None = Query(default=None),
    doctor_id: UUID | None = Query(default=None),
    patient_id: UUID | None = Query(default=None),
    appointment_id: UUID | None = Query(default=None),
    tenant: TenantContext = Depends(get_required_branch_tenant_context),
    verified_ctx: VerifiedPatientContext | None = Depends(get_optional_verified_patient),
    db: AsyncSession = Depends(get_db_session),
) -> QueueStatusResponse:
    assert tenant.branch_id is not None
    return await ops_service.get_queue_status(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        department_id=department_id,
        doctor_id=doctor_id,
        patient_id=patient_id,
        appointment_id=appointment_id,
        verified_ctx=verified_ctx,
    )


@router.get("/billing", response_model=BillingStatusResponse)
async def get_patient_billing(
    patient_id: UUID = Query(...),
    tenant: TenantContext = Depends(get_tenant_context),
    verified_ctx: VerifiedPatientContext = Depends(get_required_verified_patient),
    db: AsyncSession = Depends(get_db_session),
) -> BillingStatusResponse:
    return await ops_service.get_patient_billing(
        db,
        hospital_id=tenant.hospital_id,
        patient_id=patient_id,
        verified_ctx=verified_ctx,
    )


@router.get("/reports", response_model=ReportStatusResponse)
async def get_patient_report_status(
    patient_id: UUID = Query(...),
    tenant: TenantContext = Depends(get_tenant_context),
    verified_ctx: VerifiedPatientContext = Depends(get_required_verified_patient),
    db: AsyncSession = Depends(get_db_session),
) -> ReportStatusResponse:
    return await ops_service.get_patient_report_status(
        db,
        hospital_id=tenant.hospital_id,
        patient_id=patient_id,
        verified_ctx=verified_ctx,
    )
