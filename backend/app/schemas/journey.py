"""Patient-journey schemas matching contracts/openapi.yaml."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.common.enums import ActorType, JourneyState


class JourneyResponse(BaseModel):
    journey_id: UUID
    hospital_id: UUID
    branch_id: UUID | None = None
    patient_id: UUID | None = None
    active_call_id: UUID | None = None
    current_state: JourneyState
    previous_state: JourneyState | None = None
    intent: str | None = None
    allowed_next_states: list[JourneyState]
    checkpoint: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime


class JourneyTransitionRequest(BaseModel):
    call_id: UUID
    target_state: JourneyState
    intent: str | None = Field(default=None, max_length=100)
    reason: str | None = Field(default=None, max_length=500)
    metadata: dict[str, Any] = Field(default_factory=dict)


class JourneyTransitionRecord(BaseModel):
    transition_id: UUID
    call_id: UUID | None = None
    from_state: JourneyState | None = None
    to_state: JourneyState
    actor_type: ActorType
    reason: str | None = None
    occurred_at: datetime


class JourneyHistoryResponse(BaseModel):
    journey_id: UUID
    transitions: list[JourneyTransitionRecord]
