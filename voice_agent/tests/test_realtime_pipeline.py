"""Tests for LiveKit pipeline spec, AnvayaToolExecutor safety guards, and silence handling."""

import asyncio
import time

import httpx2
import pytest
from anvaya_voice.agent import create_local_session
from anvaya_voice.backend import MockBackendClient
from anvaya_voice.backend.interface import (
    AvailableSlot,
    BackendOperationResult,
    SlotAvailabilityQuery,
)
from anvaya_voice.backend.openapi_adapter import (
    OpenAPIBackendAdapter,
    _escalation_reason_code_for,
)
from anvaya_voice.config import (
    BackendConfig,
    ConfigurationError,
    GeminiConfig,
    LiveKitConfig,
    SpeechConfig,
    VoiceAgentConfig,
)
from anvaya_voice.journey import JourneyState
from anvaya_voice.livekit_runner import (
    _end_call_on_shutdown,
    _handle_livekit_user_turn,
    _shutdown_end_reason,
    resolve_livekit_pipeline_spec,
)
from anvaya_voice.providers.base import LOW_CONFIDENCE_STT_PREFIX, STTTranscript
from anvaya_voice.providers.llm import MockLLMProvider
from anvaya_voice.providers.stt import MockSTTProvider
from anvaya_voice.providers.tts import MockTTSProvider
from anvaya_voice.session import SessionState, VoiceSession
from anvaya_voice.tools import (
    AnvayaToolExecutor,
    SafetyOverrideBlockedError,
    build_livekit_tool_handlers,
)


def test_livekit_pipeline_spec_validates_providers_and_rejects_mocks() -> None:
    # Reject mock STT in live LiveKit room
    cfg_mock_stt = VoiceAgentConfig(
        mode="livekit",
        livekit=LiveKitConfig(url="wss://lk.example", api_key="k", api_secret="s"),
        gemini=GeminiConfig(api_key="gkey"),
        speech=SpeechConfig(stt_provider="mock", tts_provider="cartesia", cartesia_api_key="ckey"),
    )
    with pytest.raises(ConfigurationError, match="ANVAYA_STT_PROVIDER=mock"):
        resolve_livekit_pipeline_spec(cfg_mock_stt)

    # Valid Deepgram + Cartesia + Gemini spec
    cfg_valid = VoiceAgentConfig(
        mode="livekit",
        livekit=LiveKitConfig(url="wss://lk.example", api_key="k", api_secret="s"),
        gemini=GeminiConfig(api_key="gkey", model="gemini-2.5-flash"),
        speech=SpeechConfig(
            stt_provider="deepgram",
            deepgram_api_key="dkey",
            tts_provider="cartesia",
            cartesia_api_key="ckey",
        ),
    )
    spec = resolve_livekit_pipeline_spec(cfg_valid)
    assert spec.stt_provider == "deepgram"
    assert spec.tts_provider == "cartesia"
    assert spec.allow_interruptions is True


def test_tool_executor_enforces_deterministic_safety_and_confirmation() -> None:
    backend = MockBackendClient()
    executor = AnvayaToolExecutor(backend=backend, session_id="tool-sess-1")

    # Unconfirmed action must be rejected
    unconfirmed = asyncio.run(
        executor.execute_confirmed_action(
            action_type="book_appointment",
            payload={"department": "Cardiology"},
            explicit_confirmation=False,
        )
    )
    assert unconfirmed.accepted is False
    assert unconfirmed.status_label == "CONFIRMATION_REQUIRED"

    # Trigger deterministic safety ESCALATE
    safety_res = asyncio.run(executor.evaluate_turn_safety("I have severe chest pain"))
    assert safety_res.decision == "ESCALATE"

    # Routine tools are now blocked (LLM cannot override deterministic safety)
    with pytest.raises(SafetyOverrideBlockedError):
        asyncio.run(executor.check_availability(department="Cardiology"))

    # Escalation succeeds and records structured handoff
    esc_res = asyncio.run(
        executor.escalate_to_human(
            reason="clinical_red_flag",
            patient_request="I have severe chest pain",
        )
    )
    assert esc_res.accepted is True
    assert len(backend.recorded_handoffs) == 1


def test_verified_appointment_context_is_grounded_cached_and_call_scoped() -> None:
    class _VerifiedHistoryBackend(MockBackendClient):
        def __init__(self, patient_id: str, appointments: list[dict[str, str]]) -> None:
            super().__init__()
            self.patient_id = patient_id
            self.appointments = appointments
            self.history_reads = 0

        async def verify_patient(self, *, verification_id: str, otp_code: str):
            return BackendOperationResult(
                accepted=True,
                status_label="VERIFIED",
                message="Patient identity verified",
                details={
                    "patient_id": self.patient_id,
                    "preferred_language": "kn",
                },
            )

        async def list_verified_appointments(self):
            self.history_reads += 1
            return BackendOperationResult(
                accepted=True,
                status_label="appointments_listed",
                message=f"Found {len(self.appointments)} appointment(s)",
                details={"appointments": self.appointments},
            )

    appointments = [
        {
            "appointment_id": f"appointment-{index}",
            "booking_reference": f"ANV-{index}",
            "doctor_name": f"Dr. Example {index}",
            "department_name": "Cardiology",
            "start_time": f"2026-12-{index:02d}T10:00:00Z",
            "status": "CONFIRMED",
            "preparation_instructions": "not part of verification context",
        }
        for index in range(1, 7)
    ]
    backend = _VerifiedHistoryBackend("patient-one", appointments)
    executor = AnvayaToolExecutor(backend=backend, session_id="appointment-context-one")
    handlers = {handler.__name__: handler for handler in build_livekit_tool_handlers(executor)}

    async def verify_and_read() -> tuple[dict, dict]:
        verified = await handlers["verify_patient_otp"](
            verification_id="verification-one",
            otp_code="123456",
        )
        history = await handlers["list_patient_appointments"]()
        return verified, history

    verified, history = asyncio.run(verify_and_read())
    assert executor.preferred_language == "kn"
    assert executor.active_language == "kn"
    context = verified["details"]["appointment_history"]
    assert context["loaded"] is True
    assert len(context["appointments"]) == 5
    assert context["appointments"][0]["booking_reference"] == "ANV-1"
    assert set(context["appointments"][0]) == {
        "booking_reference",
        "doctor_name",
        "department_name",
        "start_time",
        "status",
    }
    assert len(history["details"]["appointments"]) == 5
    assert history["details"]["appointments"][0]["appointment_id"] == "appointment-1"
    assert "preparation_instructions" not in history["details"]["appointments"][0]
    assert backend.history_reads == 1

    empty_backend = _VerifiedHistoryBackend("patient-two", [])
    empty_executor = AnvayaToolExecutor(
        backend=empty_backend,
        session_id="appointment-context-two",
    )
    empty_handlers = {
        handler.__name__: handler for handler in build_livekit_tool_handlers(empty_executor)
    }
    empty_result = asyncio.run(
        empty_handlers["verify_patient_otp"](
            verification_id="verification-two",
            otp_code="654321",
        )
    )
    assert empty_result["details"]["appointment_history"] == {
        "loaded": True,
        "appointments": [],
    }
    assert empty_backend.history_reads == 1


def test_livekit_appointment_changes_require_verified_selection_slots_and_confirmation() -> None:
    class _AppointmentBackend(MockBackendClient):
        def __init__(self) -> None:
            super().__init__()
            self.appointments: list[dict[str, str]] = [
                {
                    "appointment_id": "appointment-one",
                    "booking_reference": "ANV-ONE",
                    "doctor_name": "Dr. Rao",
                    "department_name": "Cardiology",
                    "start_time": "2026-12-10T10:00:00Z",
                    "status": "CONFIRMED",
                    "preparation_instructions": "never sent to the model",
                },
                {
                    "appointment_id": "appointment-two",
                    "booking_reference": "ANV-TWO",
                    "doctor_name": "Dr. Iyer",
                    "department_name": "Orthopedics",
                    "start_time": "2026-12-11T11:00:00Z",
                    "status": "CONFIRMED",
                },
            ]
            self.available = True
            self.fail_mutation = False
            self.history_reads = 0

        async def verify_patient(self, *, verification_id: str, otp_code: str):
            return BackendOperationResult(
                accepted=True,
                status_label="VERIFIED",
                message="Verified",
                details={"patient_id": "patient-one"},
            )

        async def list_verified_appointments(self):
            self.history_reads += 1
            return BackendOperationResult(
                accepted=True,
                status_label="appointments_listed",
                message="History loaded",
                details={"appointments": [dict(item) for item in self.appointments]},
            )

        async def check_availability(self, query: SlotAvailabilityQuery):
            return BackendOperationResult(
                accepted=True,
                status_label="available",
                message="Availability loaded",
                details={
                    "available_slots": [
                        AvailableSlot(
                            slot_id="slot-next",
                            consultation_type="IN_PERSON",
                            doctor_name="Dr. Rao",
                            department_name="Cardiology",
                            start_time="2026-12-12T10:00:00+05:30",
                            available=self.available,
                        )
                    ]
                },
            )

        async def submit_confirmed_action(
            self,
            action_type: str,
            payload: dict,
            *,
            idempotency_key: str | None = None,
        ):
            if self.fail_mutation:
                return BackendOperationResult(
                    accepted=False,
                    status_label="BACKEND_UNAVAILABLE",
                    message="Backend could not complete the appointment change.",
                    is_mock=True,
                )
            result = await super().submit_confirmed_action(
                action_type,
                payload,
                idempotency_key=idempotency_key,
            )
            if action_type == "cancel_appointment":
                next(
                    item
                    for item in self.appointments
                    if item["appointment_id"] == payload["appointment_id"]
                )["status"] = "CANCELLED"
            elif action_type == "reschedule_appointment":
                appointment = next(
                    item
                    for item in self.appointments
                    if item["appointment_id"] == payload["appointment_id"]
                )
                appointment["status"] = "RESCHEDULED"
                appointment["start_time"] = "2026-12-12T10:00:00+05:30"
            return result

    async def verify(executor: AnvayaToolExecutor) -> None:
        result = await executor.verify_patient(
            verification_id="verification-one",
            otp_code="123456",
        )
        assert result.accepted

    unverified = AnvayaToolExecutor(
        backend=MockBackendClient(),
        session_id="unverified-change",
    )
    unverified_result = asyncio.run(
        unverified.execute_confirmed_action(
            action_type="cancel_appointment",
            payload={"appointment_id": "appointment-one"},
            explicit_confirmation=True,
        )
    )
    assert unverified_result.status_label == "VERIFICATION_REQUIRED"

    cancel_backend = _AppointmentBackend()
    cancel_executor = AnvayaToolExecutor(
        backend=cancel_backend,
        session_id="cancel-change",
    )
    asyncio.run(verify(cancel_executor))
    cancel_payload = {
        "appointment_id": "appointment-two",
        "reason": "Caller requested cancellation",
    }

    blocked_selection = asyncio.run(
        cancel_executor.execute_confirmed_action(
            action_type="cancel_appointment",
            payload=cancel_payload,
            explicit_confirmation=True,
        )
    )
    assert blocked_selection.status_label == "APPOINTMENT_SELECTION_REQUIRED"
    cancel_executor.observe_caller_utterance("the second appointment")
    staged_cancel = asyncio.run(
        cancel_executor.execute_confirmed_action(
            action_type="cancel_appointment",
            payload=cancel_payload,
            explicit_confirmation=True,
        )
    )
    assert staged_cancel.status_label == "CONFIRMATION_REQUIRED"
    cancel_executor.mark_confirmation_prompt_completed(
        staged_cancel.details["action_fingerprint"]
    )
    cancel_executor.observe_caller_utterance("no")
    assert cancel_executor.pending_action_confirmation is None
    assert cancel_backend.recorded_actions == []

    cancel_executor.observe_caller_utterance("the second appointment")
    staged_cancel = asyncio.run(
        cancel_executor.execute_confirmed_action(
            action_type="cancel_appointment",
            payload=cancel_payload,
            explicit_confirmation=True,
        )
    )
    cancel_executor.mark_confirmation_prompt_completed(
        staged_cancel.details["action_fingerprint"]
    )
    cancel_executor.observe_caller_utterance("yes")
    cancelled = asyncio.run(
        cancel_executor.execute_confirmed_action(
            action_type="cancel_appointment",
            payload=cancel_payload,
            explicit_confirmation=True,
        )
    )
    assert cancelled.accepted is True
    assert cancelled.details["appointment_history_refreshed"] is True
    assert cancelled.details["updated_appointment"]["status"] == "CANCELLED"
    assert len(cancel_backend.recorded_actions) == 1
    duplicate_cancel = asyncio.run(
        cancel_executor.execute_confirmed_action(
            action_type="cancel_appointment",
            payload=cancel_payload,
            explicit_confirmation=True,
        )
    )
    assert duplicate_cancel.status_label == "DUPLICATE_ACTION"
    assert len(cancel_backend.recorded_actions) == 1

    reschedule_backend = _AppointmentBackend()
    reschedule_executor = AnvayaToolExecutor(
        backend=reschedule_backend,
        session_id="reschedule-change",
    )
    asyncio.run(verify(reschedule_executor))
    reschedule_payload = {
        "appointment_id": "appointment-one",
        "new_slot_id": "slot-next",
    }
    reschedule_executor.observe_caller_utterance("the first appointment")
    reschedule_backend.available = False
    availability = asyncio.run(
        reschedule_executor.check_availability(
            department="Cardiology",
            preferred_date="2026-12-12",
        )
    )
    assert availability.accepted
    unavailable = asyncio.run(
        reschedule_executor.execute_confirmed_action(
            action_type="reschedule_appointment",
            payload=reschedule_payload,
            explicit_confirmation=True,
        )
    )
    assert unavailable.status_label == "SLOT_NOT_OFFERED"
    assert reschedule_backend.recorded_actions == []

    reschedule_backend.available = True
    asyncio.run(
        reschedule_executor.check_availability(
            department="Cardiology",
            preferred_date="2026-12-12",
        )
    )
    staged_reschedule = asyncio.run(
        reschedule_executor.execute_confirmed_action(
            action_type="reschedule_appointment",
            payload=reschedule_payload,
            explicit_confirmation=True,
        )
    )
    assert staged_reschedule.status_label == "CONFIRMATION_REQUIRED"
    reschedule_executor.mark_confirmation_prompt_completed(
        staged_reschedule.details["action_fingerprint"]
    )
    reschedule_executor.observe_caller_utterance("yes, confirm")
    rescheduled = asyncio.run(
        reschedule_executor.execute_confirmed_action(
            action_type="reschedule_appointment",
            payload=reschedule_payload,
            explicit_confirmation=True,
        )
    )
    assert rescheduled.accepted is True
    assert rescheduled.details["appointment_history_refreshed"] is True
    assert rescheduled.details["updated_appointment"]["status"] == "RESCHEDULED"
    assert len(reschedule_backend.recorded_actions) == 1

    failing_backend = _AppointmentBackend()
    failing_backend.fail_mutation = True
    failing_executor = AnvayaToolExecutor(
        backend=failing_backend,
        session_id="failed-reschedule",
    )
    asyncio.run(verify(failing_executor))
    asyncio.run(
        failing_executor.check_availability(
            department="Cardiology",
            preferred_date="2026-12-12",
        )
    )
    failing_executor.observe_caller_utterance("the first appointment")
    staged_failure = asyncio.run(
        failing_executor.execute_confirmed_action(
            action_type="reschedule_appointment",
            payload=reschedule_payload,
            explicit_confirmation=True,
        )
    )
    failing_executor.mark_confirmation_prompt_completed(
        staged_failure.details["action_fingerprint"]
    )
    failing_executor.observe_caller_utterance("yes")
    failed = asyncio.run(
        failing_executor.execute_confirmed_action(
            action_type="reschedule_appointment",
            payload=reschedule_payload,
            explicit_confirmation=True,
        )
    )
    assert failed.accepted is False
    assert failed.details["escalation_recorded"] is True
    assert failing_backend.recorded_actions == []
    assert len(failing_backend.recorded_handoffs) == 1


def test_silence_timeout_prompts_then_escalates() -> None:
    session = create_local_session(VoiceAgentConfig(), session_id="silence-sess-1")

    escalated_1, chunks_1 = asyncio.run(session.handle_silence_timeout())
    assert escalated_1 is False
    assert len(chunks_1) >= 1

    escalated_2, chunks_2 = asyncio.run(session.handle_silence_timeout())
    assert escalated_2 is True
    assert len(chunks_2) >= 1
    assert session.state == SessionState.ESCALATED
    assert session.context.journey_state == JourneyState.ESCALATION


def test_livekit_tool_handlers_complete_set_and_safe_error_wrappers() -> None:
    backend = MockBackendClient()
    executor = AnvayaToolExecutor(backend=backend, session_id="lk-tools-1")
    handlers = {fn.__name__: fn for fn in build_livekit_tool_handlers(executor)}

    expected_names = {
        "discover_departments",
        "discover_doctors",
        "check_slot_availability",
        "lookup_patient",
        "start_patient_verification",
        "verify_patient_otp",
        "register_new_patient",
        "list_patient_appointments",
        "book_appointment",
        "reschedule_appointment",
        "cancel_appointment",
        "lookup_hospital_knowledge",
        "send_appointment_notification",
        "escalate_to_human_staff",
    }
    assert expected_names == set(handlers)

    init_res = asyncio.run(executor.initialize_call(external_call_sid="lk-tools-1"))
    assert init_res.accepted is True

    avail = asyncio.run(handlers["check_slot_availability"](department="Cardiology"))
    assert avail["accepted"] is True

    esc_safety = asyncio.run(executor.evaluate_turn_safety("I have severe chest pain"))
    assert esc_safety.decision == "ESCALATE"

    blocked_book = asyncio.run(
        handlers["book_appointment"](
            slot_id="88888888-8888-8888-8888-888888888801",
            consultation_type="IN_PERSON",
            explicit_confirmation=True,
        )
    )
    assert blocked_book["accepted"] is False
    assert blocked_book["status"] == "SAFETY_ESCALATED"

    end_res = asyncio.run(executor.end_call())
    assert end_res.accepted is True


def test_mutating_livekit_tools_require_a_confirmed_caller_turn() -> None:
    backend = MockBackendClient()
    executor = AnvayaToolExecutor(backend=backend, session_id="confirm-sess-1")
    payload = {"slot_id": "slot-1", "consultation_type": "IN_PERSON"}

    staged = asyncio.run(
        executor.execute_confirmed_action(
            action_type="book_appointment",
            payload=payload,
            explicit_confirmation=True,
        )
    )
    assert staged.accepted is False
    assert staged.status_label == "CONFIRMATION_REQUIRED"
    assert backend.recorded_actions == []

    repeated_without_caller_confirmation = asyncio.run(
        executor.execute_confirmed_action(
            action_type="book_appointment",
            payload=payload,
            explicit_confirmation=True,
        )
    )
    assert repeated_without_caller_confirmation.accepted is False
    assert backend.recorded_actions == []

    # Affirmative turn before spoken confirmation prompt completes must fail closed
    executor.observe_caller_utterance("yes, please")
    before_prompt_done = asyncio.run(
        executor.execute_confirmed_action(
            action_type="book_appointment",
            payload=payload,
            explicit_confirmation=True,
        )
    )
    assert before_prompt_done.accepted is False
    assert before_prompt_done.status_label == "CONFIRMATION_REQUIRED"
    assert backend.recorded_actions == []

    # Once spoken confirmation prompt completion is verified, caller confirmation authorizes booking
    fingerprint = before_prompt_done.details["action_fingerprint"]
    executor.mark_confirmation_prompt_completed(fingerprint)
    executor.observe_caller_utterance("yes, please")
    committed = asyncio.run(
        executor.execute_confirmed_action(
            action_type="book_appointment",
            payload=payload,
            explicit_confirmation=True,
        )
    )
    assert committed.accepted is True
    assert [action for action, _ in backend.recorded_actions] == ["book_appointment"]


def test_livekit_safety_runs_before_reply_and_records_without_claiming_transfer() -> None:
    class _SpeechSession:
        def __init__(self) -> None:
            self.messages: list[str] = []

        def say(self, text: str, *, allow_interruptions: bool) -> None:
            self.messages.append(text)

    backend = MockBackendClient()
    executor = AnvayaToolExecutor(backend=backend, session_id="safety-sess-1")
    session = _SpeechSession()
    from livekit.agents import StopResponse

    with pytest.raises(StopResponse):
        asyncio.run(
            _handle_livekit_user_turn(
                executor,
                session,
                "I have severe chest pain.",
            )
        )

    assert executor.safety_escalated is True
    assert len(backend.recorded_handoffs) == 1
    assert "recording" in session.messages[0].casefold()
    assert "transfer" not in session.messages[0].casefold()
    assert _shutdown_end_reason("room disconnected") == "CALLER_HANGUP"
    assert _shutdown_end_reason("worker shutdown timeout") == "SYSTEM_TIMEOUT"
    assert _shutdown_end_reason("job crashed") == "CALL_DROPPED"


def test_safety_service_outage_fails_closed_and_shutdown_ends_call() -> None:
    class _FailingSafetyBackend(MockBackendClient):
        async def evaluate_safety(self, session_id: str, utterance: str):
            raise RuntimeError("local test outage")

    class _SpeechSession:
        def __init__(self) -> None:
            self.messages: list[str] = []

        def say(self, text: str, *, allow_interruptions: bool) -> None:
            self.messages.append(text)

    class _EndCallExecutor:
        def __init__(self) -> None:
            self.end_call_args = None

        async def end_call(self, *, end_reason: str, duration_seconds: int):
            self.end_call_args = (end_reason, duration_seconds)
            return BackendOperationResult(
                accepted=True,
                status_label="ENDED",
                message="Ended",
            )

    backend = _FailingSafetyBackend()
    executor = AnvayaToolExecutor(backend=backend, session_id="safety-outage-1")
    session = _SpeechSession()
    from livekit.agents import StopResponse

    with pytest.raises(StopResponse):
        asyncio.run(_handle_livekit_user_turn(executor, session, "I need an appointment."))
    assert executor.safety_escalated is True
    assert len(backend.recorded_handoffs) == 1
    assert "does not connect" in session.messages[0]

    end_executor = _EndCallExecutor()
    asyncio.run(
        _end_call_on_shutdown(
            end_executor,
            shutdown_reason="room disconnected",
            call_started_at=time.monotonic() - 3,
        )
    )
    assert end_executor.end_call_args[0] == "CALLER_HANGUP"
    assert end_executor.end_call_args[1] >= 1


def test_escalation_reason_is_preserved_in_backend_contract() -> None:
    assert _escalation_reason_code_for("medical_safety_deflection").value == "CLINICAL_RED_FLAG"
    assert _escalation_reason_code_for("caller_requested_human").value == "EXPLICIT_HUMAN_REQUEST"
    assert _escalation_reason_code_for("safety_service_unavailable").value == "SYSTEM_UNAVAILABLE"


def test_openapi_adapter_handles_timeouts_and_unavailable_backend_safely() -> None:
    def timeout_handler(req: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("simulated timeout", request=req)

    def connect_handler(req: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("simulated outage", request=req)

    cfg = BackendConfig(
        mode="live",
        base_url="http://127.0.0.1:8000/api/v1",
        service_jwt_secret="test-only-ephemeral-secret-at-least-32-bytes",
        hospital_id="11111111-1111-1111-1111-111111111111",
        branch_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
    )

    timeout_adapter = OpenAPIBackendAdapter(
        cfg,
        async_httpx_client=httpx2.AsyncClient(
            base_url=cfg.base_url,
            transport=httpx2.MockTransport(timeout_handler),
        ),
    )
    res_timeout = asyncio.run(timeout_adapter.lookup_knowledge("visiting hours"))
    assert res_timeout.accepted is False
    assert res_timeout.status_label == "BACKEND_TIMEOUT"

    outage_adapter = OpenAPIBackendAdapter(
        cfg,
        async_httpx_client=httpx2.AsyncClient(
            base_url=cfg.base_url,
            transport=httpx2.MockTransport(connect_handler),
        ),
    )
    safety_outage = asyncio.run(outage_adapter.evaluate_safety("s1", "hello"))
    assert safety_outage.decision == "ESCALATE"
    assert safety_outage.reason == "backend_unavailable"


def test_voice_session_live_adapter_starts_and_ends_call_session() -> None:
    import json

    calls_seen: list[str] = []

    def handler(req: httpx2.Request) -> httpx2.Response:
        if req.url.path.endswith("/calls") and req.method == "POST":
            calls_seen.append("POST:/calls")
            return httpx2.Response(
                201,
                headers={"Content-Type": "application/json"},
                content=json.dumps({
                    "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                    "hospital_id": "11111111-1111-1111-1111-111111111111",
                    "branch_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                    "external_call_sid": "local-sess-1",
                    "status": "ACTIVE",
                    "journey_id": "44444444-4444-4444-4444-444444444444",
                    "journey_state": "CALL_STARTED",
                    "is_patient_verified": False,
                    "language": "en",
                    "started_at": "2026-12-01T10:00:00Z",
                }).encode("utf-8"),
            )
        if req.url.path.endswith("/end") and req.method == "POST":
            calls_seen.append("POST:/calls/end")
            return httpx2.Response(
                200,
                headers={"Content-Type": "application/json"},
                content=json.dumps({
                    "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                    "hospital_id": "11111111-1111-1111-1111-111111111111",
                    "branch_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                    "external_call_sid": "local-sess-1",
                    "status": "ENDED",
                    "journey_id": "44444444-4444-4444-4444-444444444444",
                    "journey_state": "CALL_STARTED",
                    "is_patient_verified": False,
                    "language": "en",
                    "started_at": "2026-12-01T10:00:00Z",
                }).encode("utf-8"),
            )
        return httpx2.Response(404, json={})

    adapter = OpenAPIBackendAdapter(
        BackendConfig(
            mode="live",
            base_url="http://127.0.0.1:8000/api/v1",
            service_jwt_secret="test-only-ephemeral-secret-at-least-32-bytes",
            hospital_id="11111111-1111-1111-1111-111111111111",
            branch_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
            fallback_did_number="+918040001100",
        ),
        async_httpx_client=httpx2.AsyncClient(
            base_url="http://127.0.0.1:8000/api/v1",
            transport=httpx2.MockTransport(handler),
        ),
    )
    sess = VoiceSession(
        session_id="local-sess-1",
        stt=MockSTTProvider(),
        tts=MockTTSProvider(),
        llm=MockLLMProvider(),
        backend=adapter,
    )
    asyncio.run(sess.start())
    assert adapter.call_id is not None
    asyncio.run(sess.close())
    assert calls_seen == ["POST:/calls", "POST:/calls/end"]


def test_low_confidence_livekit_transcript_cannot_trigger_routine_tools() -> None:
    class _SpySession:
        def __init__(self) -> None:
            self.said: list[str] = []

        def say(self, text: str, *, allow_interruptions: bool, add_to_chat_ctx: bool = True):
            self.said.append(text)

    backend = MockBackendClient()
    executor = AnvayaToolExecutor(backend=backend, session_id="low-confidence-turn")
    session = _SpySession()
    from livekit.agents import StopResponse

    with pytest.raises(StopResponse):
        asyncio.run(
            _handle_livekit_user_turn(
                executor,
                session,
                f"{LOW_CONFIDENCE_STT_PREFIX}book an appointment",
            )
        )

    assert executor.consecutive_unclear_turns == 1
    assert session.said
    assert backend.recorded_actions == []


@pytest.mark.parametrize(
    ("marker", "expected_reason"),
    [
        ("emergency", "unclear_speech_possible_emergency"),
        ("human", "caller_requested_human"),
    ],
)
def test_low_confidence_safety_markers_escalate_without_forwarding_transcript(
    marker: str,
    expected_reason: str,
) -> None:
    class _SpySession:
        def __init__(self) -> None:
            self.said: list[str] = []

        def say(self, text: str, *, allow_interruptions: bool, add_to_chat_ctx: bool = True):
            self.said.append(text)

    backend = MockBackendClient()
    executor = AnvayaToolExecutor(backend=backend, session_id="unclear-escalation")
    session = _SpySession()
    from livekit.agents import StopResponse

    with pytest.raises(StopResponse):
        asyncio.run(
            _handle_livekit_user_turn(
                executor,
                session,
                f"{LOW_CONFIDENCE_STT_PREFIX}{marker}",
            )
        )

    assert len(backend.recorded_handoffs) == 1
    assert backend.recorded_handoffs[0].reason == expected_reason
    assert backend.recorded_actions == []
    assert session.said


def test_voice_session_confidence_gate_blocks_confirmation_and_action() -> None:
    from anvaya_voice.conversation import PendingAction

    class _LowConfidenceSTT(MockSTTProvider):
        async def transcribe_audio(self, audio_bytes: bytes, *, language_hint=None):
            return STTTranscript(
                text="yes",
                language_hint="en",
                confidence=0.1,
                is_mock=False,
            )

    backend = MockBackendClient()
    session = VoiceSession(
        session_id="uncertain-confirmation",
        stt=_LowConfidenceSTT(),
        tts=MockTTSProvider(),
        llm=MockLLMProvider(),
        backend=backend,
    )
    pending = PendingAction(
        action_type="book_appointment",
        summary="Cardiology tomorrow",
        payload={"slot_id": "synthetic-slot"},
    )
    session.conversation.set_pending_action(pending)

    result, _chunks = asyncio.run(session.process_audio_turn(b"synthetic audio"))

    assert result.confirmed_action is None
    assert session.context.pending_action is pending
    assert backend.recorded_actions == []


def test_openapi_adapter_correlates_existing_call_and_requests_escalation_transfer() -> None:
    import json

    requests_seen: list[tuple[str, str, dict]] = []

    def handler(req: httpx2.Request) -> httpx2.Response:
        body = json.loads(req.content.decode("utf-8")) if req.content else {}
        requests_seen.append((req.method, req.url.path, body))
        if req.url.path.endswith("/calls") and req.method == "POST":
            return httpx2.Response(
                200,
                headers={"Content-Type": "application/json"},
                content=json.dumps({
                    "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                    "hospital_id": "11111111-1111-1111-1111-111111111111",
                    "branch_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                    "external_call_sid": "wh-call-sid-1",
                    "status": "ACTIVE",
                    "journey_id": "44444444-4444-4444-4444-444444444444",
                    "journey_state": "CALL_STARTED",
                    "is_patient_verified": False,
                    "language": "en",
                    "started_at": "2026-12-01T10:00:00Z",
                }).encode("utf-8"),
            )
        if req.url.path.endswith("/escalations") and req.method == "POST":
            return httpx2.Response(
                201,
                headers={"Content-Type": "application/json"},
                content=json.dumps({
                    "escalation_id": "55555555-5555-5555-5555-555555555555",
                    "hospital_id": "11111111-1111-1111-1111-111111111111",
                    "branch_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
                    "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                    "journey_id": "44444444-4444-4444-4444-444444444444",
                    "is_patient_verified": False,
                    "status": "OPEN",
                    "reason_code": "CLINICAL_RED_FLAG",
                    "severity": "CRITICAL",
                    "summary": "Chest tightness",
                    "recommended_next_action": "Emergency handoff",
                    "created_at": "2026-12-01T10:01:00Z",
                    "transfer_state": "STAFF_NOTIFIED",
                }).encode("utf-8"),
            )
        if req.url.path.endswith("/telephony/escalations/55555555-5555-5555-5555-555555555555/transfer") and req.method == "POST":
            return httpx2.Response(
                200,
                headers={"Content-Type": "application/json"},
                content=json.dumps({
                    "escalation_id": "55555555-5555-5555-5555-555555555555",
                    "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                    "transfer_state": "TRANSFER_FAILED",
                    "destination_type": "EMERGENCY_DESK",
                    "failure_reason": "No human transfer destination configured.",
                    "fallback_instructions": "Instruct caller to call hospital reception.",
                }).encode("utf-8"),
            )
        return httpx2.Response(404, json={})

    adapter = OpenAPIBackendAdapter(
        BackendConfig(
            mode="live",
            base_url="http://127.0.0.1:8000/api/v1",
            service_jwt_secret="test-only-ephemeral-secret-at-least-32-bytes",
            hospital_id="11111111-1111-1111-1111-111111111111",
            branch_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        ),
        async_httpx_client=httpx2.AsyncClient(
            base_url="http://127.0.0.1:8000/api/v1",
            transport=httpx2.MockTransport(handler),
        ),
    )
    executor = AnvayaToolExecutor(backend=adapter, session_id="anvaya-call-lk-corr")

    init_res = asyncio.run(
        executor.initialize_call(
            external_call_sid="anvaya-call-lk-corr",
            dialed_number="+918040001100",
            provider_call_sid="wh-call-sid-1",
            sip_call_id="sip-cid-corr-1",
            livekit_room_name="anvaya-call-lk-corr",
        )
    )
    assert init_res.accepted is True
    assert init_res.details["attached_existing"] is True

    handoff_res = asyncio.run(
        executor.escalate_to_human(
            reason="clinical_red_flag",
            patient_request="Severe chest pain",
        )
    )
    assert handoff_res.accepted is True
    assert handoff_res.details["transfer_state"] == "TRANSFER_FAILED"
    assert handoff_res.details["transfer_completed"] is False
    assert requests_seen[0][2]["provider_call_sid"] == "wh-call-sid-1"
    assert requests_seen[0][2]["sip_call_id"] == "sip-cid-corr-1"
    assert requests_seen[2][1].endswith(
        "/telephony/escalations/55555555-5555-5555-5555-555555555555/transfer"
    )
    assert requests_seen[2][2]["destination_type"] == "EMERGENCY_DESK"


