"""Appointment availability, listing, booking, rescheduling, and cancellation endpoints."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.appointments import service as appt_service
from app.common.enums import AppointmentStatus, ConsultationType
from app.core.dependencies import (
    TenantContext,
    VerifiedPatientContext,
    get_optional_verified_patient,
    get_required_branch_tenant_context,
    get_required_verified_patient,
    get_service_principal,
    get_tenant_context,
    require_scopes,
)
from app.core.security import ServicePrincipal
from app.database.session import get_db_session
from app.schemas.appointments import (
    AppointmentListResponse,
    AppointmentResponse,
    AvailabilityResponse,
    BookAppointmentRequest,
    CancelAppointmentRequest,
    RescheduleAppointmentRequest,
)

router = APIRouter(prefix="/appointments", tags=["Appointments"])


@router.get("/availability", response_model=AvailabilityResponse)
async def get_appointment_availability(
    date_from: date = Query(...),
    date_to: date = Query(...),
    department_id: UUID | None = Query(default=None),
    doctor_id: UUID | None = Query(default=None),
    consultation_type: ConsultationType | None = Query(default=None),
    tenant: TenantContext = Depends(get_required_branch_tenant_context),
    db: AsyncSession = Depends(get_db_session),
) -> AvailabilityResponse:
    assert tenant.branch_id is not None
    return await appt_service.get_availability(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        date_from=date_from,
        date_to=date_to,
        department_id=department_id,
        doctor_id=doctor_id,
        consultation_type=consultation_type,
    )


@router.get("", response_model=AppointmentListResponse)
async def list_patient_appointments(
    patient_id: UUID = Query(...),
    status_filter: AppointmentStatus | None = Query(default=None, alias="status"),
    tenant: TenantContext = Depends(get_tenant_context),
    verified_ctx: VerifiedPatientContext = Depends(get_required_verified_patient),
    db: AsyncSession = Depends(get_db_session),
) -> AppointmentListResponse:
    return await appt_service.list_patient_appointments(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        patient_id=patient_id,
        status_filter=status_filter,
        verified_ctx=verified_ctx,
    )


@router.post(
    "",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_scopes("appointments:write"))],
)
async def book_appointment(
    payload: BookAppointmentRequest,
    tenant: TenantContext = Depends(get_required_branch_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    verified_ctx: VerifiedPatientContext = Depends(get_required_verified_patient),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    assert tenant.branch_id is not None
    status_code, body = await appt_service.book_appointment(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        payload=payload,
        idempotency_key=idempotency_key,
        verified_ctx=verified_ctx,
        actor_id=principal.subject,
    )
    return JSONResponse(status_code=status_code, content=body)


@router.get("/{appointment_id}", response_model=AppointmentResponse)
async def get_appointment(
    appointment_id: UUID,
    tenant: TenantContext = Depends(get_tenant_context),
    verified_ctx: VerifiedPatientContext | None = Depends(get_optional_verified_patient),
    db: AsyncSession = Depends(get_db_session),
) -> AppointmentResponse:
    return await appt_service.get_appointment(
        db,
        hospital_id=tenant.hospital_id,
        appointment_id=appointment_id,
        verified_ctx=verified_ctx,
    )


@router.post(
    "/{appointment_id}/reschedule",
    response_model=AppointmentResponse,
    dependencies=[Depends(require_scopes("appointments:write"))],
)
async def reschedule_appointment(
    appointment_id: UUID,
    payload: RescheduleAppointmentRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    verified_ctx: VerifiedPatientContext = Depends(get_required_verified_patient),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    status_code, body = await appt_service.reschedule_appointment(
        db,
        hospital_id=tenant.hospital_id,
        appointment_id=appointment_id,
        payload=payload,
        idempotency_key=idempotency_key,
        verified_ctx=verified_ctx,
        actor_id=principal.subject,
    )
    return JSONResponse(status_code=status_code, content=body)


@router.post(
    "/{appointment_id}/cancel",
    response_model=AppointmentResponse,
    dependencies=[Depends(require_scopes("appointments:write"))],
)
async def cancel_appointment(
    appointment_id: UUID,
    payload: CancelAppointmentRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    verified_ctx: VerifiedPatientContext = Depends(get_required_verified_patient),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    status_code, body = await appt_service.cancel_appointment(
        db,
        hospital_id=tenant.hospital_id,
        appointment_id=appointment_id,
        payload=payload,
        idempotency_key=idempotency_key,
        verified_ctx=verified_ctx,
        actor_id=principal.subject,
    )
    return JSONResponse(status_code=status_code, content=body)
