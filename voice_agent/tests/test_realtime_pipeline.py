"""Tests for LiveKit pipeline spec, AnvayaToolExecutor safety guards, and silence handling."""

import asyncio
import httpx2
import pytest

from anvaya_voice.agent import create_local_session
from anvaya_voice.backend import MockBackendClient
from anvaya_voice.backend.openapi_adapter import OpenAPIBackendAdapter
from anvaya_voice.config import (
    BackendConfig,
    ConfigurationError,
    GeminiConfig,
    LiveKitConfig,
    SpeechConfig,
    VoiceAgentConfig,
)
from anvaya_voice.journey import JourneyState
from anvaya_voice.livekit_runner import resolve_livekit_pipeline_spec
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
        "evaluate_safety",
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

    esc_safety = asyncio.run(handlers["evaluate_safety"](utterance="I have severe chest pain"))
    assert esc_safety["decision"] == "ESCALATE"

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

