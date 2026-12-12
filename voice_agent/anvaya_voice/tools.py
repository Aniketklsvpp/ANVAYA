"""Typed backend tool executor for Gemini / Google ADK & LiveKit Agents.

Enforces deterministic safety, verification, and explicit-confirmation rules:
- Every caller turn must pass `evaluate_safety` before routine tools run.
- If the safety engine returns ESCALATE, routine tools are blocked and
  human escalation is triggered immediately (LLM cannot override).
- PHI-gated tools require completed patient verification.
- Mutating tools require explicit caller confirmation.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import uuid4

from anvaya_voice.backend.interface import (
    AvailableSlot,
    BackendClient,
    BackendOperationResult,
    HandoffSummary,
    SafetyEvaluationResult,
    SlotAvailabilityQuery,
)
from anvaya_voice.conversation import (
    evaluate_offline_safety,
    parse_explicit_confirmation,
)
from anvaya_voice.journey import JourneyState
from anvaya_voice.language import language_mode_from_value
from anvaya_voice.logging_utils import get_structured_logger, log_event

logger = get_structured_logger("anvaya_voice.tools")

_ACTIVE_APPOINTMENT_STATUSES = {"CONFIRMED", "RESCHEDULED", "CHECKED_IN"}
_APPOINTMENT_CONTEXT_FIELDS = (
    "appointment_id",
    "booking_reference",
    "doctor_name",
    "department_name",
    "start_time",
    "status",
)
_APPOINTMENT_SUMMARY_FIELDS = (
    "booking_reference",
    "doctor_name",
    "department_name",
    "start_time",
    "status",
)


class SafetyOverrideBlockedError(RuntimeError):
    """Raised when a routine tool is invoked after safety engine returned ESCALATE."""


def _action_fingerprint(action_type: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"action_type": action_type, "payload": payload},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _format_spoken_confirmation_prompt(
    *,
    action_type: str,
    payload: dict[str, Any],
    language: str,
    known_slots: dict[str, AvailableSlot],
    known_appointments: dict[str, dict[str, Any]],
) -> str:
    lang = (language or "en").strip().lower()
    if action_type == "book_appointment":
        slot_id = str(payload.get("slot_id", ""))
        slot = known_slots.get(slot_id)
        if slot is not None:
            details = (
                f"{slot.department_name} with {slot.doctor_name} at {slot.start_time} "
                f"({slot.consultation_type})"
            )
        else:
            ctype = str(payload.get("consultation_type") or "appointment")
            details = f"slot {slot_id} ({ctype})"
        if lang == "hi":
            return f"कृपया पुष्टि करें: क्या मैं {details} की बुकिंग कन्फर्म कर दूँ? हाँ या नहीं बोलें।"
        if lang == "hinglish":
            return f"Confirm kijiye: kya main {details} book kar doon? Please yes ya no boliye."
        if lang == "kn":
            return f"ದಯವಿಟ್ಟು ದೃಢೀಕರಿಸಿ: {details} ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಮಾಡಲಾ? ಹೌದು ಅಥವಾ ಬೇಡ ಎಂದು ಹೇಳಿ."
        if lang == "kanglish":
            return f"Confirm maadi: {details} appointment book maadala? Houdu athava beda heli."
        return f"Please confirm: shall I book {details}? Say yes to confirm or no to cancel."

    if action_type == "reschedule_appointment":
        appt_id = str(payload.get("appointment_id", ""))
        new_slot_id = str(payload.get("new_slot_id", ""))
        new_slot = known_slots.get(new_slot_id)
        new_desc = (
            f"{new_slot.doctor_name} at {new_slot.start_time}"
            if new_slot is not None
            else f"slot {new_slot_id}"
        )
        appt = known_appointments.get(appt_id)
        ref = str(appt.get("booking_reference") or appt_id) if appt else appt_id
        return f"Please confirm: shall I reschedule appointment {ref} to {new_desc}? Say yes to confirm or no to cancel."

    if action_type == "cancel_appointment":
        appt_id = str(payload.get("appointment_id", ""))
        appt = known_appointments.get(appt_id)
        ref = str(appt.get("booking_reference") or appt_id) if appt else appt_id
        return f"Please confirm: shall I cancel appointment {ref}? Say yes to confirm or no to cancel."

    return f"Please confirm that I should proceed with {action_type}. Say yes to confirm or no to cancel."


@dataclass
class _PendingActionConfirmation:
    action_type: str
    payload: dict[str, Any]
    fingerprint: str
    idempotency_key: str
    spoken_prompt_text: str
    prompt_status: Literal["STAGED", "DISPATCHED", "COMPLETED", "INTERRUPTED", "INVALIDATED"] = "STAGED"
    confirmed: bool = False
    confirmed_fingerprint: str | None = None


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
    pending_action_confirmation: _PendingActionConfirmation | None = None
    handoff_recorded: bool = False
    require_spoken_prompt_completion: bool = True
    active_language: str = "en"
    preferred_language: str = "en"
    consecutive_unclear_turns: int = 0
    _known_slots: dict[str, AvailableSlot] = field(default_factory=dict)
    _known_appointments: dict[str, dict[str, Any]] = field(default_factory=dict)
    _cached_appointments: list[dict[str, Any]] | None = None
    _consumed_confirmations: dict[str, str] = field(default_factory=dict)
    _completed_action_fingerprints: set[str] = field(default_factory=set)
    _verified_patient_id: str | None = None
    _selected_appointment_id: str | None = None

    async def evaluate_turn_safety(self, utterance: str) -> SafetyEvaluationResult:
        local_medical, local_human, local_urgency, local_reason = evaluate_offline_safety(utterance)
        try:
            res = await self.backend.evaluate_safety(self.session_id, utterance)
        except Exception as exc:
            log_event(
                logger,
                "backend_safety_eval_failed",
                session_id=self.session_id,
                error=type(exc).__name__,
            )
            res = SafetyEvaluationResult(
                decision="ESCALATE",
                reason="safety_service_unavailable",
                is_mock=False,
            )
        if local_medical or local_human:
            res = SafetyEvaluationResult(
                decision="ESCALATE",
                reason=local_reason if local_medical else "caller_requested_human",
                urgency_classification=local_urgency or res.urgency_classification,
                approved_escalation_message=res.approved_escalation_message,
                is_mock=res.is_mock,
            )
        self.last_safety_result = res
        if res.decision == "ESCALATE":
            self.safety_escalated = True
            self.pending_action_confirmation = None
        return res

    def get_unspoken_confirmation_prompt(self) -> tuple[str, str] | None:
        """Return `(fingerprint, spoken_prompt_text)` when a newly staged prompt still needs playback."""
        pending = self.pending_action_confirmation
        if pending is None or pending.prompt_status != "STAGED":
            return None
        return pending.fingerprint, pending.spoken_prompt_text

    def mark_confirmation_prompt_dispatched(self, fingerprint: str) -> None:
        pending = self.pending_action_confirmation
        if pending is not None and pending.fingerprint == fingerprint and pending.prompt_status == "STAGED":
            pending.prompt_status = "DISPATCHED"

    def mark_confirmation_prompt_completed(self, fingerprint: str) -> None:
        pending = self.pending_action_confirmation
        if pending is not None and pending.fingerprint == fingerprint and pending.prompt_status in {"STAGED", "DISPATCHED"}:
            pending.prompt_status = "COMPLETED"

    def mark_confirmation_prompt_interrupted(self, fingerprint: str) -> None:
        pending = self.pending_action_confirmation
        if pending is not None and pending.fingerprint == fingerprint:
            pending.prompt_status = "INTERRUPTED"
            pending.confirmed = False
            pending.confirmed_fingerprint = None

    def observe_caller_utterance(self, utterance: str) -> None:
        """Bind an affirmative caller turn only after verified prompt completion, else fail closed."""
        pending = self.pending_action_confirmation
        if pending is not None:
            decision = parse_explicit_confirmation(utterance)
            if self.require_spoken_prompt_completion and pending.prompt_status != "COMPLETED":
                pending.confirmed = False
                pending.confirmed_fingerprint = None
                if decision is False:
                    self.pending_action_confirmation = None
                return
            if decision is True:
                pending.confirmed = True
                pending.confirmed_fingerprint = pending.fingerprint
            else:
                self.pending_action_confirmation = None
            return
        self._record_explicit_appointment_selection(utterance)

    def _record_explicit_appointment_selection(self, utterance: str) -> None:
        if not self._cached_appointments:
            return
        active = [
            item
            for item in self._cached_appointments
            if str(item.get("status", "")).upper() in _ACTIVE_APPOINTMENT_STATUSES
        ]
        if len(active) <= 1:
            return

        normalized = utterance.casefold()
        matches = [
            item
            for item in active
            if str(item.get("booking_reference", "")).casefold() in normalized
        ]
        if len(matches) == 1:
            self._selected_appointment_id = str(matches[0].get("appointment_id", ""))
            return

        ordinal_patterns = (
            r"\b(?:first|1st|option\s+1|appointment\s+1|number\s+1)\b",
            r"\b(?:second|2nd|option\s+2|appointment\s+2|number\s+2)\b",
            r"\b(?:third|3rd|option\s+3|appointment\s+3|number\s+3)\b",
            r"\b(?:fourth|4th|option\s+4|appointment\s+4|number\s+4)\b",
            r"\b(?:fifth|5th|option\s+5|appointment\s+5|number\s+5)\b",
        )
        for index, pattern in enumerate(ordinal_patterns[: len(active)]):
            if re.search(pattern, normalized):
                self._selected_appointment_id = str(active[index].get("appointment_id", ""))
                return

        date_matches = [
            item
            for item in active
            if str(item.get("start_time", ""))[:10] in normalized
        ]
        if len(date_matches) == 1:
            self._selected_appointment_id = str(date_matches[0].get("appointment_id", ""))

    def _action_guard_failure(self, status_label: str, message: str) -> BackendOperationResult:
        return BackendOperationResult(
            accepted=False,
            status_label=status_label,
            message=message,
            is_mock=self.backend.is_mock_client,
        )

    async def _validate_appointment_change(
        self,
        action_type: str,
        payload: dict[str, Any],
    ) -> BackendOperationResult | None:
        if self._verified_patient_id is None:
            return self._action_guard_failure(
                "VERIFICATION_REQUIRED",
                "Verify the caller before changing an appointment.",
            )
        history = await self.list_verified_appointments()
        if not history.accepted or not history.details:
            return self._action_guard_failure(
                "APPOINTMENT_HISTORY_UNAVAILABLE",
                "Verified appointment history is unavailable; no appointment change was made.",
            )

        appointment_id = str(payload.get("appointment_id", ""))
        appointment = self._known_appointments.get(appointment_id)
        if appointment is None:
            return self._action_guard_failure(
                "APPOINTMENT_NOT_LISTED",
                "Choose an appointment from the verified caller's current appointment history.",
            )
        if str(appointment.get("status", "")).upper() not in _ACTIVE_APPOINTMENT_STATUSES:
            return self._action_guard_failure(
                "APPOINTMENT_NOT_ACTIVE",
                "This appointment is not active and cannot be changed.",
            )

        active = [
            item
            for item in self._cached_appointments or []
            if str(item.get("status", "")).upper() in _ACTIVE_APPOINTMENT_STATUSES
        ]
        if len(active) > 1 and self._selected_appointment_id != appointment_id:
            return self._action_guard_failure(
                "APPOINTMENT_SELECTION_REQUIRED",
                "Ask the caller which listed appointment they mean before changing it.",
            )
        if len(active) == 1:
            self._selected_appointment_id = appointment_id

        if action_type == "reschedule_appointment":
            slot_id = str(payload.get("new_slot_id", ""))
            slot = self._known_slots.get(slot_id)
            if slot is None or not slot.available:
                return self._action_guard_failure(
                    "SLOT_NOT_OFFERED",
                    "Offer and validate an available slot before rescheduling.",
                )
        return None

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
        dialed_number: str = "",
        caller_number: str | None = None,
        language: str = "en",
        provider_call_sid: str | None = None,
        sip_call_id: str | None = None,
        livekit_room_name: str | None = None,
    ) -> BackendOperationResult:
        self._verified_patient_id = None
        self._selected_appointment_id = None
        self._cached_appointments = None
        self._known_appointments.clear()
        self._known_slots.clear()
        self._completed_action_fingerprints.clear()
        self._consumed_confirmations.clear()
        self.pending_action_confirmation = None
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
        if not dialed_number:
            return BackendOperationResult(
                accepted=False,
                status_label="DIALED_NUMBER_REQUIRED",
                message="Live call initialization requires the dialed DID or configured fallback DID.",
                is_mock=False,
            )
        kwargs: dict[str, Any] = {
            "external_call_sid": external_call_sid,
            "dialed_number": dialed_number,
            "caller_number": caller_number,
            "language": language,
        }
        try:
            params = inspect.signature(starter).parameters
            if "provider_call_sid" in params:
                kwargs["provider_call_sid"] = provider_call_sid
            if "sip_call_id" in params:
                kwargs["sip_call_id"] = sip_call_id
            if "livekit_room_name" in params:
                kwargs["livekit_room_name"] = livekit_room_name
        except (TypeError, ValueError):
            pass
        return await starter(**kwargs)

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
        if fn is None:
            return self._unsupported("verify_patient")

        result = await fn(verification_id=verification_id, otp_code=otp_code)
        if not result.accepted:
            return result

        patient_id = (result.details or {}).get("patient_id")
        self._verified_patient_id = str(patient_id) if patient_id else None
        self._cached_appointments = None
        self._known_appointments.clear()
        try:
            history = await self.list_verified_appointments()
        except PermissionError as exc:
            log_event(
                logger,
                "verified_appointment_history_unavailable",
                session_id=self.session_id,
                error=type(exc).__name__,
            )
            history = None
        history_records = (
            history.details.get("appointments")
            if history is not None and history.accepted and history.details
            else None
        )
        appointment_history: dict[str, Any] = {"loaded": False, "appointments": []}
        if isinstance(history_records, list):
            appointment_history = {
                "loaded": True,
                "appointments": [
                    {key: item[key] for key in _APPOINTMENT_SUMMARY_FIELDS if key in item}
                    for item in history_records[:5]
                    if isinstance(item, dict)
                ],
            }

        details = dict(result.details or {})
        preferred_language = details.get("preferred_language")
        if isinstance(preferred_language, str):
            preferred_mode = language_mode_from_value(preferred_language, default=None)
            if preferred_mode is None:
                log_event(
                    logger,
                    "verified_patient_language_preference_unsupported",
                    session_id=self.session_id,
                )
            else:
                self.preferred_language = preferred_mode.value
                self.active_language = preferred_mode.value
        details["appointment_history"] = appointment_history
        return BackendOperationResult(
            accepted=result.accepted,
            status_label=result.status_label,
            message=result.message,
            is_mock=result.is_mock,
            details=details,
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
        if fn is None:
            return self._unsupported("register_patient")
        result = await fn(
            full_name=full_name,
            date_of_birth=date_of_birth,
            gender=gender,
            phone_number=phone_number,
            preferred_language=preferred_language,
            consent_recorded=consent_recorded,
        )
        if result.accepted:
            patient_id = (result.details or {}).get("patient_id")
            self._verified_patient_id = str(patient_id) if patient_id else None
            self._cached_appointments = []
            self._known_appointments.clear()
            preferred_language = (result.details or {}).get("preferred_language")
            if isinstance(preferred_language, str):
                preferred_mode = language_mode_from_value(preferred_language, default=None)
                if preferred_mode is None:
                    log_event(
                        logger,
                        "registered_patient_language_preference_unsupported",
                        session_id=self.session_id,
                    )
                else:
                    self.preferred_language = preferred_mode.value
                    self.active_language = preferred_mode.value
        return result

    async def list_verified_appointments(self) -> BackendOperationResult:
        self._assert_not_safety_escalated()
        if self._verified_patient_id is None:
            raise PermissionError("Patient identity must be verified before appointment history access.")
        if self._cached_appointments is not None:
            appointments = [dict(item) for item in self._cached_appointments]
            return BackendOperationResult(
                accepted=True,
                status_label="appointments_listed",
                message=f"Found {len(appointments)} appointment(s)",
                is_mock=self.backend.is_mock_client,
                details={"appointments": appointments},
            )
        fn = self._get_live_method("list_verified_appointments")
        if not fn:
            return self._unsupported("list_verified_appointments")
        res = await fn()
        if res.accepted and res.details and isinstance(res.details.get("appointments"), list):
            self._cached_appointments = [
                {
                    key: appt[key]
                    for key in _APPOINTMENT_CONTEXT_FIELDS
                    if key in appt
                }
                for appt in res.details["appointments"][:5]
                if isinstance(appt, dict)
            ]
            self._known_appointments.clear()
            for appt in self._cached_appointments:
                if isinstance(appt, dict) and appt.get("appointment_id"):
                    self._known_appointments[str(appt["appointment_id"])] = dict(appt)
            return BackendOperationResult(
                accepted=True,
                status_label=res.status_label,
                message=res.message,
                is_mock=res.is_mock,
                details={"appointments": [dict(item) for item in self._cached_appointments]},
            )
        return res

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
        backend_pid = getattr(self.backend, "patient_id", None)
        pid = patient_id or (str(backend_pid) if backend_pid else None)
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
        self._known_slots.clear()
        res = await self.backend.check_availability(
            SlotAvailabilityQuery(
                department=department,
                preferred_date=preferred_date,
                doctor_name=doctor_name,
                department_id=department_id,
                doctor_id=doctor_id,
                consultation_type=consultation_type,
            )
        )
        if res.accepted and res.details and isinstance(res.details.get("available_slots"), list):
            for slot in res.details["available_slots"]:
                if isinstance(slot, AvailableSlot):
                    self._known_slots[slot.slot_id] = slot
        return res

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
        frozen_payload = dict(payload)
        if action_type in {"reschedule_appointment", "cancel_appointment"}:
            if self._verified_patient_id is None:
                return self._action_guard_failure(
                    "VERIFICATION_REQUIRED",
                    "Verify the caller before changing an appointment.",
                )
        fingerprint = _action_fingerprint(action_type, frozen_payload)
        if (
            action_type in {"reschedule_appointment", "cancel_appointment"}
            and fingerprint in self._completed_action_fingerprints
        ):
            return self._action_guard_failure(
                "DUPLICATE_ACTION",
                "This exact appointment change was already completed; do not submit it again.",
            )
        if action_type in {"reschedule_appointment", "cancel_appointment"}:
            try:
                guard_failure = await self._validate_appointment_change(
                    action_type,
                    frozen_payload,
                )
            except PermissionError:
                return self._action_guard_failure(
                    "VERIFICATION_REQUIRED",
                    "Patient verification is required before appointment history access.",
                )
            if guard_failure is not None:
                return guard_failure
        if action_type == "book_appointment":
            slot_id = str(frozen_payload.get("slot_id", ""))
            known_slot = self._known_slots.get(slot_id)
            if known_slot is not None:
                if not known_slot.available:
                    self.pending_action_confirmation = None
                    return BackendOperationResult(
                        accepted=False,
                        status_label="SLOT_UNAVAILABLE",
                        message="The selected appointment slot is no longer available.",
                        is_mock=self.backend.is_mock_client,
                    )
                if (
                    known_slot.consultation_type
                    and frozen_payload.get("consultation_type")
                    and str(frozen_payload["consultation_type"]) != known_slot.consultation_type
                ):
                    self.pending_action_confirmation = None
                    return BackendOperationResult(
                        accepted=False,
                        status_label="CONSULTATION_TYPE_MISMATCH",
                        message=(
                            f"Slot {slot_id} supports {known_slot.consultation_type}, "
                            "not the requested consultation type."
                        ),
                        is_mock=self.backend.is_mock_client,
                    )

        pending = self.pending_action_confirmation
        if pending is None or pending.fingerprint != fingerprint:
            spoken_prompt = _format_spoken_confirmation_prompt(
                action_type=action_type,
                payload=frozen_payload,
                language=self.active_language,
                known_slots=self._known_slots,
                known_appointments=self._known_appointments,
            )
            pending = _PendingActionConfirmation(
                action_type=action_type,
                payload=frozen_payload,
                fingerprint=fingerprint,
                idempotency_key=uuid4().hex,
                spoken_prompt_text=spoken_prompt,
            )
            self.pending_action_confirmation = pending
            return BackendOperationResult(
                accepted=False,
                status_label="CONFIRMATION_REQUIRED",
                message=(
                    "Action staged with verified details. Speak the confirmation prompt completely "
                    "and wait for the caller's explicit confirmation before retrying; no mutation was performed."
                ),
                is_mock=self.backend.is_mock_client,
                details={
                    "action_type": action_type,
                    "action_fingerprint": fingerprint,
                    "confirmation_prompt": spoken_prompt,
                    "prompt_status": pending.prompt_status,
                    "requires_spoken_prompt": True,
                },
            )

        if self.require_spoken_prompt_completion and pending.prompt_status != "COMPLETED":
            return BackendOperationResult(
                accepted=False,
                status_label="CONFIRMATION_REQUIRED",
                message=(
                    f"Confirmation prompt has not completed without interruption "
                    f"(prompt_status={pending.prompt_status}). Read the exact staged details again "
                    "and obtain explicit caller confirmation."
                ),
                is_mock=self.backend.is_mock_client,
                details={
                    "action_type": action_type,
                    "action_fingerprint": fingerprint,
                    "confirmation_prompt": pending.spoken_prompt_text,
                    "prompt_status": pending.prompt_status,
                    "requires_spoken_prompt": True,
                },
            )

        if (
            not pending.confirmed
            or pending.confirmed_fingerprint != fingerprint
            or not explicit_confirmation
        ):
            return BackendOperationResult(
                accepted=False,
                status_label="CONFIRMATION_REQUIRED",
                message="The caller must explicitly confirm the staged action after hearing the details.",
                is_mock=self.backend.is_mock_client,
                details={
                    "action_type": action_type,
                    "action_fingerprint": fingerprint,
                    "confirmation_prompt": pending.spoken_prompt_text,
                    "prompt_status": pending.prompt_status,
                },
            )

        if (
            idempotency_key is not None
            and self._consumed_confirmations.get(fingerprint) == idempotency_key
        ):
            return BackendOperationResult(
                accepted=False,
                status_label="CONFIRMATION_REQUIRED",
                message="Stale confirmation key was already used; please re-confirm if creating a new booking.",
                is_mock=self.backend.is_mock_client,
            )

        enriched = dict(frozen_payload)
        for key in ("call_id", "journey_id", "patient_id"):
            if key not in enriched or not enriched[key]:
                val = getattr(self.backend, key, None)
                if val is not None:
                    enriched[key] = str(val)
        used_key = idempotency_key or pending.idempotency_key
        result = await self.backend.submit_confirmed_action(
            action_type,
            enriched,
            idempotency_key=used_key,
        )
        if result.accepted:
            if action_type in {"reschedule_appointment", "cancel_appointment"}:
                self._completed_action_fingerprints.add(fingerprint)
            self._consumed_confirmations[fingerprint] = used_key
            self.pending_action_confirmation = None
            if action_type in {
                "book_appointment",
                "reschedule_appointment",
                "cancel_appointment",
            }:
                self._cached_appointments = None
                self._known_appointments.clear()
                self._known_slots.clear()
                self._selected_appointment_id = None
                try:
                    history = await self.list_verified_appointments()
                except PermissionError as exc:
                    log_event(
                        logger,
                        "appointment_history_refresh_failed",
                        session_id=self.session_id,
                        error=type(exc).__name__,
                    )
                    history = self._action_guard_failure(
                        "VERIFICATION_REQUIRED",
                        "Mutation succeeded, but verified appointment history could not be refreshed.",
                    )
                details = dict(result.details or {})
                details["appointment_history_refreshed"] = history.accepted
                if history.accepted and history.details:
                    updated_appointment_id = str(
                        result.details.get("appointment_id")
                        if result.details and result.details.get("appointment_id")
                        else frozen_payload.get("appointment_id", "")
                    )
                    details["updated_appointment"] = next(
                        (
                            item
                            for item in history.details.get("appointments", [])
                            if str(item.get("appointment_id", "")) == updated_appointment_id
                        ),
                        None,
                    )
                return BackendOperationResult(
                    accepted=result.accepted,
                    status_label=result.status_label,
                    message=result.message,
                    is_mock=result.is_mock,
                    details=details,
                )
        else:
            self.pending_action_confirmation = None
            if action_type in {"reschedule_appointment", "cancel_appointment"}:
                if result.status_label != "SLOT_UNAVAILABLE":
                    escalation = await self.escalate_to_human(
                        reason="appointment_change_backend_failure",
                        patient_request=f"Backend rejected {action_type}.",
                    )
                    details = dict(result.details or {})
                    details["escalation_recorded"] = escalation.accepted
                    return BackendOperationResult(
                        accepted=False,
                        status_label=result.status_label,
                        message=result.message,
                        is_mock=result.is_mock,
                        details=details,
                    )
        return result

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
        result = await self.backend.request_human_handoff(summary, reason=reason)
        if not result.accepted:
            return result
        self.handoff_recorded = True
        escalation_id = (result.details or {}).get("escalation_id")
        requester = self._get_live_method("request_escalation_transfer")
        if escalation_id and requester is not None:
            is_emergency = (
                urgency in {"HIGH", "CRITICAL"}
                or any(marker in reason.casefold() for marker in ("clinical", "medical", "red_flag", "emergency"))
            )
            dest = "EMERGENCY_DESK" if is_emergency else "RECEPTION_DESK"
            try:
                tx_res = await requester(
                    escalation_id=str(escalation_id),
                    destination_type=dest,
                )
            except Exception as exc:
                log_event(
                    logger,
                    "voice_escalation_transfer_request_failed",
                    session_id=self.session_id,
                    error=type(exc).__name__,
                )
                tx_res = None
            details = dict(result.details or {})
            if tx_res is not None:
                details["transfer_state"] = (tx_res.details or {}).get("transfer_state", tx_res.status_label)
                details["transfer_completed"] = details["transfer_state"] == "TRANSFER_COMPLETED"
                details["fallback_instructions"] = (tx_res.details or {}).get("fallback_instructions") or tx_res.message
                if (tx_res.details or {}).get("failure_reason"):
                    details["transfer_failure_reason"] = tx_res.details["failure_reason"]
            else:
                details["transfer_state"] = "TRANSFER_FAILED"
                details["transfer_completed"] = False
            return BackendOperationResult(
                accepted=True,
                status_label=result.status_label,
                message=result.message,
                is_mock=result.is_mock,
                details=details,
            )
        return result


def build_livekit_tool_handlers(executor: AnvayaToolExecutor) -> list[Callable[..., Awaitable[dict[str, Any]]]]:
    """Build receptionist tool handlers; turn safety is enforced outside model tool choice."""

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
        """Retrieve approved hospital policy, timings, or preparation instructions (read-only)."""
        res = await _run_tool_safe(executor.lookup_knowledge(query=query))
        details = res.get("details") if isinstance(res.get("details"), dict) else {}
        return {
            **res,
            "answer_policy": details.get("answer_policy") or res.get("status_label"),
            "retrieval_mode": details.get("retrieval_mode"),
            "sources": details.get("sources") or [],
            "rag_cannot_authorize_mutations": True,
        }

    async def send_appointment_notification(
        channel: str = "SMS",
        template_code: str = "APPOINTMENT_CONFIRMED",
    ) -> dict[str, Any]:
        """Send an approved confirmation/reschedule/cancellation notification to the verified patient."""
        return await _run_tool_safe(
            executor.send_notification(channel=channel, template_code=template_code)
        )

    async def escalate_to_human_staff(reason: str, patient_request: str) -> dict[str, Any]:
        """Create a staff escalation record; this tool does not transfer the telephone call."""
        return await _run_tool_safe(
            executor.escalate_to_human(reason=reason, patient_request=patient_request)
        )

    return [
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
