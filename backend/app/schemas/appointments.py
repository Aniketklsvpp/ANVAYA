"""Discovery and appointment schemas matching contracts/openapi.yaml."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.common.enums import AppointmentStatus, ConsultationType, JourneyState


class DepartmentSummary(BaseModel):
    department_id: UUID
    hospital_id: UUID
    branch_id: UUID | None = None
    name: str
    code: str
    description: str = ""
    floor_location: str = ""


class DepartmentListResponse(BaseModel):
    hospital_id: UUID
    departments: list[DepartmentSummary]


class DoctorSummary(BaseModel):
    doctor_id: UUID
    hospital_id: UUID
    branch_id: UUID
    full_name: str
    department_id: UUID
    department_name: str
    specialty: str = ""
    qualifications: str = ""
    languages: list[str]
    consultation_fee: float
    currency: str
    accepting_new_patients: bool


class DoctorListResponse(BaseModel):
    hospital_id: UUID
    doctors: list[DoctorSummary]


class SlotSummary(BaseModel):
    slot_id: UUID
    doctor_id: UUID
    doctor_name: str
    department_id: UUID
    branch_id: UUID
    start_time: datetime
    end_time: datetime
    local_date: date
    local_start_time: str
    consultation_type: ConsultationType
    available: bool


class AvailabilityResponse(BaseModel):
    hospital_id: UUID
    branch_id: UUID
    timezone: str
    slots: list[SlotSummary]


class BookAppointmentRequest(BaseModel):
    call_id: UUID
    journey_id: UUID
    patient_id: UUID
    slot_id: UUID
    consultation_type: ConsultationType
    visit_reason: str | None = Field(default=None, max_length=500)
    explicit_confirmation: bool
    confirmation_timestamp: datetime | None = None


class RescheduleAppointmentRequest(BaseModel):
    call_id: UUID
    journey_id: UUID
    new_slot_id: UUID
    reason: str | None = Field(default=None, max_length=500)
    explicit_confirmation: bool


class CancelAppointmentRequest(BaseModel):
    call_id: UUID
    journey_id: UUID
    explicit_confirmation: bool
    reason: str = Field(..., min_length=2, max_length=500)


class AppointmentResponse(BaseModel):
    appointment_id: UUID
    booking_reference: str
    hospital_id: UUID
    branch_id: UUID
    patient_id: UUID
    doctor_id: UUID
    doctor_name: str
    department_name: str
    slot_id: UUID
    start_time: datetime
    end_time: datetime
    consultation_type: ConsultationType
    status: AppointmentStatus
    preparation_required: bool
    preparation_instructions: list[str]
    journey_state: JourneyState


class AppointmentListResponse(BaseModel):
    hospital_id: UUID
    patient_id: UUID
    appointments: list[AppointmentResponse]
