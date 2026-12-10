"""Normalized internal HIS/EMR data models and exception hierarchy."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime


class HISAdapterError(RuntimeError):
    """Base error raised by HIS/EMR adapters (mapped cleanly to HTTP error codes)."""

    def __init__(self, code: str, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class HISUnavailableError(HISAdapterError):
    def __init__(self, message: str = "Hospital HIS/EMR system is temporarily unavailable.") -> None:
        super().__init__("HIS_UNAVAILABLE", message, status_code=503)


class HISConflictError(HISAdapterError):
    def __init__(self, code: str = "SLOT_UNAVAILABLE", message: str = "HIS conflict.") -> None:
        super().__init__(code, message, status_code=409)


class HISNotFoundError(HISAdapterError):
    def __init__(self, message: str = "Record not found in HIS/EMR.") -> None:
        super().__init__("RESOURCE_NOT_FOUND", message, status_code=404)


class HISUnauthorizedError(HISAdapterError):
    def __init__(self, message: str = "HIS/EMR authentication failed.") -> None:
        super().__init__("HIS_UNAUTHORIZED", message, status_code=502)


@dataclass(frozen=True)
class HISPatient:
    external_id: str
    mrn: str
    full_name: str
    date_of_birth: date
    gender: str
    phone_number: str
    email: str | None = None
    preferred_language: str = "en"


@dataclass(frozen=True)
class HISSpecialty:
    external_id: str
    code: str
    name: str
    description: str | None = None


@dataclass(frozen=True)
class HISDoctor:
    external_id: str
    full_name: str
    specialty_code: str
    specialty_name: str
    languages: tuple[str, ...] = ("en",)
    accepting_new_patients: bool = True


@dataclass(frozen=True)
class HISSlot:
    slot_id: str
    doctor_id: str
    doctor_name: str
    specialty_name: str
    start_time: datetime
    end_time: datetime
    consultation_type: str
    available: bool
    branch_id: str | None = None


@dataclass(frozen=True)
class HISAppointment:
    appointment_id: str
    booking_reference: str
    patient_id: str
    doctor_id: str
    slot_id: str
    status: str
    start_time: datetime
    end_time: datetime
    consultation_type: str
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class HISProviderHealth:
    provider_mode: str
    configured: bool
    operational: bool
    fhir_base_url_configured: bool
    detail: str
