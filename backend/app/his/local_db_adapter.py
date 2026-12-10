"""Local authoritative PostgreSQL/SQLAlchemy implementation of HISAdapterPort."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.his.models import (
    HISAppointment,
    HISConflictError,
    HISDoctor,
    HISNotFoundError,
    HISPatient,
    HISProviderHealth,
    HISSlot,
    HISSpecialty,
)
from app.models.appointment import (
    Appointment,
    AppointmentSlot,
    Department,
    Doctor,
    DoctorDepartment,
)
from app.models.journey import PatientJourney
from app.models.patient import Patient


class LocalDatabaseHISAdapter:
    """Wraps ANVAYA's authoritative PostgreSQL models behind HISAdapterPort."""

    adapter_name = "local_db"

    def __init__(self, db: AsyncSession, *, mode_label: str = "mock_his") -> None:
        self._db = db
        self._mode_label = mode_label

    async def health_check(self) -> HISProviderHealth:
        return HISProviderHealth(
            provider_mode=self._mode_label,
            configured=True,
            operational=True,
            fhir_base_url_configured=False,
            detail="Using authoritative local PostgreSQL HIS/EMR simulation records.",
        )

    async def lookup_patient(
        self,
        *,
        hospital_id: UUID,
        phone_number: str | None = None,
        mrn: str | None = None,
    ) -> HISPatient | None:
        stmt = select(Patient).where(Patient.hospital_id == hospital_id)
        if phone_number:
            stmt = stmt.where(Patient.phone_number == phone_number.strip())
        elif mrn:
            stmt = stmt.where(Patient.mrn == mrn.strip())
        else:
            return None
        p = (await self._db.execute(stmt)).scalar_one_or_none()
        if p is None:
            return None
        return HISPatient(
            external_id=str(p.id),
            mrn=p.mrn,
            full_name=p.full_name,
            date_of_birth=p.date_of_birth,
            gender=p.gender,
            phone_number=p.phone_number,
            email=p.email,
            preferred_language=p.preferred_language,
        )

    async def register_patient(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        patient: HISPatient,
    ) -> HISPatient:
        existing = await self.lookup_patient(hospital_id=hospital_id, mrn=patient.mrn)
        if existing is not None:
            raise HISConflictError("PATIENT_ALREADY_EXISTS", "Patient MRN already registered.")
        rec = Patient(
            hospital_id=hospital_id,
            home_branch_id=branch_id,
            mrn=patient.mrn,
            full_name=patient.full_name,
            date_of_birth=patient.date_of_birth,
            gender=patient.gender,
            phone_number=patient.phone_number,
            email=patient.email,
            preferred_language=patient.preferred_language,
        )
        self._db.add(rec)
        await self._db.flush()
        return HISPatient(
            external_id=str(rec.id),
            mrn=rec.mrn,
            full_name=rec.full_name,
            date_of_birth=rec.date_of_birth,
            gender=rec.gender,
            phone_number=rec.phone_number,
            email=rec.email,
            preferred_language=rec.preferred_language,
        )

    async def update_demographics(
        self,
        *,
        hospital_id: UUID,
        external_patient_id: str,
        phone_number: str | None = None,
        email: str | None = None,
        preferred_language: str | None = None,
    ) -> HISPatient:
        rec = (
            await self._db.execute(
                select(Patient).where(
                    Patient.id == UUID(external_patient_id),
                    Patient.hospital_id == hospital_id,
                )
            )
        ).scalar_one_or_none()
        if rec is None:
            raise HISNotFoundError("Patient not found.")
        if phone_number:
            rec.phone_number = phone_number.strip()
        if email is not None:
            rec.email = email.strip().lower()
        if preferred_language:
            rec.preferred_language = preferred_language.strip().lower()
        await self._db.flush()
        return HISPatient(
            external_id=str(rec.id),
            mrn=rec.mrn,
            full_name=rec.full_name,
            date_of_birth=rec.date_of_birth,
            gender=rec.gender,
            phone_number=rec.phone_number,
            email=rec.email,
            preferred_language=rec.preferred_language,
        )

    async def verify_patient_status(
        self,
        *,
        hospital_id: UUID,
        external_patient_id: str,
    ) -> bool:
        rec = (
            await self._db.execute(
                select(Patient.id).where(
                    Patient.id == UUID(external_patient_id),
                    Patient.hospital_id == hospital_id,
                )
            )
        ).scalar_one_or_none()
        return rec is not None

    async def list_specialties(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
    ) -> list[HISSpecialty]:
        stmt = select(Department).where(Department.hospital_id == hospital_id)
        if branch_id is not None:
            stmt = stmt.where(or_(Department.branch_id == branch_id, Department.branch_id.is_(None)))
        rows = (await self._db.execute(stmt)).scalars().all()
        return [
            HISSpecialty(
                external_id=str(d.id),
                code=d.code,
                name=d.name,
                description=d.description,
            )
            for d in rows
        ]

    async def list_doctors(
        self,
        *,
        hospital_id: UUID,
        specialty_code: str | None = None,
    ) -> list[HISDoctor]:
        stmt = (
            select(Doctor, Department)
            .join(DoctorDepartment, Doctor.id == DoctorDepartment.doctor_id)
            .join(Department, DoctorDepartment.department_id == Department.id)
            .where(Doctor.hospital_id == hospital_id)
        )
        if specialty_code:
            stmt = stmt.where(Department.code == specialty_code.upper())
        rows = (await self._db.execute(stmt)).all()
        return [
            HISDoctor(
                external_id=str(doc.id),
                full_name=doc.full_name,
                specialty_code=dept.code,
                specialty_name=dept.name,
                languages=tuple(doc.languages or ["en"]),
                accepting_new_patients=doc.accepting_new_patients,
            )
            for doc, dept in rows
        ]

    async def get_availability(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        date_from: date,
        date_to: date,
        doctor_id: str | None = None,
    ) -> list[HISSlot]:
        stmt = (
            select(AppointmentSlot, Doctor, Department)
            .join(Doctor, AppointmentSlot.doctor_id == Doctor.id)
            .join(Department, AppointmentSlot.department_id == Department.id)
            .where(
                AppointmentSlot.hospital_id == hospital_id,
                AppointmentSlot.local_date >= date_from,
                AppointmentSlot.local_date <= date_to,
                AppointmentSlot.is_available.is_(True),
            )
        )
        if branch_id is not None:
            stmt = stmt.where(AppointmentSlot.branch_id == branch_id)
        if doctor_id:
            stmt = stmt.where(AppointmentSlot.doctor_id == UUID(doctor_id))
        rows = (await self._db.execute(stmt.order_by(AppointmentSlot.start_time.asc()))).all()
        return [
            HISSlot(
                slot_id=str(slot.id),
                doctor_id=str(doc.id),
                doctor_name=doc.full_name,
                specialty_name=dept.name,
                start_time=slot.start_time,
                end_time=slot.end_time,
                consultation_type=slot.consultation_type,
                available=slot.is_available,
                branch_id=str(slot.branch_id),
            )
            for slot, doc, dept in rows
        ]

    async def get_appointments(
        self,
        *,
        hospital_id: UUID,
        patient_id: str,
    ) -> list[HISAppointment]:
        rows = (
            await self._db.execute(
                select(Appointment, AppointmentSlot)
                .join(AppointmentSlot, Appointment.slot_id == AppointmentSlot.id)
                .where(
                    Appointment.hospital_id == hospital_id,
                    Appointment.patient_id == UUID(patient_id),
                )
            )
        ).all()
        return [
            HISAppointment(
                appointment_id=str(a.id),
                booking_reference=a.booking_reference,
                patient_id=str(a.patient_id),
                doctor_id=str(a.doctor_id),
                slot_id=str(a.slot_id),
                status=a.status,
                start_time=s.start_time,
                end_time=s.end_time,
                consultation_type=a.consultation_type,
            )
            for a, s in rows
        ]

    async def book_appointment(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        patient_id: str,
        slot_id: str,
        consultation_type: str,
        visit_reason: str | None = None,
        idempotency_key: str | None = None,
    ) -> HISAppointment:
        raise NotImplementedError("Use app.appointments.service.book_appointment for ACID PostgreSQL commits.")

    async def cancel_appointment(
        self,
        *,
        hospital_id: UUID,
        appointment_id: str,
        reason: str | None = None,
    ) -> HISAppointment:
        raise NotImplementedError("Use app.appointments.service.cancel_appointment for ACID PostgreSQL commits.")

    async def reschedule_appointment(
        self,
        *,
        hospital_id: UUID,
        appointment_id: str,
        new_slot_id: str,
        reason: str | None = None,
    ) -> HISAppointment:
        raise NotImplementedError("Use app.appointments.service.reschedule_appointment for ACID PostgreSQL commits.")

    async def get_appointment_status(
        self,
        *,
        hospital_id: UUID,
        appointment_id: str,
    ) -> HISAppointment:
        row = (
            await self._db.execute(
                select(Appointment, AppointmentSlot)
                .join(AppointmentSlot, Appointment.slot_id == AppointmentSlot.id)
                .where(
                    Appointment.id == UUID(appointment_id),
                    Appointment.hospital_id == hospital_id,
                )
            )
        ).first()
        if row is None:
            raise HISNotFoundError("Appointment not found.")
        a, s = row
        return HISAppointment(
            appointment_id=str(a.id),
            booking_reference=a.booking_reference,
            patient_id=str(a.patient_id),
            doctor_id=str(a.doctor_id),
            slot_id=str(a.slot_id),
            status=a.status,
            start_time=s.start_time,
            end_time=s.end_time,
            consultation_type=a.consultation_type,
        )

    async def sync_journey_checkpoint(
        self,
        *,
        hospital_id: UUID,
        journey_id: UUID,
        patient_id: UUID | None,
        journey_state: str,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        j = (
            await self._db.execute(
                select(PatientJourney).where(
                    PatientJourney.id == journey_id,
                    PatientJourney.hospital_id == hospital_id,
                )
            )
        ).scalar_one_or_none()
        if j is None:
            return False
        j.checkpoint = {
            **(j.checkpoint or {}),
            "his_last_synced_state": journey_state,
            "his_synced_at": datetime.now(UTC).isoformat(),
            **(metadata or {}),
        }
        await self._db.flush()
        return True
