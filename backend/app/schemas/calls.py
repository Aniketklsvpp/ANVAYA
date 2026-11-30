"""Call session schemas matching contracts/openapi.yaml."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.common.enums import CallChannel, CallStatus, EndCallReason, JourneyState


class StartCallRequest(BaseModel):
    external_call_sid: str = Field(..., min_length=1, max_length=128)
    channel: CallChannel
    caller_number: str | None = Field(default=None, max_length=32)
    dialed_number: str | None = Field(default=None, max_length=32)
    language: str = Field(default="en", max_length=16)


class CallSessionResponse(BaseModel):
    call_id: UUID
    hospital_id: UUID
    branch_id: UUID | None = None
    external_call_sid: str
    status: CallStatus
    journey_id: UUID
    journey_state: JourneyState
    is_patient_verified: bool
    verified_patient_id: UUID | None = None
    language: str
    started_at: datetime
    ended_at: datetime | None = None


class EndCallRequest(BaseModel):
    end_reason: EndCallReason
    duration_seconds: int | None = Field(default=None, ge=0)
    summary_note: str | None = Field(default=None, max_length=1000)
