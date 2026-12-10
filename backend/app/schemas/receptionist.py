"""Local browser receptionist request/response contracts."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StrictBool, model_validator

from app.common.enums import AppointmentStatus, ConsultationType, Gender
from app.schemas.appointments import SlotSummary


class ReceptionSessionStartRequest(BaseModel):
    hospital_id: UUID
    branch_id: UUID
    language: str = Field(default="en", min_length=2, max_length=16)


class ReceptionSessionStartResponse(BaseModel):
    session_id: UUID
    session_token: str
    call_id: UUID
    journey_id: UUID
    expires_at: datetime
    greeting: str
    language: str = "en"


class ReceptionLanguageUpdateRequest(BaseModel):
    language: Literal["en", "hi", "kn", "hinglish", "kanglish"]


class ReceptionLanguageUpdateResponse(BaseModel):
    session_language: Literal["en", "hi", "kn"]
    call_language: Literal["en", "hi", "kn", "hinglish", "kanglish"]
    text_to_speech: Literal["available", "unavailable"]
    tts_available: bool
    message: str


class ReceptionProviderStatus(BaseModel):
    ollama: Literal["available", "unavailable"]
    llm_model: str
    speech_to_text: Literal["available", "unavailable"]
    speech_to_text_model: str
    text_to_speech: Literal["available", "unavailable"]
    text_to_speech_provider: str
    active_language: str = "en"
    tts_languages: dict[str, Literal["available", "unavailable"]] = Field(default_factory=dict)
    fallback: str


class ReceptionTurnRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    language: str | None = Field(default=None, min_length=2, max_length=16)


class ReceptionTurnResponse(BaseModel):
    intent: Literal[
        "BOOK_APPOINTMENT",
        "LIST_APPOINTMENTS",
        "RESCHEDULE_APPOINTMENT",
        "CANCEL_APPOINTMENT",
        "HUMAN_HELP",
        "GREETING",
        "GENERAL",
    ]
    patient_type: Literal["NEW", "RETURNING", "UNKNOWN"]
    department: str | None = None
    preferred_date: date | None = None
    assistant_reply: str
    llm_mode: Literal["LOCAL_OLLAMA", "RULE_BASED_FALLBACK"]
    availability_slots: list[SlotSummary] = Field(default_factory=list)
    escalated: bool = False
    escalation_id: UUID | None = None
    session_language: str = "en"
    detected_language: str | None = None


class PatientLookupRequest(BaseModel):
    phone_number: str | None = Field(default=None, min_length=6, max_length=32)
    mrn: str | None = Field(default=None, min_length=3, max_length=64)
    email: EmailStr | None = None

    @model_validator(mode="after")
    def require_one_lookup_key(self):
        if sum(value is not None for value in (self.phone_number, self.mrn, self.email)) != 1:
            raise ValueError("Provide exactly one patient lookup value.")
        return self


class PatientLookupResult(BaseModel):
    match_found: bool
    masked_contact_hint: str | None = None
    available_methods: list[str] = Field(default_factory=list)


class StartVerificationRequest(BaseModel):
    method: Literal["SMS_OTP", "EMAIL_OTP", "WHATSAPP_OTP"] = "SMS_OTP"


class StartVerificationResponse(BaseModel):
    verification_id: UUID
    masked_destination: str | None = None
    expires_at: datetime
    delivery_mode: Literal["LOCAL_DEMO_INBOX"]
    message: str


class DemoVerificationCodeResponse(BaseModel):
    code: str
    delivery_mode: Literal["LOCAL_DEMO_INBOX"]
    warning: str


class VerifyPatientRequest(BaseModel):
    otp_code: str = Field(..., min_length=4, max_length=8)


class VerifiedPatientAppointmentSummary(BaseModel):
    booking_reference: str
    doctor_name: str
    department_name: str
    start_time: datetime
    status: AppointmentStatus


class PatientVerifiedResponse(BaseModel):
    verified: bool
    display_name: str
    message: str
    appointments: list[VerifiedPatientAppointmentSummary] = Field(default_factory=list)


class RegisterNewPatientRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=160)
    date_of_birth: date
    gender: Gender
    phone_number: str = Field(..., min_length=6, max_length=32)
    email: EmailStr | None = None
    preferred_language: str = Field(default="en", max_length=16)
    consent_recorded: StrictBool
    explicit_confirmation: StrictBool


class RegisterNewPatientResponse(BaseModel):
    registered: bool
    display_name: str
    message: str


class BookReceptionAppointmentRequest(BaseModel):
    slot_id: UUID
    consultation_type: ConsultationType
    visit_reason: str | None = Field(default=None, max_length=500)
    explicit_confirmation: StrictBool = False


class LocalNotificationStatus(BaseModel):
    template_code: str
    status: str
    channel: str
    message: str


class BookReceptionAppointmentResponse(BaseModel):
    appointment_id: UUID
    booking_reference: str
    doctor_name: str
    department_name: str
    start_time: datetime
    status: str
    preparation_instructions: list[str]
    notifications: list[LocalNotificationStatus]


class SpeechTranscriptionResponse(BaseModel):
    text: str
    language: str | None = None
    provider: Literal["faster-whisper"]
    is_local: Literal[True] = True


class SpeechSynthesisRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    language: str = Field(default="en", min_length=2, max_length=16)


class HumanAssistanceResponse(BaseModel):
    escalated: bool
    escalation_id: UUID
    status: Literal["OPEN"]
    message: str
