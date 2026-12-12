"""Telephony schemas for readiness, inbound call webhooks, and human escalation transfer."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.common.enums import (
    TelephonyCallEventType,
    TransferDestinationType,
    TransferState,
)


class TelephonyReadinessResponse(BaseModel):
    telephony_provider: str
    telephony_enabled: bool = False
    livekit_sip_inbound_enabled: bool = False
    local_voice_worker_ready: bool
    livekit_connectivity_ready: bool
    sip_trunk_ready: bool
    inbound_dispatch_ready: bool
    human_transfer_ready: bool
    pstn_operational: bool
    fallback_did_configured: bool
    capabilities: dict[str, bool] = Field(default_factory=dict)
    detail: str


class InboundTelephonyWebhookRequest(BaseModel):
    provider_event_id: str = Field(..., min_length=3, max_length=128)
    provider_name: str = Field(default="livekit_sip", min_length=2, max_length=48)
    external_call_sid: str = Field(..., min_length=3, max_length=128)
    provider_call_sid: str | None = Field(default=None, max_length=128)
    sip_call_id: str | None = Field(default=None, max_length=256)
    livekit_room_name: str | None = Field(default=None, max_length=128)
    event_type: TelephonyCallEventType
    dialed_number: str = Field(..., min_length=3, max_length=256)
    caller_number: str | None = Field(default=None, max_length=256)
    language: str = Field(default="en", max_length=16)
    timestamp_epoch: int = Field(..., gt=0)
    metadata: dict[str, str] = Field(default_factory=dict)


class InboundTelephonyWebhookResponse(BaseModel):
    accepted: bool
    duplicate: bool = False
    call_id: UUID | None = None
    journey_id: UUID | None = None
    hospital_id: UUID | None = None
    branch_id: UUID | None = None
    call_status: str
    detail: str


class TransferRequestPayload(BaseModel):
    destination_type: TransferDestinationType = TransferDestinationType.RECEPTION_DESK
    notes: str | None = Field(default=None, max_length=500)


class TransferWebhookStatusRequest(BaseModel):
    provider_event_id: str = Field(..., min_length=3, max_length=128)
    provider_name: str = Field(default="livekit_sip", min_length=2, max_length=48)
    escalation_id: UUID
    hospital_id: UUID
    call_id: UUID
    transfer_state: Literal[
        "TRANSFER_ACCEPTED",
        "TRANSFER_COMPLETED",
        "TRANSFER_FAILED",
    ]
    provider_ref: str | None = Field(default=None, max_length=128)
    failure_reason: str | None = Field(default=None, max_length=500)
    timestamp_epoch: int = Field(..., gt=0)


class TransferStatusResponse(BaseModel):
    escalation_id: UUID
    call_id: UUID
    transfer_state: TransferState
    destination_type: TransferDestinationType | None = None
    destination_masked: str | None = None
    provider_ref: str | None = None
    failure_reason: str | None = None
    fallback_instructions: str
