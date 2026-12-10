"""Escalation schemas matching contracts/openapi.yaml."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.common.enums import (
    EscalationAction,
    EscalationReasonCode,
    EscalationStatus,
    SafetyRiskLevel,
    TransferDestinationType,
    TransferState,
)


class CreateEscalationRequest(BaseModel):
    call_id: UUID
    journey_id: UUID
    patient_id: UUID | None = None
    is_patient_verified: bool
    reason_code: EscalationReasonCode
    severity: SafetyRiskLevel
    safety_evaluation_id: UUID | None = None
    summary: str = Field(..., min_length=5, max_length=2000)
    transcript_excerpt: str | None = Field(default=None, max_length=4000)
    recommended_next_action: str = Field(..., max_length=500)
    language: str = Field(default="en", max_length=16)


class EscalationResponse(BaseModel):
    escalation_id: UUID
    hospital_id: UUID
    branch_id: UUID | None = None
    call_id: UUID
    journey_id: UUID
    patient_id: UUID | None = None
    is_patient_verified: bool
    status: EscalationStatus
    reason_code: str
    severity: SafetyRiskLevel
    summary: str
    transcript_excerpt: str | None = None
    recommended_next_action: str
    assigned_staff_id: str | None = None
    resolution_notes: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None
    transfer_state: TransferState = TransferState.ESCALATION_CREATED
    transfer_destination_type: TransferDestinationType | None = None
    transfer_target: str | None = None
    transfer_provider_ref: str | None = None
    transfer_failure_reason: str | None = None


class ResolveEscalationRequest(BaseModel):
    action: EscalationAction
    staff_id: str = Field(..., min_length=2, max_length=100)
    resolution_notes: str | None = Field(default=None, max_length=2000)
    resume_journey_state: Literal[
        "VERIFIED",
        "APPOINTMENT_SELECTION",
        "IN_HOSPITAL_COORDINATION",
        "COMPLETED",
    ] | None = None
