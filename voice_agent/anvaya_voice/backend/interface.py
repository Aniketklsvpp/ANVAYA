"""Typed backend client interface for ANVAYA voice orchestration.

IMPORTANT:
- Person 1 owns the backend and the shared OpenAPI contract.
- Do NOT add HTTP paths, URLs, or assumed OpenAPI wire schemas here.
- Once contracts/openapi.yaml is published, implement this Protocol
  in a dedicated OpenAPI-backed adapter module.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, runtime_checkable

from anvaya_voice.journey import JourneyState


@dataclass(frozen=True)
class SlotAvailabilityQuery:
    """Domain-level query parameters (not an HTTP/OpenAPI schema)."""

    department: str
    preferred_date: str | None = None
    doctor_name: str | None = None
    department_id: str | None = None
    doctor_id: str | None = None
    consultation_type: str | None = None


@dataclass(frozen=True)
class AvailableSlot:
    """Typed appointment slot preserving slot_id and consultation_type together."""

    slot_id: str
    consultation_type: str | None = None
    doctor_name: str = ""
    department_name: str = ""
    start_time: str = ""
    end_time: str = ""
    available: bool = True


@dataclass(frozen=True)
class BackendOperationResult:
    """Neutral placeholder result returned by BackendClient implementations."""

    accepted: bool
    status_label: str
    message: str
    is_mock: bool = False
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SafetyEvaluationResult:
    """Result from Person 1's independent deterministic safety engine.

    `urgency_classification` is populated only by the backend safety service;
    the voice agent must never independently assign a clinical severity level.
    """

    decision: Literal["ALLOW", "ESCALATE"]
    reason: str = ""
    urgency_classification: str | None = None
    approved_escalation_message: str | None = None
    is_mock: bool = False


@dataclass(frozen=True)
class HandoffSummary:
    """Structured escalation handoff payload for hospital staff."""

    session_id: str
    reason: str
    patient_request: str
    journey_state: JourneyState
    verified_patient_ref: str | None = None
    collected_info: dict[str, Any] = field(default_factory=dict)
    urgency_classification: str | None = None
    completed_actions: tuple[str, ...] = field(default_factory=tuple)


@runtime_checkable
class BackendClient(Protocol):
    """Abstract interface that Person 1's OpenAPI client adapter will implement."""

    is_mock_client: bool

    async def evaluate_safety(
        self, session_id: str, utterance: str
    ) -> SafetyEvaluationResult:
        """Call Person 1's deterministic safety engine."""
        ...

    async def check_availability(
        self, query: SlotAvailabilityQuery
    ) -> BackendOperationResult:
        """Check department or doctor slot availability."""
        ...

    async def lookup_knowledge(self, query: str) -> BackendOperationResult:
        """Query approved hospital knowledge base (policies, prep instructions, FAQs)."""
        ...

    async def submit_confirmed_action(
        self,
        action_type: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str | None = None,
    ) -> BackendOperationResult:
        """Execute a receptionist action only after explicit caller confirmation."""
        ...

    async def request_human_handoff(
        self,
        session_id_or_summary: str | HandoffSummary,
        reason: str = "",
    ) -> BackendOperationResult:
        """Notify hospital staff / supervisor queue with structured handoff summary."""
        ...
