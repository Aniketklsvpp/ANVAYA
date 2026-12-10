"""Outage and recovery regression tests (Section 3 & Section 10)."""

import asyncio
import json
from uuid import UUID

import httpx2
import pytest
from anvaya_voice.agent import create_local_session
from anvaya_voice.backend.openapi_adapter import OpenAPIBackendAdapter
from anvaya_voice.config import BackendConfig, ConfigurationError, VoiceAgentConfig
from anvaya_voice.conversation import ConversationContext, ConversationManager
from anvaya_voice.journey import JourneyState
from anvaya_voice.livekit_runner import run_livekit_worker
from anvaya_voice.providers.base import LLMProvider, STTProvider, TTSProvider
from anvaya_voice.session import SessionState

HOSPITAL_ID = "11111111-1111-1111-1111-111111111111"
BRANCH_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
CALL_ID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
CALL_2 = "3fa85f64-5717-4562-b3fc-2c963f66afa7"
JOURNEY_ID = "44444444-4444-4444-4444-444444444444"
PATIENT_ID = "77777777-7777-4444-4444-777777777777"
SLOT_ID = "88888888-8888-8888-8888-888888888888"
VERIF_ID = "55555555-5555-5555-5555-555555555555"
TEST_SECRET = "test-only-ephemeral-secret-at-least-32-bytes"


class FailingLLM(LLMProvider):
    provider_name = "failing_llm"
    is_live_service = True

    async def generate(self, messages, *, system_instruction="", temperature=0.3):
        raise RuntimeError("Gemini API timeout")


class FailingSTT(STTProvider):
    provider_name = "failing_stt"
    is_live_service = True

    async def transcribe_audio(self, audio_bytes: bytes, *, language_hint: str | None = None):
        raise RuntimeError("STT stream disconnected")


class FailingTTS(TTSProvider):
    provider_name = "failing_tts"
    is_live_service = True

    async def synthesize(self, text: str, *, language: str = "en"):
        raise RuntimeError("TTS synthesis unavailable")
        yield  # pragma: no cover

    async def cancel_active_synthesis(self) -> None:
        return None


def test_livekit_unconfigured_fails_clearly() -> None:
    with pytest.raises(ConfigurationError, match="Missing LiveKit credentials"):
        run_livekit_worker(VoiceAgentConfig(mode="livekit"))


def test_gemini_outage_does_not_confirm_booking_and_preserves_safety_escalation() -> None:
    ctx = ConversationContext(session_id="outage-llm-1")
    mgr = ConversationManager(llm=FailingLLM(), context=ctx)

    with pytest.raises(RuntimeError, match="Gemini API timeout"):
        asyncio.run(mgr.handle_user_utterance("I want to book Cardiology"))

    # Emergency red flag still escalates deterministically even if LLM is down
    res = asyncio.run(mgr.handle_user_utterance("I have severe chest pain"))
    assert res.escalate_to_human is True
    assert res.journey_state == JourneyState.ESCALATION


def test_backend_unavailable_and_timeout_raise_without_false_booking() -> None:
    def connect_err(_req: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("Backend unreachable")

    def timeout_err(_req: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("Backend timed out")

    for err_fn, expected_status in (
        (connect_err, "BACKEND_UNAVAILABLE"),
        (timeout_err, "BACKEND_TIMEOUT"),
    ):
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
                transport=httpx2.MockTransport(err_fn),
            ),
        )
        adapter.call_id = UUID(CALL_ID)
        adapter.verification_token = "vt_active"
        adapter.verified_call_id = UUID(CALL_ID)

        res = asyncio.run(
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
        assert res.accepted is False
        assert res.status_label == expected_status
        assert res.is_mock is False
        assert "appointment_id" not in res.details


def test_duplicate_booking_disconnect_expiry_and_reconnection_fresh_verification() -> None:
    seen_keys: list[str] = []
    active_call = CALL_ID
    allow_booking = True

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.endswith("/appointments") and request.method == "POST":
            if not allow_booking:
                return httpx2.Response(
                    403,
                    headers={"Content-Type": "application/json"},
                    content=json.dumps({
                        "error": {
                            "code": "PATIENT_NOT_VERIFIED",
                            "message": "Verification expired.",
                            "request_id": active_call,
                            "timestamp": "2026-12-01T00:00:00Z",
                        }
                    }).encode("utf-8"),
                )
            key = request.headers.get("Idempotency-Key", "")
            seen_keys.append(key)
            if len(seen_keys) == 1 or active_call == CALL_2:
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
                        "request_id": active_call,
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
        if path.endswith("/calls"):
            return httpx2.Response(
                201,
                headers={"Content-Type": "application/json"},
                content=json.dumps({
                    "call_id": CALL_2,
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": BRANCH_ID,
                    "external_call_sid": "lk-recon",
                    "status": "ACTIVE",
                    "journey_id": JOURNEY_ID,
                    "journey_state": "CALL_STARTED",
                    "is_patient_verified": False,
                    "language": "en",
                    "started_at": "2026-12-01T09:10:00Z",
                }).encode("utf-8"),
            )
        if path.endswith("/patients/verification/verify"):
            return httpx2.Response(
                200,
                headers={"Content-Type": "application/json"},
                content=json.dumps({
                    "verified": True,
                    "patient_id": PATIENT_ID,
                    "journey_id": JOURNEY_ID,
                    "journey_state": "VERIFIED",
                    "resumed_existing_journey": True,
                    "verification_token": "vt_recon_fresh",
                    "expires_at": "2026-12-01T09:40:00Z",
                }).encode("utf-8"),
            )
        if request.method == "GET" and path.endswith(f"/patients/{PATIENT_ID}"):
            return httpx2.Response(
                200,
                headers={"Content-Type": "application/json"},
                content=json.dumps({
                    "patient_id": PATIENT_ID,
                    "hospital_id": HOSPITAL_ID,
                    "mrn": "SYNTHETIC-MRN-1002",
                    "full_name": "Synthetic Patient",
                    "phone_number": "+910000000002",
                    "preferred_language": "en",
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
    assert asyncio.run(adapter.submit_confirmed_action("book_appointment", payload, idempotency_key="idem-1")).accepted is True

    # Duplicate booking returns 409 DUPLICATE_APPOINTMENT
    dup = asyncio.run(adapter.submit_confirmed_action("book_appointment", payload, idempotency_key="idem-1"))
    assert dup.accepted is False and dup.status_label == "DUPLICATE_APPOINTMENT"

    # Verification expiry clears token
    allow_booking = False
    exp_res = asyncio.run(adapter.submit_confirmed_action("book_appointment", payload))
    assert exp_res.accepted is False and exp_res.status_label == "PATIENT_NOT_VERIFIED"
    assert adapter.verification_token is None

    # Patient disconnects -> CALL_DROPPED
    adapter.verification_token = "vt_active"
    adapter.verified_call_id = UUID(CALL_ID)
    asyncio.run(adapter.end_call(end_reason="CALL_DROPPED", duration_seconds=30))
    assert adapter.verification_token is None

    # Reconnection -> fresh verification -> booking succeeds
    active_call = CALL_2
    allow_booking = True
    asyncio.run(adapter.start_call(external_call_sid="lk-recon", dialed_number="+918040001100"))
    assert asyncio.run(adapter.verify_patient(verification_id=VERIF_ID, otp_code="123456")).accepted is True
    assert asyncio.run(adapter.submit_confirmed_action("book_appointment", {**payload, "call_id": CALL_2})).accepted is True


def test_stt_and_tts_failures_and_barge_in_recovery() -> None:
    with pytest.raises(RuntimeError, match="STT stream disconnected"):
        asyncio.run(FailingSTT().transcribe_audio(b"audio"))

    async def _run_tts() -> None:
        async for _ in FailingTTS().synthesize("hello"):
            pass

    with pytest.raises(RuntimeError, match="TTS synthesis unavailable"):
        asyncio.run(_run_tts())

    session = create_local_session(VoiceAgentConfig(), session_id="outage-speech-1")
    asyncio.run(session.start())
    session.state = SessionState.SPEAKING
    asyncio.run(session.handle_barge_in())
    assert session.state == SessionState.INTERRUPTED

    r1, _ = asyncio.run(session.process_text_turn(""))
    assert r1.escalate_to_human is False
    r2, _ = asyncio.run(session.process_text_turn(""))
    assert r2.escalate_to_human is True
    assert session.state == SessionState.ESCALATED


def test_kannada_kanglish_emergency_escalates_when_backend_raises_outage() -> None:
    class FailingSafetyBackend:
        async def start_call(self, external_call_sid: str, dialed_number: str):
            raise RuntimeError("unreachable")

        async def end_call(self, call_id: str, reason: str) -> None:
            return None

        async def evaluate_safety(self, session_id: str, text: str):
            raise RuntimeError("Safety endpoint timeout")

        async def submit_handoff(self, summary):
            raise RuntimeError("unreachable")

    mgr = ConversationManager(
        llm=FailingLLM(),
        context=ConversationContext(session_id="outage-kn-1"),
        backend=FailingSafetyBackend(),  # type: ignore[arg-type]
    )
    res_kn = asyncio.run(mgr.handle_user_utterance("ನನಗೆ ಎದೆ ನೋವು ಇದೆ, ಉಸಿರಾಡಲು ಕಷ್ಟ ಆಗುತ್ತಿದೆ"))
    assert res_kn.escalate_to_human is True
    assert res_kn.medical_safety_triggered is True
    assert res_kn.journey_state == JourneyState.ESCALATION

    res_kang = asyncio.run(
        ConversationManager(
            llm=FailingLLM(),
            context=ConversationContext(session_id="outage-kang-1"),
            backend=FailingSafetyBackend(),  # type: ignore[arg-type]
        ).handle_user_utterance("usiradoke aagtilla")
    )
    assert res_kang.escalate_to_human is True
    assert res_kang.medical_safety_triggered is True
