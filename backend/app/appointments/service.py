"""Department/doctor discovery, slot availability, and transactional appointment engine."""

from datetime import date
from typing import Any, cast
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import (
    ActorType,
    AppointmentStatus,
    ConsultationType,
    JourneyState,
    NotificationTemplateCode,
    RealtimeEventType,
)
from app.core.config import Settings, get_settings
from app.core.dependencies import VerifiedPatientContext
from app.core.exceptions import AppError
from app.core.idempotency import IdempotencyService, compute_request_hash
from app.dashboard.events import default_event_broker, persist_realtime_event
from app.database.base import utcnow
from app.journey.service import apply_journey_transition
from app.models.appointment import (
    Appointment,
    AppointmentSlot,
    Department,
    Doctor,
    DoctorDepartment,
)
from app.models.journey import CallSession, PatientJourney
from app.models.patient import Patient
from app.models.tenant import Branch
from app.notifications.service import trigger_appointment_notification
from app.schemas.appointments import (
    AppointmentListResponse,
    AppointmentResponse,
    AvailabilityResponse,
    BookAppointmentRequest,
    CancelAppointmentRequest,
    DepartmentListResponse,
    DepartmentSummary,
    DoctorListResponse,
    DoctorSummary,
    RescheduleAppointmentRequest,
    SlotSummary,
)

_ACTIVE_APPOINTMENT_STATUSES = {
    AppointmentStatus.CONFIRMED.value,
    AppointmentStatus.RESCHEDULED.value,
    AppointmentStatus.CHECKED_IN.value,
}


def _default_prep_for_visit(
    consultation_type: ConsultationType, department_code: str
) -> tuple[bool, list[str]]:
    if consultation_type == ConsultationType.DIAGNOSTIC_LAB:
        return True, [
            "Fast for 10-12 hours (water allowed) if fasting blood tests are ordered.",
            "Bring prior lab reports and government photo ID.",
        ]
    if department_code.upper() == "CARD":
        return True, [
            "Bring prior ECG, echo reports, and current medication list.",
            "Arrive 15 minutes before scheduled consultation.",
        ]
    return False, []


def _to_appointment_response(
    appt: Appointment,
    *,
    doctor: Doctor,
    department: Department,
    slot: AppointmentSlot,
    journey_state: JourneyState,
) -> AppointmentResponse:
    return AppointmentResponse(
        appointment_id=appt.id,
        booking_reference=appt.booking_reference,
        hospital_id=appt.hospital_id,
        branch_id=appt.branch_id,
        patient_id=appt.patient_id,
        doctor_id=appt.doctor_id,
        doctor_name=doctor.full_name,
        department_name=department.name,
        slot_id=appt.slot_id,
        start_time=slot.start_time,
        end_time=slot.end_time,
        consultation_type=ConsultationType(appt.consultation_type),
        status=AppointmentStatus(appt.status),
        preparation_required=appt.preparation_required,
        preparation_instructions=list(appt.preparation_instructions or []),
        journey_state=journey_state,
    )


async def list_departments(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None = None,
    query: str | None = None,
) -> DepartmentListResponse:
    stmt = select(Department).where(Department.hospital_id == hospital_id)
    if branch_id is not None:
        stmt = stmt.where(or_(Department.branch_id == branch_id, Department.branch_id.is_(None)))
    if query:
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                Department.name.ilike(pattern),
                Department.code.ilike(pattern),
                Department.description.ilike(pattern),
            )
        )
    stmt = stmt.order_by(Department.name.asc())
    rows = (await db.execute(stmt)).scalars().all()
    return DepartmentListResponse(
        hospital_id=hospital_id,
        departments=[
            DepartmentSummary(
                department_id=d.id,
                hospital_id=d.hospital_id,
                branch_id=d.branch_id,
                name=d.name,
                code=d.code,
                description=d.description,
                floor_location=d.floor_location,
            )
            for d in rows
        ],
    )


async def list_doctors(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None = None,
    department_id: UUID | None = None,
    language: str | None = None,
    query: str | None = None,
    accepting_new_patients: bool | None = None,
) -> DoctorListResponse:
    stmt = (
        select(Doctor, Department)
        .join(DoctorDepartment, DoctorDepartment.doctor_id == Doctor.id)
        .join(Department, DoctorDepartment.department_id == Department.id)
        .where(Doctor.hospital_id == hospital_id, DoctorDepartment.is_primary.is_(True))
    )
    if branch_id is not None:
        stmt = stmt.where(Doctor.branch_id == branch_id)
    if department_id is not None:
        stmt = stmt.where(Department.id == department_id)
    if accepting_new_patients is not None:
        stmt = stmt.where(Doctor.accepting_new_patients.is_(accepting_new_patients))
    if query:
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(Doctor.full_name.ilike(pattern), Doctor.specialty.ilike(pattern))
        )
    stmt = stmt.order_by(Doctor.full_name.asc())
    rows = (await db.execute(stmt)).all()

    doctors: list[DoctorSummary] = []
    lang_filter = language.strip().lower() if language else None
    for doc, dept in rows:
        doc_langs = [l.lower() for l in (doc.languages or [])]
        if lang_filter and lang_filter not in doc_langs:
            continue
        doctors.append(
            DoctorSummary(
                doctor_id=doc.id,
                hospital_id=doc.hospital_id,
                branch_id=doc.branch_id,
                full_name=doc.full_name,
                department_id=dept.id,
                department_name=dept.name,
                specialty=doc.specialty,
                qualifications=doc.qualifications,
                languages=list(doc.languages or []),
                consultation_fee=doc.consultation_fee,
                currency=doc.currency,
                accepting_new_patients=doc.accepting_new_patients,
            )
        )
    return DoctorListResponse(hospital_id=hospital_id, doctors=doctors)


async def get_availability(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID,
    date_from: date,
    date_to: date,
    department_id: UUID | None = None,
    doctor_id: UUID | None = None,
    consultation_type: ConsultationType | None = None,
) -> AvailabilityResponse:
    if date_from > date_to:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            "date_from must be on or before date_to.",
        )

    branch = (
        await db.execute(
            select(Branch).where(Branch.id == branch_id, Branch.hospital_id == hospital_id)
        )
    ).scalar_one_or_none()
    if branch is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Branch not found.")

    stmt = (
        select(AppointmentSlot, Doctor)
        .join(Doctor, AppointmentSlot.doctor_id == Doctor.id)
        .where(
            AppointmentSlot.hospital_id == hospital_id,
            AppointmentSlot.branch_id == branch_id,
            AppointmentSlot.is_available.is_(True),
            AppointmentSlot.local_date >= date_from,
            AppointmentSlot.local_date <= date_to,
        )
    )
    if department_id is not None:
        stmt = stmt.where(AppointmentSlot.department_id == department_id)
    if doctor_id is not None:
        stmt = stmt.where(AppointmentSlot.doctor_id == doctor_id)
    if consultation_type is not None:
        stmt = stmt.where(AppointmentSlot.consultation_type == consultation_type.value)

    stmt = stmt.order_by(AppointmentSlot.start_time.asc())
    rows = (await db.execute(stmt)).all()

    return AvailabilityResponse(
        hospital_id=hospital_id,
        branch_id=branch_id,
        timezone=branch.timezone,
        slots=[
            SlotSummary(
                slot_id=slot.id,
                doctor_id=slot.doctor_id,
                doctor_name=doc.full_name,
                department_id=slot.department_id,
                branch_id=slot.branch_id,
                start_time=slot.start_time,
                end_time=slot.end_time,
                local_date=slot.local_date,
                local_start_time=slot.local_start_time,
                consultation_type=ConsultationType(slot.consultation_type),
                available=slot.is_available,
            )
            for slot, doc in rows
        ],
    )


async def list_patient_appointments(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None,
    patient_id: UUID,
    status_filter: AppointmentStatus | None,
    verified_ctx: VerifiedPatientContext,
) -> AppointmentListResponse:
    if not verified_ctx.is_supervisor and verified_ctx.patient_id != patient_id:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Verification token does not match the requested patient.",
        )

    stmt = (
        select(Appointment, Doctor, Department, AppointmentSlot, PatientJourney)
        .join(Doctor, Appointment.doctor_id == Doctor.id)
        .join(Department, Appointment.department_id == Department.id)
        .join(AppointmentSlot, Appointment.slot_id == AppointmentSlot.id)
        .outerjoin(PatientJourney, Appointment.journey_id == PatientJourney.id)
        .where(
            Appointment.hospital_id == hospital_id,
            Appointment.patient_id == patient_id,
        )
    )
    if branch_id is not None:
        stmt = stmt.where(Appointment.branch_id == branch_id)
    if status_filter is not None:
        stmt = stmt.where(Appointment.status == status_filter.value)

    stmt = stmt.order_by(AppointmentSlot.start_time.asc())
    rows = (await db.execute(stmt)).all()

    items = [
        _to_appointment_response(
            appt,
            doctor=doc,
            department=dept,
            slot=slot,
            journey_state=JourneyState(journey.current_state)
            if journey
            else JourneyState.APPOINTMENT_CONFIRMED,
        )
        for appt, doc, dept, slot, journey in rows
    ]
    return AppointmentListResponse(
        hospital_id=hospital_id,
        patient_id=patient_id,
        appointments=items,
    )


async def get_appointment(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    appointment_id: UUID,
    verified_ctx: VerifiedPatientContext | None,
) -> AppointmentResponse:
    if verified_ctx is None:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Patient verification or supervisor authorization is required.",
        )

    row = (
        await db.execute(
            select(Appointment, Doctor, Department, AppointmentSlot, PatientJourney)
            .join(Doctor, Appointment.doctor_id == Doctor.id)
            .join(Department, Appointment.department_id == Department.id)
            .join(AppointmentSlot, Appointment.slot_id == AppointmentSlot.id)
            .outerjoin(PatientJourney, Appointment.journey_id == PatientJourney.id)
            .where(Appointment.id == appointment_id, Appointment.hospital_id == hospital_id)
        )
    ).first()
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Appointment not found.")
    appt, doc, dept, slot, journey = row

    if not verified_ctx.is_supervisor and verified_ctx.patient_id != appt.patient_id:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Verification token does not match the appointment owner.",
        )

    return _to_appointment_response(
        appt,
        doctor=doc,
        department=dept,
        slot=slot,
        journey_state=JourneyState(journey.current_state)
        if journey
        else JourneyState.APPOINTMENT_CONFIRMED,
    )


async def _lock_and_claim_slot(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None,
    slot_id: UUID,
    consultation_type: ConsultationType | None = None,
) -> tuple[AppointmentSlot, Doctor, Department]:
    stmt = select(AppointmentSlot).where(
        AppointmentSlot.id == slot_id,
        AppointmentSlot.hospital_id == hospital_id,
    )
    if branch_id is not None:
        stmt = stmt.where(AppointmentSlot.branch_id == branch_id)
    if db.get_bind().dialect.name == "postgresql":
        stmt = stmt.with_for_update()

    slot = (await db.execute(stmt)).scalar_one_or_none()
    if slot is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Appointment slot not found.")

    if consultation_type is not None and slot.consultation_type != consultation_type.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "SLOT_TYPE_MISMATCH",
            "Requested consultation_type does not match the selected slot.",
        )
    if not slot.is_available:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "SLOT_UNAVAILABLE",
            "The requested appointment slot is no longer available.",
        )

    claim = (
        update(AppointmentSlot)
        .where(
            AppointmentSlot.id == slot.id,
            AppointmentSlot.hospital_id == hospital_id,
            AppointmentSlot.is_available.is_(True),
            AppointmentSlot.version == slot.version,
        )
        .values(is_available=False, version=slot.version + 1, updated_at=utcnow())
    )
    res = cast(CursorResult[Any], await db.execute(claim))
    if res.rowcount != 1:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "SLOT_UNAVAILABLE",
            "The requested appointment slot was booked concurrently.",
        )
    await db.refresh(slot)

    doc = (await db.execute(select(Doctor).where(Doctor.id == slot.doctor_id))).scalar_one()
    dept = (await db.execute(select(Department).where(Department.id == slot.department_id))).scalar_one()
    return slot, doc, dept


async def book_appointment(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID,
    payload: BookAppointmentRequest,
    idempotency_key: str,
    verified_ctx: VerifiedPatientContext,
    actor_id: str,
    notification_settings: Settings | None = None,
) -> tuple[int, dict]:
    """Atomically validate, lock slot, commit booking, advance journey, and store idempotency."""
    req_hash = compute_request_hash(payload.model_dump(mode="json"))
    existing = await IdempotencyService.get_existing(
        db,
        hospital_id=hospital_id,
        endpoint_key="POST:/appointments",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )
    if existing:
        return existing

    if not verified_ctx.is_supervisor:
        if verified_ctx.patient_id != payload.patient_id:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "PATIENT_NOT_VERIFIED",
                "Verification token does not match the patient_id in booking request.",
            )
        if verified_ctx.call_id != payload.call_id:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "PATIENT_NOT_VERIFIED",
                "Verification token is not bound to the active call_id.",
            )

    if not payload.explicit_confirmation:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "CONFIRMATION_REQUIRED",
            "Appointment booking requires explicit_confirmation: true.",
        )

    patient = (
        await db.execute(
            select(Patient).where(Patient.id == payload.patient_id, Patient.hospital_id == hospital_id)
        )
    ).scalar_one_or_none()
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient not found.")

    call = (
        await db.execute(
            select(CallSession).where(
                CallSession.id == payload.call_id,
                CallSession.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if call is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Call session not found.")

    journey = (
        await db.execute(
            select(PatientJourney).where(
                PatientJourney.id == payload.journey_id,
                PatientJourney.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if journey is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient journey not found.")

    slot, doc, dept = await _lock_and_claim_slot(
        db,
        hospital_id=hospital_id,
        branch_id=branch_id,
        slot_id=payload.slot_id,
        consultation_type=payload.consultation_type,
    )

    # Prevent duplicate active appointment for the same patient on the same slot or overlapping doctor+time
    dup_patient_appt = (
        await db.execute(
            select(Appointment)
            .join(AppointmentSlot, Appointment.slot_id == AppointmentSlot.id)
            .where(
                Appointment.hospital_id == hospital_id,
                Appointment.patient_id == payload.patient_id,
                Appointment.doctor_id == doc.id,
                AppointmentSlot.start_time == slot.start_time,
                Appointment.status.in_(list(_ACTIVE_APPOINTMENT_STATUSES)),
            )
        )
    ).scalar_one_or_none()
    if dup_patient_appt is not None:
        await db.rollback()
        raise AppError(
            status.HTTP_409_CONFLICT,
            "DUPLICATE_APPOINTMENT",
            "Patient already has an active appointment for this doctor and time.",
        )

    prep_req, prep_list = _default_prep_for_visit(payload.consultation_type, dept.code)
    now = utcnow()
    appt = Appointment(
        hospital_id=hospital_id,
        branch_id=branch_id,
        patient_id=payload.patient_id,
        doctor_id=doc.id,
        department_id=dept.id,
        slot_id=slot.id,
        call_id=payload.call_id,
        journey_id=journey.id,
        booking_reference=f"ANV-{now.year}-{uuid4().hex[:6].upper()}",
        consultation_type=payload.consultation_type.value,
        visit_reason=payload.visit_reason,
        status=AppointmentStatus.CONFIRMED.value,
        preparation_required=prep_req,
        preparation_instructions=prep_list,
        explicit_confirmation=True,
        confirmed_at=now,
    )
    db.add(appt)

    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            status.HTTP_409_CONFLICT,
            "SLOT_UNAVAILABLE",
            "The requested appointment slot is already booked.",
        ) from exc

    # Advance journey cleanly to APPOINTMENT_CONFIRMED
    if journey.current_state in {
        JourneyState.VERIFIED.value,
        JourneyState.INTAKE_COMPLETED.value,
        JourneyState.FOLLOW_UP.value,
    }:
        journey = await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=payload.call_id,
            target_state=JourneyState.APPOINTMENT_SELECTION,
            actor_type=ActorType.SYSTEM,
            actor_id=actor_id,
            reason="Slot selected for booking",
        )
    if journey.current_state == JourneyState.APPOINTMENT_SELECTION.value:
        journey = await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=payload.call_id,
            target_state=JourneyState.APPOINTMENT_CONFIRMED,
            actor_type=ActorType.VOICE_AGENT,
            actor_id=actor_id,
            reason=f"Confirmed booking {appt.booking_reference}",
            metadata={"appointment_id": str(appt.id), "booking_reference": appt.booking_reference},
            internal_appointment_grant=True,
        )

    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=payload.call_id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="APPOINTMENT_BOOKED",
        resource_type="appointment",
        resource_id=str(appt.id),
        metadata={
            "booking_reference": appt.booking_reference,
            "slot_id": str(slot.id),
            "doctor_id": str(doc.id),
            "patient_id": str(payload.patient_id),
        },
    )

    resp_dict = _to_appointment_response(
        appt,
        doctor=doc,
        department=dept,
        slot=slot,
        journey_state=JourneyState(journey.current_state),
    ).model_dump(mode="json")

    published_evt = await persist_realtime_event(
        db,
        hospital_id=hospital_id,
        branch_id=branch_id,
        event_type=RealtimeEventType.APPOINTMENT_BOOKED,
        payload={
            "appointment_id": str(appt.id),
            "call_id": str(payload.call_id),
            "booking_reference": appt.booking_reference,
            "doctor_id": str(doc.id),
            "department_id": str(dept.id),
            "slot_id": str(slot.id),
        },
    )

    IdempotencyService.store(
        db,
        hospital_id=hospital_id,
        endpoint_key="POST:/appointments",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=status.HTTP_201_CREATED,
        response_body=resp_dict,
    )
    appt_id = appt.id
    appt_patient_id = appt.patient_id
    appt_journey_id = appt.journey_id
    booking_ref = appt.booking_reference
    doctor_name = doc.full_name
    dept_name = dept.name
    slot_time_iso = slot.start_time.isoformat()

    await db.commit()
    default_event_broker.fan_out(published_evt)
    await trigger_appointment_notification(
        db,
        hospital_id=hospital_id,
        patient_id=appt_patient_id,
        appointment_id=appt_id,
        call_id=payload.call_id,
        journey_id=appt_journey_id,
        template_code=NotificationTemplateCode.APPOINTMENT_CONFIRMED,
        template_variables={
            "booking_reference": booking_ref,
            "doctor_name": doctor_name,
            "department_name": dept_name,
            "slot_time": slot_time_iso,
        },
        trigger_event="APPOINTMENT_BOOKED",
        settings=notification_settings or get_settings(),
    )
    return status.HTTP_201_CREATED, resp_dict


async def reschedule_appointment(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    appointment_id: UUID,
    payload: RescheduleAppointmentRequest,
    idempotency_key: str,
    verified_ctx: VerifiedPatientContext,
    actor_id: str,
) -> tuple[int, dict]:
    """Atomically claim new slot, release previous slot, update booking, and audit."""
    endpoint_key = f"POST:/appointments/{appointment_id}/reschedule"
    req_hash = compute_request_hash(payload.model_dump(mode="json"))
    existing = await IdempotencyService.get_existing(
        db,
        hospital_id=hospital_id,
        endpoint_key=endpoint_key,
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )
    if existing:
        return existing

    if not payload.explicit_confirmation:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "CONFIRMATION_REQUIRED",
            "Appointment rescheduling requires explicit_confirmation: true.",
        )

    appt_stmt = select(Appointment).where(
        Appointment.id == appointment_id,
        Appointment.hospital_id == hospital_id,
    )
    if db.get_bind().dialect.name == "postgresql":
        appt_stmt = appt_stmt.with_for_update()
    appt = (await db.execute(appt_stmt)).scalar_one_or_none()
    if appt is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Appointment not found.")

    if not verified_ctx.is_supervisor:
        if verified_ctx.patient_id != appt.patient_id:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "PATIENT_NOT_VERIFIED",
                "Verification token does not match the appointment owner.",
            )
        if verified_ctx.call_id != payload.call_id:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "PATIENT_NOT_VERIFIED",
                "Verification token is not bound to the active call_id.",
            )

    if appt.status not in _ACTIVE_APPOINTMENT_STATUSES:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "APPOINTMENT_NOT_RESCHEDULABLE",
            f"Cannot reschedule an appointment in status '{appt.status}'.",
        )

    if appt.slot_id == payload.new_slot_id:
        raise AppError(
            status.HTTP_400_BAD_REQUEST,
            "BAD_REQUEST",
            "new_slot_id must differ from the current slot_id.",
        )

    old_slot_id = appt.slot_id
    new_slot, doc, dept = await _lock_and_claim_slot(
        db,
        hospital_id=hospital_id,
        branch_id=appt.branch_id,
        slot_id=payload.new_slot_id,
        consultation_type=ConsultationType(appt.consultation_type),
    )

    # Release old slot inside the same transaction
    await db.execute(
        update(AppointmentSlot)
        .where(AppointmentSlot.id == old_slot_id, AppointmentSlot.hospital_id == hospital_id)
        .values(is_available=True, version=AppointmentSlot.version + 1, updated_at=utcnow())
    )

    appt.slot_id = new_slot.id
    appt.branch_id = new_slot.branch_id
    appt.doctor_id = doc.id
    appt.department_id = dept.id
    appt.consultation_type = new_slot.consultation_type
    appt.status = AppointmentStatus.RESCHEDULED.value
    appt.confirmed_at = utcnow()
    appt.journey_id = payload.journey_id

    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise AppError(
            status.HTTP_409_CONFLICT,
            "SLOT_UNAVAILABLE",
            "The new appointment slot is no longer available.",
        ) from exc

    journey = (
        await db.execute(
            select(PatientJourney).where(
                PatientJourney.id == payload.journey_id,
                PatientJourney.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if journey is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient journey not found.")

    if journey.current_state in {
        JourneyState.VERIFIED.value,
        JourneyState.INTAKE_COMPLETED.value,
        JourneyState.FOLLOW_UP.value,
    }:
        journey = await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=payload.call_id,
            target_state=JourneyState.APPOINTMENT_SELECTION,
            actor_type=ActorType.SYSTEM,
            actor_id=actor_id,
            reason="Rescheduling slot selected",
        )
    if journey.current_state == JourneyState.APPOINTMENT_SELECTION.value:
        journey = await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=payload.call_id,
            target_state=JourneyState.APPOINTMENT_CONFIRMED,
            actor_type=ActorType.VOICE_AGENT,
            actor_id=actor_id,
            reason=f"Rescheduled booking {appt.booking_reference}",
            internal_appointment_grant=True,
        )

    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=payload.call_id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="APPOINTMENT_RESCHEDULED",
        resource_type="appointment",
        resource_id=str(appt.id),
        metadata={
            "old_slot_id": str(old_slot_id),
            "new_slot_id": str(new_slot.id),
            "reason": payload.reason,
        },
    )

    resp_dict = _to_appointment_response(
        appt,
        doctor=doc,
        department=dept,
        slot=new_slot,
        journey_state=JourneyState(journey.current_state),
    ).model_dump(mode="json")

    published_evt = await persist_realtime_event(
        db,
        hospital_id=hospital_id,
        branch_id=appt.branch_id,
        event_type=RealtimeEventType.APPOINTMENT_RESCHEDULED,
        payload={
            "appointment_id": str(appt.id),
            "call_id": str(payload.call_id),
            "booking_reference": appt.booking_reference,
            "old_slot_id": str(old_slot_id),
            "new_slot_id": str(new_slot.id),
        },
    )

    IdempotencyService.store(
        db,
        hospital_id=hospital_id,
        endpoint_key=endpoint_key,
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=status.HTTP_200_OK,
        response_body=resp_dict,
    )
    appt_id = appt.id
    appt_patient_id = appt.patient_id
    appt_journey_id = appt.journey_id
    booking_ref = appt.booking_reference
    doctor_name = doc.full_name
    dept_name = dept.name
    new_slot_time_iso = new_slot.start_time.isoformat()

    await db.commit()
    default_event_broker.fan_out(published_evt)
    await trigger_appointment_notification(
        db,
        hospital_id=hospital_id,
        patient_id=appt_patient_id,
        appointment_id=appt_id,
        call_id=payload.call_id,
        journey_id=appt_journey_id,
        template_code=NotificationTemplateCode.APPOINTMENT_RESCHEDULED,
        template_variables={
            "booking_reference": booking_ref,
            "doctor_name": doctor_name,
            "department_name": dept_name,
            "slot_time": new_slot_time_iso,
        },
        trigger_event="APPOINTMENT_RESCHEDULED",
        settings=get_settings(),
    )
    return status.HTTP_200_OK, resp_dict


async def cancel_appointment(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    appointment_id: UUID,
    payload: CancelAppointmentRequest,
    idempotency_key: str,
    verified_ctx: VerifiedPatientContext,
    actor_id: str,
) -> tuple[int, dict]:
    """Explicitly cancel an active appointment, release its slot, and record audit log."""
    endpoint_key = f"POST:/appointments/{appointment_id}/cancel"
    req_hash = compute_request_hash(payload.model_dump(mode="json"))
    existing = await IdempotencyService.get_existing(
        db,
        hospital_id=hospital_id,
        endpoint_key=endpoint_key,
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )
    if existing:
        return existing

    if not payload.explicit_confirmation:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "CONFIRMATION_REQUIRED",
            "Appointment cancellation requires explicit_confirmation: true.",
        )

    appt_stmt = select(Appointment).where(
        Appointment.id == appointment_id,
        Appointment.hospital_id == hospital_id,
    )
    if db.get_bind().dialect.name == "postgresql":
        appt_stmt = appt_stmt.with_for_update()
    appt = (await db.execute(appt_stmt)).scalar_one_or_none()
    if appt is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Appointment not found.")

    if not verified_ctx.is_supervisor:
        if verified_ctx.patient_id != appt.patient_id:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "PATIENT_NOT_VERIFIED",
                "Verification token does not match the appointment owner.",
            )
        if verified_ctx.call_id != payload.call_id:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "PATIENT_NOT_VERIFIED",
                "Verification token is not bound to the active call_id.",
            )

    if appt.status == AppointmentStatus.CANCELLED.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "APPOINTMENT_ALREADY_CANCELLED",
            "Appointment has already been cancelled.",
        )
    if appt.status == AppointmentStatus.COMPLETED.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "APPOINTMENT_ALREADY_COMPLETED",
            "Completed appointments cannot be cancelled.",
        )

    appt.status = AppointmentStatus.CANCELLED.value
    appt.cancelled_reason = payload.reason

    await db.execute(
        update(AppointmentSlot)
        .where(AppointmentSlot.id == appt.slot_id, AppointmentSlot.hospital_id == hospital_id)
        .values(is_available=True, version=AppointmentSlot.version + 1, updated_at=utcnow())
    )

    doc = (await db.execute(select(Doctor).where(Doctor.id == appt.doctor_id))).scalar_one()
    dept = (await db.execute(select(Department).where(Department.id == appt.department_id))).scalar_one()
    slot = (await db.execute(select(AppointmentSlot).where(AppointmentSlot.id == appt.slot_id))).scalar_one()
    journey = (
        await db.execute(
            select(PatientJourney).where(
                PatientJourney.id == payload.journey_id,
                PatientJourney.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if journey is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient journey not found.")

    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=payload.call_id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="APPOINTMENT_CANCELLED",
        resource_type="appointment",
        resource_id=str(appt.id),
        metadata={"slot_id": str(appt.slot_id), "reason": payload.reason},
    )

    resp_dict = _to_appointment_response(
        appt,
        doctor=doc,
        department=dept,
        slot=slot,
        journey_state=JourneyState(journey.current_state),
    ).model_dump(mode="json")

    published_evt = await persist_realtime_event(
        db,
        hospital_id=hospital_id,
        branch_id=appt.branch_id,
        event_type=RealtimeEventType.APPOINTMENT_CANCELLED,
        payload={
            "appointment_id": str(appt.id),
            "call_id": str(payload.call_id),
            "booking_reference": appt.booking_reference,
            "slot_id": str(appt.slot_id),
        },
    )

    IdempotencyService.store(
        db,
        hospital_id=hospital_id,
        endpoint_key=endpoint_key,
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=status.HTTP_200_OK,
        response_body=resp_dict,
    )
    appt_id = appt.id
    appt_patient_id = appt.patient_id
    appt_journey_id = appt.journey_id
    booking_ref = appt.booking_reference
    doctor_name = doc.full_name
    dept_name = dept.name
    slot_time_iso = slot.start_time.isoformat()

    await db.commit()
    default_event_broker.fan_out(published_evt)
    await trigger_appointment_notification(
        db,
        hospital_id=hospital_id,
        patient_id=appt_patient_id,
        appointment_id=appt_id,
        call_id=payload.call_id,
        journey_id=appt_journey_id,
        template_code=NotificationTemplateCode.APPOINTMENT_CANCELLED,
        template_variables={
            "booking_reference": booking_ref,
            "doctor_name": doctor_name,
            "department_name": dept_name,
            "slot_time": slot_time_iso,
        },
        trigger_event="APPOINTMENT_CANCELLED",
        settings=get_settings(),
    )
    return status.HTTP_200_OK, resp_dict
