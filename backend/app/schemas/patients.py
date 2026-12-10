"""Patient lookup, verification, and registration schemas matching contracts/openapi.yaml."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.common.enums import (
    CommunicationConsentSource,
    Gender,
    JourneyState,
    NotificationChannel,
    VerificationMethod,
)


class PatientLookupRequest(BaseModel):
    call_id: UUID
    phone_number: str | None = Field(default=None, max_length=32)
    mrn: str | None = Field(default=None, max_length=64)
    email: EmailStr | None = None


class PatientLookupResponse(BaseModel):
    match_found: bool
    candidate_ref: str | None = None
    masked_contact_hint: str | None = None
    available_methods: list[VerificationMethod]


class StartVerificationRequest(BaseModel):
    call_id: UUID
    candidate_ref: str = Field(..., min_length=1, max_length=512)
    method: VerificationMethod


class StartVerificationResponse(BaseModel):
    verification_id: UUID
    method: VerificationMethod
    status: Literal["CHALLENGE_SENT", "AWAITING_INPUT"]
    masked_destination: str | None = None
    expires_at: datetime
    attempts_remaining: int


class VerifyChallengeRequest(BaseModel):
    call_id: UUID
    verification_id: UUID
    otp_code: str = Field(..., min_length=4, max_length=8)


class VerifyChallengeResponse(BaseModel):
    verified: bool
    patient_id: UUID
    journey_id: UUID
    journey_state: JourneyState
    resumed_existing_journey: bool = False
    verification_token: str
    expires_at: datetime


class PatientProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    patient_id: UUID
    hospital_id: UUID
    mrn: str
    full_name: str
    date_of_birth: date
    gender: Gender
    phone_number: str
    email: EmailStr | None = None
    preferred_language: str


class RegisterPatientRequest(BaseModel):
    call_id: UUID
    full_name: str = Field(..., min_length=2, max_length=160)
    date_of_birth: date
    gender: Gender
    phone_number: str = Field(..., min_length=6, max_length=32)
    email: EmailStr | None = None
    preferred_language: str = Field(default="en", max_length=16)
    consent_recorded: bool
    consent_source: CommunicationConsentSource = CommunicationConsentSource.PATIENT_REGISTRATION
    preferred_channel: NotificationChannel | None = None
    sms_opt_in: bool = True
    whatsapp_opt_in: bool = False
    email_opt_in: bool = False
    is_provisional: bool = False


class RegisterPatientResponse(BaseModel):
    patient: PatientProfile
    journey_id: UUID
    journey_state: JourneyState
    verification_token: str


class CommunicationPreferencesResponse(BaseModel):
    patient_id: UUID
    hospital_id: UUID
    consent_recorded: bool
    consent_source: str | None = None
    consent_recorded_at: datetime | None = None
    preferred_channel: NotificationChannel | None = None
    sms_opt_in: bool
    whatsapp_opt_in: bool
    email_opt_in: bool
    opted_out_at: datetime | None = None


class UpdateCommunicationPreferencesRequest(BaseModel):
    preferred_channel: NotificationChannel | None = None
    sms_opt_in: bool | None = None
    whatsapp_opt_in: bool | None = None
    email_opt_in: bool | None = None
    consent_recorded: bool | None = None
    consent_source: CommunicationConsentSource = CommunicationConsentSource.SUPERVISOR_UPDATE
    opt_out_all: bool = False
