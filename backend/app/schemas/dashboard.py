"""Supervisor dashboard & audit schemas matching contracts/openapi.yaml."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.common.enums import ActorType, CallStatus, JourneyState, RealtimeEventType
from app.schemas.escalations import EscalationResponse


class DashboardOverviewResponse(BaseModel):
    hospital_id: UUID
    branch_id: UUID | None = None
    active_calls_count: int
    open_escalations_count: int
    critical_escalations_count: int
    journeys_by_state: dict[str, int]
    appointments_booked_today: int
    generated_at: datetime


class DashboardCallItem(BaseModel):
    call_id: UUID
    branch_id: UUID | None = None
    status: CallStatus
    journey_id: UUID
    journey_state: JourneyState
    intent: str | None = None
    is_patient_verified: bool
    language: str
    has_open_escalation: bool
    started_at: datetime
    ended_at: datetime | None = None


class DashboardCallsResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[DashboardCallItem]


class DashboardEscalationsResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[EscalationResponse]


class AuditLogEntry(BaseModel):
    audit_id: UUID
    hospital_id: UUID
    call_id: UUID | None = None
    actor_type: ActorType
    actor_id: str
    action: str
    resource_type: str
    resource_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime


class AuditLogListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AuditLogEntry]


class RealtimeEvent(BaseModel):
    event_id: str
    event_type: RealtimeEventType
    hospital_id: UUID
    branch_id: UUID | None = None
    occurred_at: datetime
    payload: dict[str, Any] = Field(default_factory=dict)
