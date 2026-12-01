"""Typed backend tool executor for Gemini / Google ADK & LiveKit Agents.

Enforces deterministic safety, verification, and explicit-confirmation rules:
- Every caller turn must pass `evaluate_safety` before routine tools run.
- If the safety engine returns ESCALATE, routine tools are blocked and
  human escalation is triggered immediately (LLM cannot override).
- PHI-gated tools require completed patient verification.
- Mutating tools require explicit caller confirmation.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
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


def _result_to_tool_dict(res: BackendOperationResult) -> dict[str, Any]:
    out: dict[str, Any] = {
        "accepted": res.accepted,
        "status": res.status_label,
        "message": res.message,
    }
    if res.details:
        serialized = dict(res.details)
        if "available_slots" in serialized:
            serialized["available_slots"] = [
                {
                    "slot_id": s.slot_id,
                    "consultation_type": s.consultation_type,
                    "doctor_name": s.doctor_name,
                    "department_name": s.department_name,
                    "start_time": s.start_time,
                    "end_time": s.end_time,
                    "available": s.available,
                }
                for s in serialized["available_slots"]
            ]
        out["details"] = serialized
    return out


async def _run_tool_safe(coro: Awaitable[BackendOperationResult]) -> dict[str, Any]:
    try:
        res = await coro
        return _result_to_tool_dict(res)
    except SafetyOverrideBlockedError as exc:
        return {"accepted": False, "status": "SAFETY_ESCALATED", "message": str(exc)}
    except PermissionError as exc:
        return {"accepted": False, "status": "VERIFICATION_REQUIRED", "message": str(exc)}
    except (ValueError, RuntimeError) as exc:
        return {"accepted": False, "status": "TOOL_ERROR", "message": str(exc)}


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

    def _get_live_method(self, name: str) -> Callable[..., Awaitable[BackendOperationResult]] | None:
        method = getattr(self.backend, name, None)
        return method if callable(method) else None

    @staticmethod
    def _unsupported(method_name: str) -> BackendOperationResult:
        return BackendOperationResult(
            accepted=False,
            status_label="OPERATION_NOT_SUPPORTED",
            message=f"{method_name} requires live backend adapter mode.",
            is_mock=True,
        )

    async def initialize_call(
        self,
        *,
        external_call_sid: str,
        dialed_number: str = "+918040001100",
        caller_number: str | None = None,
        language: str = "en",
    ) -> BackendOperationResult:
        if getattr(self.backend, "hospital_id", None) is None:
            resolver = self._get_live_method("resolve_hospital_context")
            if resolver is not None:
                res_h = await resolver(did_number=dialed_number)
                if not res_h.accepted:
                    return res_h
        starter = self._get_live_method("start_call")
        if starter is None:
            return BackendOperationResult(
                accepted=True,
                status_label="CALL_STARTED",
                message="Mock call session initialized",
                is_mock=True,
            )
        return await starter(
            external_call_sid=external_call_sid,
            dialed_number=dialed_number,
            caller_number=caller_number,
            language=language,
        )

    async def end_call(
        self, *, end_reason: str = "COMPLETED", duration_seconds: int = 0
    ) -> BackendOperationResult:
        ender = self._get_live_method("end_call")
        if ender is None:
            return BackendOperationResult(
                accepted=True,
                status_label="ENDED",
                message="Mock call session ended",
                is_mock=True,
            )
        return await ender(end_reason=end_reason, duration_seconds=duration_seconds)

    async def discover_departments(self, *, query: str | None = None) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        fn = self._get_live_method("discover_departments")
        return await fn(query=query) if fn else self._unsupported("discover_departments")

    async def discover_doctors(
        self, *, department_id: str | None = None, language: str | None = None
    ) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        fn = self._get_live_method("discover_doctors")
        return (
            await fn(department_id=department_id, language=language)
            if fn
            else self._unsupported("discover_doctors")
        )

    async def lookup_patient(
        self, *, phone_number: str | None = None, mrn: str | None = None
    ) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        fn = self._get_live_method("lookup_patient")
        return (
            await fn(phone_number=phone_number, mrn=mrn)
            if fn
            else self._unsupported("lookup_patient")
        )

    async def start_verification(
        self, *, candidate_ref: str, method: str = "SMS_OTP"
    ) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        fn = self._get_live_method("start_verification")
        return (
            await fn(candidate_ref=candidate_ref, method=method)
            if fn
            else self._unsupported("start_verification")
        )

    async def verify_patient(
        self, *, verification_id: str, otp_code: str
    ) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        fn = self._get_live_method("verify_patient")
        return (
            await fn(verification_id=verification_id, otp_code=otp_code)
            if fn
            else self._unsupported("verify_patient")
        )

    async def register_patient(
        self,
        *,
        full_name: str,
        date_of_birth: str,
        gender: str,
        phone_number: str,
        preferred_language: str = "en",
        consent_recorded: bool = True,
    ) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        fn = self._get_live_method("register_patient")
        return (
            await fn(
                full_name=full_name,
                date_of_birth=date_of_birth,
                gender=gender,
                phone_number=phone_number,
                preferred_language=preferred_language,
                consent_recorded=consent_recorded,
            )
            if fn
            else self._unsupported("register_patient")
        )

    async def list_verified_appointments(self) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        fn = self._get_live_method("list_verified_appointments")
        return await fn() if fn else self._unsupported("list_verified_appointments")

    async def send_notification(
        self,
        *,
        patient_id: str | None = None,
        channel: str = "SMS",
        template_code: str = "APPOINTMENT_CONFIRMED",
    ) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        fn = self._get_live_method("send_appointment_notification")
        if fn is None:
            return self._unsupported("send_appointment_notification")
        pid = patient_id or (
            str(getattr(self.backend, "patient_id"))
            if getattr(self.backend, "patient_id", None)
            else None
        )
        if not pid:
            raise PermissionError("Verified patient_id is required before sending notifications.")
        return await fn(patient_id=pid, channel=channel, template_code=template_code)

    async def check_availability(
        self,
        *,
        department: str,
        preferred_date: str | None = None,
        doctor_name: str | None = None,
        department_id: str | None = None,
        doctor_id: str | None = None,
        consultation_type: str | None = None,
    ) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        return await self.backend.check_availability(
            SlotAvailabilityQuery(
                department=department,
                preferred_date=preferred_date,
                doctor_name=doctor_name,
                department_id=department_id,
                doctor_id=doctor_id,
                consultation_type=consultation_type,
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
        enriched = dict(payload)
        for key in ("call_id", "journey_id", "patient_id"):
            if key not in enriched or not enriched[key]:
                val = getattr(self.backend, key, None)
                if val is not None:
                    enriched[key] = str(val)
        return await self.backend.submit_confirmed_action(
            action_type, enriched, idempotency_key=idempotency_key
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


def build_livekit_tool_handlers(executor: AnvayaToolExecutor) -> list[Callable[..., Awaitable[dict[str, Any]]]]:
    """Build the full safety-gated receptionist tool handlers for LiveKit Agents."""

    async def evaluate_safety(utterance: str) -> dict[str, Any]:
        """Run deterministic backend safety evaluation before any routine workflow."""
        res = await executor.evaluate_turn_safety(utterance)
        return {
            "decision": res.decision,
            "reason": res.reason,
            "urgency_classification": res.urgency_classification,
            "approved_escalation_message": res.approved_escalation_message,
        }

    async def discover_departments(query: str = "") -> dict[str, Any]:
        """List approved hospital departments optionally filtered by search query."""
        return await _run_tool_safe(executor.discover_departments(query=query or None))

    async def discover_doctors(department_id: str = "", language: str = "") -> dict[str, Any]:
        """List hospital doctors optionally filtered by department_id UUID or spoken language."""
        return await _run_tool_safe(
            executor.discover_doctors(
                department_id=department_id or None,
                language=language or None,
            )
        )

    async def check_slot_availability(
        department: str,
        preferred_date: str = "",
        department_id: str = "",
        doctor_id: str = "",
        consultation_type: str = "",
    ) -> dict[str, Any]:
        """Check available appointment slots for a department and date (YYYY-MM-DD)."""
        return await _run_tool_safe(
            executor.check_availability(
                department=department,
                preferred_date=preferred_date or None,
                department_id=department_id or None,
                doctor_id=doctor_id or None,
                consultation_type=consultation_type or None,
            )
        )

    async def lookup_patient(phone_number: str = "", mrn: str = "") -> dict[str, Any]:
        """Perform a zero-PHI candidate patient lookup by phone_number (E.164) or MRN."""
        return await _run_tool_safe(
            executor.lookup_patient(phone_number=phone_number or None, mrn=mrn or None)
        )

    async def start_patient_verification(candidate_ref: str, method: str = "SMS_OTP") -> dict[str, Any]:
        """Start an OTP or staff-assisted patient verification challenge for candidate_ref."""
        return await _run_tool_safe(
            executor.start_verification(candidate_ref=candidate_ref, method=method)
        )

    async def verify_patient_otp(verification_id: str, otp_code: str) -> dict[str, Any]:
        """Submit the caller's single-use OTP code to complete patient verification."""
        return await _run_tool_safe(
            executor.verify_patient(verification_id=verification_id, otp_code=otp_code)
        )

    async def register_new_patient(
        full_name: str,
        date_of_birth: str,
        gender: str,
        phone_number: str,
        preferred_language: str = "en",
        consent_recorded: bool = True,
    ) -> dict[str, Any]:
        """Register a new patient with DOB (YYYY-MM-DD), gender (FEMALE|MALE|OTHER|UNDISCLOSED), phone, and consent."""
        return await _run_tool_safe(
            executor.register_patient(
                full_name=full_name,
                date_of_birth=date_of_birth,
                gender=gender,
                phone_number=phone_number,
                preferred_language=preferred_language,
                consent_recorded=consent_recorded,
            )
        )

    async def list_patient_appointments() -> dict[str, Any]:
        """Retrieve appointments for the currently verified patient on this active call."""
        return await _run_tool_safe(executor.list_verified_appointments())

    async def book_appointment(
        slot_id: str,
        consultation_type: str,
        explicit_confirmation: bool,
    ) -> dict[str, Any]:
        """Book a verified patient's selected slot after explicit caller confirmation."""
        return await _run_tool_safe(
            executor.execute_confirmed_action(
                action_type="book_appointment",
                payload={"slot_id": slot_id, "consultation_type": consultation_type},
                explicit_confirmation=explicit_confirmation,
            )
        )

    async def reschedule_appointment(
        appointment_id: str,
        new_slot_id: str,
        explicit_confirmation: bool,
    ) -> dict[str, Any]:
        """Reschedule an existing appointment to a new available slot after explicit confirmation."""
        return await _run_tool_safe(
            executor.execute_confirmed_action(
                action_type="reschedule_appointment",
                payload={"appointment_id": appointment_id, "new_slot_id": new_slot_id},
                explicit_confirmation=explicit_confirmation,
            )
        )

    async def cancel_appointment(
        appointment_id: str,
        explicit_confirmation: bool,
        reason: str = "Caller requested cancellation",
    ) -> dict[str, Any]:
        """Cancel an existing appointment after explicit caller confirmation."""
        return await _run_tool_safe(
            executor.execute_confirmed_action(
                action_type="cancel_appointment",
                payload={"appointment_id": appointment_id, "reason": reason},
                explicit_confirmation=explicit_confirmation,
            )
        )

    async def lookup_hospital_knowledge(query: str) -> dict[str, Any]:
        """Retrieve approved hospital policy, timings, or preparation instructions."""
        return await _run_tool_safe(executor.lookup_knowledge(query=query))

    async def send_appointment_notification(
        channel: str = "SMS",
        template_code: str = "APPOINTMENT_CONFIRMED",
    ) -> dict[str, Any]:
        """Send an approved confirmation/reschedule/cancellation notification to the verified patient."""
        return await _run_tool_safe(
            executor.send_notification(channel=channel, template_code=template_code)
        )

    async def escalate_to_human_staff(reason: str, patient_request: str) -> dict[str, Any]:
        """Transfer/escalate the call to human hospital staff with structured summary."""
        return await _run_tool_safe(
            executor.escalate_to_human(reason=reason, patient_request=patient_request)
        )

    return [
        evaluate_safety,
        discover_departments,
        discover_doctors,
        check_slot_availability,
        lookup_patient,
        start_patient_verification,
        verify_patient_otp,
        register_new_patient,
        list_patient_appointments,
        book_appointment,
        reschedule_appointment,
        cancel_appointment,
        lookup_hospital_knowledge,
        send_appointment_notification,
        escalate_to_human_staff,
    ]
