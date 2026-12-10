"""Tests for VoiceSession lifecycle, barge-in handling, and MockBackendClient."""

import asyncio

import pytest
from anvaya_voice.agent import create_local_session, run_livekit_worker
from anvaya_voice.backend import HandoffSummary, JourneyState, MockBackendClient
from anvaya_voice.backend.interface import BackendOperationResult
from anvaya_voice.config import BackendConfig, ConfigurationError, VoiceAgentConfig
from anvaya_voice.conversation import ConversationTopic, PendingAction
from anvaya_voice.providers.tts import MockTTSProvider
from anvaya_voice.session import CallInitializationError, SessionState


def test_session_start_barge_in_and_confirmed_action() -> None:
    session = create_local_session(VoiceAgentConfig(), session_id="test-sess-1")
    assert isinstance(session.backend, MockBackendClient)

    chunks = asyncio.run(session.start())
    assert len(chunks) >= 1
    assert session.state == SessionState.LISTENING

    # Simulate barge-in while speaking
    session.state = SessionState.SPEAKING
    asyncio.run(session.handle_barge_in())
    assert session.state == SessionState.INTERRUPTED
    assert session.context.last_turn_interrupted is True
    assert isinstance(session.tts, MockTTSProvider)
    assert session.tts.cancelled_count >= 1

    # Stage an action and confirm it
    action = PendingAction(
        action_type="book_appointment",
        summary="Orthopedics at 4 PM",
        payload={"department": "Orthopedics"},
    )
    session.conversation.set_pending_action(action)
    turn_result, _ = asyncio.run(session.process_text_turn("yes confirm"))
    assert turn_result.confirmed_action is not None
    assert len(session.backend.recorded_actions) == 1
    assert session.backend.recorded_actions[0][0] == "book_appointment"

    # Replaying same idempotency key does not duplicate recorded action
    replay_res = asyncio.run(
        session.backend.submit_confirmed_action(
            "book_appointment",
            {"department": "Orthopedics"},
            idempotency_key=action.idempotency_key,
        )
    )
    assert replay_res.status_label == "mock_idempotent_replay"
    assert len(session.backend.recorded_actions) == 1

    asyncio.run(session.close())
    assert session.state == SessionState.CLOSED


def test_session_human_handoff_records_structured_summary() -> None:
    session = create_local_session(VoiceAgentConfig(), session_id="test-sess-2")
    turn_result, _ = asyncio.run(session.process_text_turn("Transfer me to human staff"))
    assert turn_result.escalate_to_human is True
    assert session.state == SessionState.ESCALATED
    assert len(session.backend.recorded_handoffs) == 1
    handoff = session.backend.recorded_handoffs[0]
    assert isinstance(handoff, HandoffSummary)
    assert handoff.session_id == "test-sess-2"
    assert handoff.journey_state == JourneyState.ESCALATION


def test_verification_required_before_patient_records() -> None:
    session = create_local_session(VoiceAgentConfig(), session_id="test-sess-3")
    turn_result, _ = asyncio.run(session.process_text_turn("Tell me my lab report results"))
    assert turn_result.topic == ConversationTopic.VERIFICATION_REQUIRED
    assert turn_result.journey_state == JourneyState.IDENTIFICATION_REQUIRED


def test_repeated_unclear_audio_escalates_instead_of_looping() -> None:
    session = create_local_session(VoiceAgentConfig(), session_id="test-sess-4")
    r1, _ = asyncio.run(session.process_text_turn("   "))
    assert r1.topic == ConversationTopic.CLARIFICATION
    assert r1.escalate_to_human is False

    r2, _ = asyncio.run(session.process_text_turn(""))
    assert r2.escalate_to_human is True
    assert r2.topic == ConversationTopic.HUMAN_ESCALATION
    assert session.state == SessionState.ESCALATED


def test_livekit_worker_fails_clearly_without_credentials() -> None:
    cfg = VoiceAgentConfig()
    with pytest.raises(ConfigurationError, match="Missing LiveKit credentials"):
        run_livekit_worker(cfg)


def test_local_text_simulation_cannot_create_a_live_pstn_call() -> None:
    cfg = VoiceAgentConfig(
        backend=BackendConfig(
            mode="live",
            base_url="http://127.0.0.1:8000/api/v1",
            service_jwt_secret="test-only-secret-at-least-32-bytes",
        )
    )
    with pytest.raises(ConfigurationError, match="cannot create a PSTN call session"):
        create_local_session(cfg)


def test_live_call_start_rejection_does_not_greet_or_leave_session_active() -> None:
    class _RejectedResolverBackend:
        is_mock_client = False
        hospital_id = None
        dialed_number = "+918040001100"
        call_id = None

        async def resolve_hospital_context(self, *, did_number: str):
            return BackendOperationResult(
                accepted=False,
                status_label="UNKNOWN_TENANT",
                message="Routing rejected",
            )

        async def start_call(self, **kwargs):
            raise AssertionError("Call start must not follow rejected routing.")

    session = create_local_session(VoiceAgentConfig(), session_id="rejected-call")
    session.backend = _RejectedResolverBackend()

    with pytest.raises(CallInitializationError, match="UNKNOWN_TENANT"):
        asyncio.run(session.start())
    assert session.state == SessionState.CLOSED
    assert session.tts.cancelled_count == 0
