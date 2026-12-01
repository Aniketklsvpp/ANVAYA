"""Tests for LiveKit pipeline spec, AnvayaToolExecutor safety guards, and silence handling."""

import asyncio
import pytest

from anvaya_voice.agent import create_local_session
from anvaya_voice.backend import MockBackendClient
from anvaya_voice.config import (
    ConfigurationError,
    GeminiConfig,
    LiveKitConfig,
    SpeechConfig,
    VoiceAgentConfig,
)
from anvaya_voice.journey import JourneyState
from anvaya_voice.livekit_runner import resolve_livekit_pipeline_spec
from anvaya_voice.session import SessionState
from anvaya_voice.tools import AnvayaToolExecutor, SafetyOverrideBlockedError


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

