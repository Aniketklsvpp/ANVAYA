"""Outage and recovery regression tests (Section 10)."""

import asyncio
import json
from uuid import UUID

import httpx2
import pytest

from anvaya_voice.agent import create_local_session
from anvaya_voice.backend.openapi_adapter import OpenAPIBackendAdapter
from anvaya_voice.config import BackendConfig, ConfigurationError, VoiceAgentConfig
from anvaya_voice.conversation import ConversationContext, ConversationManager, PendingAction
from anvaya_voice.journey import JourneyState
from anvaya_voice.livekit_runner import run_livekit_worker
from anvaya_voice.providers.base import LLMMessage, LLMProvider
from anvaya_voice.providers.llm import MockLLMProvider
from anvaya_voice.session import SessionState

HOSPITAL_ID = "11111111-1111-1111-1111-111111111111"
BRANCH_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
CALL_ID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
JOURNEY_ID = "44444444-4444-4444-4444-444444444444"
PATIENT_ID = "77777777-7777-4444-4444-777777777777"
SLOT_ID = "88888888-8888-8888-8888-888888888888"
TEST_SECRET = "test-only-ephemeral-secret-at-least-32-bytes"


class FailingLLM(LLMProvider):
    provider_name = "failing_llm"
    is_live_service = True

    async def generate(self, messages, *, system_instruction="", temperature=0.3):
        raise RuntimeError("Gemini API timeout")


def test_livekit_unconfigured_fails_clearly() -> None:
    with pytest.raises(ConfigurationError, match="Missing LiveKit credentials"):
        run_livekit_worker(VoiceAgentConfig(mode="livekit"))


def test_gemini_outage_does_not_confirm_booking_and_preserves_safety_escalation() -> None:
    ctx = ConversationContext(session_id="outage-llm-1")
    mgr = ConversationManager(llm=FailingLLM(), context=ctx)

    # Routine LLM failure raises cleanly rather than fabricating confirmation
    with pytest.raises(RuntimeError, match="Gemini API timeout"):
        asyncio.run(mgr.handle_user_utterance("I want to book Cardiology"))

    # Emergency red flag still escalates deterministically even if LLM is down
    res = asyncio.run(mgr.handle_user_utterance("I have severe chest pain"))
    assert res.escalate_to_human is True
    assert res.journey_state == JourneyState.ESCALATION


def test_backend_outage_returns_error_without_false_booking() -> None:
    def failing_transport(_req: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("Backend unreachable")

    adapter = OpenAPIBackendAdapter(
        BackendConfig(
            mode="live",
            base_url="http://127.0.0.1:8000/api/v1",
            service_jwt_secret=TEST_SECRET,
            hospital_id=HOSPITAL_ID,
            branch_id=BRANCH_ID,
        ),
        async_httpx_client=httpx2.AsyncClient(
            base_url="http://127.0.0.1:8000/api/v1",
            transport=httpx2.MockTransport(failing_transport),
        ),
    )
    adapter.call_id = UUID(CALL_ID)
    adapter.verification_token = "vt_active"
    adapter.verified_call_id = UUID(CALL_ID)

    with pytest.raises(httpx2.ConnectError):
        asyncio.run(
            adapter.submit_confirmed_action(
                "book_appointment",
                {
                    "call_id": CALL_ID,
                    "journey_id": JOURNEY_ID,
                    "patient_id": PATIENT_ID,
                    "slot_id": SLOT_ID,
                    "consultation_type": "IN_PERSON",
                },
            )
        )


def test_duplicate_booking_idempotency_key_and_patient_disconnect_revocation() -> None:
    seen_keys: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.endswith("/appointments") and request.method == "POST":
            key = request.headers.get("Idempotency-Key", "")
            seen_keys.append(key)
            if len(seen_keys) == 1:
                return httpx2.Response(
                    201,
                    headers={"Content-Type": "application/json"},
                    content=json.dumps({
                        "appointment_id": "99999999-9999-9999-9999-999999999999",
                        "booking_reference": "ANV-3001",
                        "hospital_id": HOSPITAL_ID,
                        "branch_id": BRANCH_ID,
                        "patient_id": PATIENT_ID,
                        "doctor_id": "44444444-1111-1111-1111-111111111111",
                        "doctor_name": "Dr. Rao",
                        "department_id": "33333333-3333-3333-3333-333333333333",
                        "department_name": "Cardiology",
                        "slot_id": SLOT_ID,
                        "start_time": "2026-12-01T10:30:00Z",
                        "end_time": "2026-12-01T10:45:00Z",
                        "status": "CONFIRMED",
                        "consultation_type": "IN_PERSON",
                        "preparation_required": False,
                        "journey_state": "APPOINTMENT_CONFIRMED",
                    }).encode("utf-8"),
                )
            return httpx2.Response(
                409,
                headers={"Content-Type": "application/json"},
                content=json.dumps({
                    "error": {
                        "code": "DUPLICATE_APPOINTMENT",
                        "message": "Duplicate booking prevented.",
                        "request_id": CALL_ID,
                        "timestamp": "2026-12-01T00:00:00Z",
                    }
                }).encode("utf-8"),
            )
        if path.endswith("/end"):
            return httpx2.Response(
                200,
                headers={"Content-Type": "application/json"},
                content=json.dumps({
                    "call_id": CALL_ID,
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": BRANCH_ID,
                    "external_call_sid": "lk-drop",
                    "status": "DROPPED",
                    "journey_id": JOURNEY_ID,
                    "journey_state": "APPOINTMENT_SELECTION",
                    "is_patient_verified": False,
                    "language": "en",
                    "started_at": "2026-12-01T09:00:00Z",
                }).encode("utf-8"),
            )
        return httpx2.Response(404, json={})

    adapter = OpenAPIBackendAdapter(
        BackendConfig(
            mode="live",
            base_url="http://127.0.0.1:8000/api/v1",
            service_jwt_secret=TEST_SECRET,
            hospital_id=HOSPITAL_ID,
            branch_id=BRANCH_ID,
        ),
        async_httpx_client=httpx2.AsyncClient(
            base_url="http://127.0.0.1:8000/api/v1",
            transport=httpx2.MockTransport(handler),
        ),
    )
    adapter.call_id = UUID(CALL_ID)
    adapter.verification_token = "vt_active"
    adapter.verified_call_id = UUID(CALL_ID)

    payload = {
        "call_id": CALL_ID,
        "journey_id": JOURNEY_ID,
        "patient_id": PATIENT_ID,
        "slot_id": SLOT_ID,
        "consultation_type": "IN_PERSON",
    }
    first = asyncio.run(adapter.submit_confirmed_action("book_appointment", payload, idempotency_key="idem-fixed-1"))
    assert first.accepted is True

    second = asyncio.run(adapter.submit_confirmed_action("book_appointment", payload, idempotency_key="idem-fixed-1"))
    assert second.accepted is False
    assert second.status_label == "DUPLICATE_APPOINTMENT"
    assert seen_keys == ["idem-fixed-1", "idem-fixed-1"]

    # Patient disconnects -> CALL_DROPPED revokes verification token
    asyncio.run(adapter.end_call(end_reason="CALL_DROPPED", duration_seconds=30))
    assert adapter.verification_token is None
    assert adapter.verified_call_id is None


def test_stt_empty_and_tts_barge_in_recovery() -> None:
    session = create_local_session(VoiceAgentConfig(), session_id="outage-speech-1")
    asyncio.run(session.start())
    session.state = SessionState.SPEAKING
    asyncio.run(session.handle_barge_in())
    assert session.state == SessionState.INTERRUPTED

    # Repeated unclear STT input escalates cleanly
    r1, _ = asyncio.run(session.process_text_turn(""))
    assert r1.escalate_to_human is False
    r2, _ = asyncio.run(session.process_text_turn(""))
    assert r2.escalate_to_human is True
    assert session.state == SessionState.ESCALATED

