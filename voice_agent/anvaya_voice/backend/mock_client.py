"""Temporary local mock backend client used until Person 1's OpenAPI contract is ready."""

from __future__ import annotations

import re
from typing import Any

from anvaya_voice.backend.interface import (
    BackendClient,
    BackendOperationResult,
    HandoffSummary,
    SafetyEvaluationResult,
    SlotAvailabilityQuery,
)
from anvaya_voice.language import strip_non_emergency_medical_departments

_MOCK_SAFETY_ESCALATE_RE = re.compile(
    r"\b(diagnose|diagnosis|prescribe|medicine|medication|tablet|dose|dosage|"
    r"treatment|should i take|chest pain|can't breathe|cannot breathe|bleeding heavily|"
    r"unconscious|heart attack|stroke|suicide|self harm|dawai|kya dawai|ilaj)\b",
    re.IGNORECASE,
)


class MockBackendClient(BackendClient):
    """In-memory mock implementation of BackendClient.

    Records operations for local testing and verification without making any
    network calls or assuming any backend endpoint paths or schemas.
    Supports idempotency keys so barge-in interruptions never duplicate committed actions.
    """

    is_mock_client: bool = True

    def __init__(self) -> None:
        self.recorded_actions: list[tuple[str, dict[str, Any]]] = []
        self.committed_idempotency_keys: set[str] = set()
        self.recorded_handoffs: list[HandoffSummary | tuple[str, str]] = []

    async def evaluate_safety(
        self, session_id: str, utterance: str
    ) -> SafetyEvaluationResult:
        if _MOCK_SAFETY_ESCALATE_RE.search(
            strip_non_emergency_medical_departments(utterance)
        ):
            return SafetyEvaluationResult(
                decision="ESCALATE",
                reason="clinical_safety_or_red_flag_detected",
                urgency_classification="pending_staff_triage",
                is_mock=True,
            )
        return SafetyEvaluationResult(decision="ALLOW", is_mock=True)

    async def check_availability(
        self, query: SlotAvailabilityQuery
    ) -> BackendOperationResult:
        return BackendOperationResult(
            accepted=True,
            status_label="mock_available",
            message=(
                f"[mock-backend] Availability check staged for department='{query.department}' "
                "(no live backend connected)."
            ),
            is_mock=True,
            details={"department": query.department, "preferred_date": query.preferred_date},
        )

    async def lookup_knowledge(self, query: str) -> BackendOperationResult:
        return BackendOperationResult(
            accepted=True,
            status_label="mock_knowledge_placeholder",
            message="[mock-backend] Approved hospital knowledge lookup requires live backend.",
            is_mock=True,
            details={"query": query},
        )

    async def submit_confirmed_action(
        self,
        action_type: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str | None = None,
    ) -> BackendOperationResult:
        if idempotency_key and idempotency_key in self.committed_idempotency_keys:
            return BackendOperationResult(
                accepted=True,
                status_label="mock_idempotent_replay",
                message=f"[mock-backend] Action '{action_type}' already committed.",
                is_mock=True,
                details={"action_type": action_type, "idempotency_key": idempotency_key},
            )
        if idempotency_key:
            self.committed_idempotency_keys.add(idempotency_key)
        self.recorded_actions.append((action_type, dict(payload)))
        return BackendOperationResult(
            accepted=True,
            status_label="mock_recorded",
            message=f"[mock-backend] Recorded confirmed action '{action_type}' locally.",
            is_mock=True,
            details={"action_type": action_type, "payload": dict(payload)},
        )

    async def request_human_handoff(
        self,
        session_id_or_summary: str | HandoffSummary,
        reason: str = "",
    ) -> BackendOperationResult:
        if isinstance(session_id_or_summary, HandoffSummary):
            self.recorded_handoffs.append(session_id_or_summary)
            sid = session_id_or_summary.session_id
            handoff_reason = session_id_or_summary.reason
        else:
            self.recorded_handoffs.append((session_id_or_summary, reason))
            sid = session_id_or_summary
            handoff_reason = reason
        return BackendOperationResult(
            accepted=True,
            status_label="mock_handoff_queued",
            message=f"[mock-backend] Human handoff queued for session '{sid}'.",
            is_mock=True,
            details={"session_id": sid, "reason": handoff_reason},
        )
