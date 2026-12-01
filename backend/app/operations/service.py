"""Hospital operations services: OPD queues, patient billing, and report readiness status."""

from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.enums import AppointmentStatus
from app.core.dependencies import VerifiedPatientContext
from app.core.exceptions import AppError
from app.database.base import utcnow
from app.models.appointment import Appointment, Department, Doctor
from app.models.operations import BillingRecord, QueueRecord, ReportStatusRecord
from app.models.patient import Patient
from app.models.tenant import Branch
from app.schemas.operations import (
    BillingStatusResponse,
    DepartmentQueueItem,
    InvoiceSummary,
    QueueStatusResponse,
    ReportStatusItem,
    ReportStatusResponse,
)


async def get_queue_status(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID,
    department_id: UUID | None = None,
    doctor_id: UUID | None = None,
    patient_id: UUID | None = None,
    appointment_id: UUID | None = None,
    verified_ctx: VerifiedPatientContext | None = None,
) -> QueueStatusResponse:
    """Return branch-scoped OPD queue wait metrics; gate patient-specific token behind verification."""
    branch = (
        await db.execute(
            select(Branch).where(Branch.id == branch_id, Branch.hospital_id == hospital_id)
        )
    ).scalar_one_or_none()
    if branch is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Branch not found.")

    effective_patient_id: UUID | None = patient_id
    patient_active_appt: Appointment | None = None

    if patient_id is not None or appointment_id is not None:
        if verified_ctx is None:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "PATIENT_NOT_VERIFIED",
                "Patient verification is required to view personal queue tokens.",
            )
        if appointment_id is not None:
            appt = (
                await db.execute(
                    select(Appointment).where(
                        Appointment.id == appointment_id,
                        Appointment.hospital_id == hospital_id,
                    )
                )
            ).scalar_one_or_none()
            if appt is None:
                raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Appointment not found.")
            if not verified_ctx.is_supervisor and verified_ctx.patient_id != appt.patient_id:
                raise AppError(
                    status.HTTP_403_FORBIDDEN,
                    "PATIENT_NOT_VERIFIED",
                    "Verification token does not match the requested appointment.",
                )
            effective_patient_id = appt.patient_id
            patient_active_appt = appt
        elif patient_id is not None:
            if not verified_ctx.is_supervisor and verified_ctx.patient_id != patient_id:
                raise AppError(
                    status.HTTP_403_FORBIDDEN,
                    "PATIENT_NOT_VERIFIED",
                    "Verification token does not match the requested patient_id.",
                )
            patient_active_appt = (
                await db.execute(
                    select(Appointment)
                    .where(
                        Appointment.hospital_id == hospital_id,
                        Appointment.branch_id == branch_id,
                        Appointment.patient_id == patient_id,
                        Appointment.status.in_(
                            [
                                AppointmentStatus.CONFIRMED.value,
                                AppointmentStatus.RESCHEDULED.value,
                                AppointmentStatus.CHECKED_IN.value,
                            ]
                        ),
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()

    stmt = (
        select(QueueRecord, Department, Doctor)
        .join(Department, QueueRecord.department_id == Department.id)
        .outerjoin(Doctor, QueueRecord.doctor_id == Doctor.id)
        .where(
            QueueRecord.hospital_id == hospital_id,
            QueueRecord.branch_id == branch_id,
        )
    )
    if department_id is not None:
        stmt = stmt.where(QueueRecord.department_id == department_id)
    if doctor_id is not None:
        stmt = stmt.where(QueueRecord.doctor_id == doctor_id)

    rows = (await db.execute(stmt)).all()

    items: list[DepartmentQueueItem] = []
    for q, dept, doc in rows:
        p_token = None
        ahead = None
        if (
            effective_patient_id is not None
            and patient_active_appt is not None
            and patient_active_appt.department_id == dept.id
        ):
            ahead = q.waiting_count
            p_token = f"{dept.code}-{q.waiting_count + 15:03d}"
        items.append(
            DepartmentQueueItem(
                department_id=dept.id,
                department_name=dept.name,
                doctor_id=doc.id if doc else None,
                doctor_name=doc.full_name if doc else None,
                current_token=q.current_token,
                waiting_count=q.waiting_count,
                estimated_wait_minutes=q.estimated_wait_minutes,
                patient_token=p_token,
                patients_ahead_of_caller=ahead,
            )
        )

    return QueueStatusResponse(
        hospital_id=hospital_id,
        branch_id=branch_id,
        updated_at=utcnow(),
        queues=items,
    )


async def get_patient_billing(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    patient_id: UUID,
    verified_ctx: VerifiedPatientContext,
) -> BillingStatusResponse:
    """Return verified patient billing summary strictly from stored BillingRecord rows."""
    if not verified_ctx.is_supervisor and verified_ctx.patient_id != patient_id:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Verification token does not match the requested patient_id.",
        )

    patient = (
        await db.execute(
            select(Patient).where(Patient.id == patient_id, Patient.hospital_id == hospital_id)
        )
    ).scalar_one_or_none()
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient not found.")

    rows = (
        await db.execute(
            select(BillingRecord)
            .where(
                BillingRecord.hospital_id == hospital_id,
                BillingRecord.patient_id == patient_id,
            )
            .order_by(BillingRecord.issued_at.desc())
        )
    ).scalars().all()

    total_outstanding = round(sum(float(r.amount_due) for r in rows), 2)
    currency = rows[0].currency if rows else "INR"
    return BillingStatusResponse(
        hospital_id=hospital_id,
        patient_id=patient_id,
        total_outstanding=total_outstanding,
        currency=currency,
        invoices=[
            InvoiceSummary(
                invoice_id=r.id,
                invoice_number=r.invoice_number,
                description=r.description,
                total_amount=r.total_amount,
                amount_paid=r.amount_paid,
                amount_due=r.amount_due,
                currency=r.currency,
                payment_status=r.payment_status,  # type: ignore[arg-type]
                issued_at=r.issued_at,
            )
            for r in rows
        ],
    )


async def get_patient_report_status(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    patient_id: UUID,
    verified_ctx: VerifiedPatientContext,
) -> ReportStatusResponse:
    """Return administrative report readiness statuses only (never clinical interpretations)."""
    if not verified_ctx.is_supervisor and verified_ctx.patient_id != patient_id:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Verification token does not match the requested patient_id.",
        )

    patient = (
        await db.execute(
            select(Patient).where(Patient.id == patient_id, Patient.hospital_id == hospital_id)
        )
    ).scalar_one_or_none()
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient not found.")

    rows = (
        await db.execute(
            select(ReportStatusRecord)
            .where(
                ReportStatusRecord.hospital_id == hospital_id,
                ReportStatusRecord.patient_id == patient_id,
            )
            .order_by(ReportStatusRecord.ordered_at.desc())
        )
    ).scalars().all()

    return ReportStatusResponse(
        hospital_id=hospital_id,
        patient_id=patient_id,
        disclaimer="Report readiness status only. Clinical interpretation must be provided by a physician.",
        reports=[
            ReportStatusItem(
                order_id=r.id,
                test_name=r.test_name,
                category=r.category,  # type: ignore[arg-type]
                status=r.status,  # type: ignore[arg-type]
                expected_ready_at=r.expected_ready_at,
                pickup_location=r.pickup_location,
                ordered_at=r.ordered_at,
            )
            for r in rows
        ],
    )
