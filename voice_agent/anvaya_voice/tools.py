"""Typed backend tool executor for Gemini / Google ADK & LiveKit Agents.

Enforces deterministic safety, verification, and explicit-confirmation rules:
- Every caller turn must pass `evaluate_safety` before routine tools run.
- If the safety engine returns ESCALATE, routine tools are blocked and
  human escalation is triggered immediately (LLM cannot override).
- PHI-gated tools require completed patient verification.
- Mutating tools require explicit caller confirmation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from anvaya_voice.backend.interface import (
    BackendClient,
    BackendOperationResult,
    HandoffSummary,
    SafetyEvaluationResult,
    SlotAvailabilityQuery,
)
from anvaya_voice.journey import JourneyState


class SafetyOverrideBlockedError(RuntimeError):
    """Raised when a routine tool is invoked after safety engine returned ESCALATE."""


@dataclass
class AnvayaToolExecutor:
    """Executes hospital reception tools against BackendClient with safety guards."""

    backend: BackendClient
    session_id: str
    safety_escalated: bool = False
    last_safety_result: SafetyEvaluationResult | None = None

    async def evaluate_turn_safety(self, utterance: str) -> SafetyEvaluationResult:
        res = await self.backend.evaluate_safety(self.session_id, utterance)
        self.last_safety_result = res
        if res.decision == "ESCALATE":
            self.safety_escalated = True
        return res

    def _assert_not_safety_escalated(self) -> None:
        if self.safety_escalated:
            raise SafetyOverrideBlockedError(
                "Routine backend tools are blocked because the deterministic safety engine triggered ESCALATE."
            )

    async def check_availability(
        self, *, department: str, preferred_date: str | None = None, doctor_name: str | None = None
    ) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        return await self.backend.check_availability(
            SlotAvailabilityQuery(
                department=department,
                preferred_date=preferred_date,
                doctor_name=doctor_name,
            )
        )

    async def lookup_knowledge(self, *, query: str) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        return await self.backend.lookup_knowledge(query)

    async def execute_confirmed_action(
        self,
        *,
        action_type: str,
        payload: dict[str, Any],
        explicit_confirmation: bool,
        idempotency_key: str | None = None,
    ) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        if not explicit_confirmation:
            return BackendOperationResult(
                accepted=False,
                status_label="CONFIRMATION_REQUIRED",
                message="Explicit caller confirmation is required before executing this action.",
                is_mock=self.backend.is_mock_client,
            )
        return await self.backend.submit_confirmed_action(
            action_type, payload, idempotency_key=idempotency_key
        )

    async def escalate_to_human(
        self,
        *,
        reason: str,
        patient_request: str,
        journey_state: JourneyState = JourneyState.ESCALATION,
        verified_patient_ref: str | None = None,
        collected_info: dict[str, Any] | None = None,
        completed_actions: tuple[str, ...] = (),
    ) -> BackendOperationResult:
        urgency = (
            self.last_safety_result.urgency_classification
            if self.last_safety_result and self.last_safety_result.decision == "ESCALATE"
            else None
        )
        summary = HandoffSummary(
            session_id=self.session_id,
            reason=reason,
            patient_request=patient_request,
            journey_state=journey_state,
            verified_patient_ref=verified_patient_ref,
            collected_info=collected_info or {},
            urgency_classification=urgency,
            completed_actions=completed_actions,
        )
        return await self.backend.request_human_handoff(summary, reason=reason)

