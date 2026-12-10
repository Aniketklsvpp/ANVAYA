"""Provider-neutral HIS/EMR integration port covering patient, schedule, and booking workflows."""

from __future__ import annotations

from datetime import date
from typing import Any, Protocol
from uuid import UUID

from app.his.models import (
    HISAppointment,
    HISDoctor,
    HISPatient,
    HISProviderHealth,
    HISSlot,
    HISSpecialty,
)


class HISAdapterPort(Protocol):
    """Port implemented by LocalDatabaseHISAdapter, FhirR4HISAdapter, and custom HIS adapters."""

    adapter_name: str

    async def health_check(self) -> HISProviderHealth: ...

    async def lookup_patient(
        self,
        *,
        hospital_id: UUID,
        phone_number: str | None = None,
        mrn: str | None = None,
    ) -> HISPatient | None: ...

    async def register_patient(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        patient: HISPatient,
    ) -> HISPatient: ...

    async def update_demographics(
        self,
        *,
        hospital_id: UUID,
        external_patient_id: str,
        phone_number: str | None = None,
        email: str | None = None,
        preferred_language: str | None = None,
    ) -> HISPatient: ...

    async def verify_patient_status(
        self,
        *,
        hospital_id: UUID,
        external_patient_id: str,
    ) -> bool: ...

    async def list_specialties(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
    ) -> list[HISSpecialty]: ...

    async def list_doctors(
        self,
        *,
        hospital_id: UUID,
        specialty_code: str | None = None,
    ) -> list[HISDoctor]: ...

    async def get_availability(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        date_from: date,
        date_to: date,
        doctor_id: str | None = None,
    ) -> list[HISSlot]: ...

    async def get_appointments(
        self,
        *,
        hospital_id: UUID,
        patient_id: str,
    ) -> list[HISAppointment]: ...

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
    ) -> HISAppointment: ...

    async def cancel_appointment(
        self,
        *,
        hospital_id: UUID,
        appointment_id: str,
        reason: str | None = None,
    ) -> HISAppointment: ...

    async def reschedule_appointment(
        self,
        *,
        hospital_id: UUID,
        appointment_id: str,
        new_slot_id: str,
        reason: str | None = None,
    ) -> HISAppointment: ...

    async def get_appointment_status(
        self,
        *,
        hospital_id: UUID,
        appointment_id: str,
    ) -> HISAppointment: ...

    async def sync_journey_checkpoint(
        self,
        *,
        hospital_id: UUID,
        journey_id: UUID,
        patient_id: UUID | None,
        journey_state: str,
        metadata: dict[str, Any] | None = None,
    ) -> bool: ...
