"""Tests for the canonical 15-state patient-journey alignment and transitions."""

import asyncio

import pytest
from anvaya_voice.conversation import (
    ConversationContext,
    ConversationManager,
    PendingAction,
)
from anvaya_voice.journey import (
    VALID_JOURNEY_TRANSITIONS,
    InvalidJourneyTransitionError,
    JourneyState,
    validate_transition,
)
from anvaya_voice.providers.llm import MockLLMProvider


def test_all_15_canonical_states_present() -> None:
    expected = {
        "CALL_STARTED",
        "INTENT_IDENTIFIED",
        "IDENTIFICATION_REQUIRED",
        "VERIFICATION_PENDING",
        "VERIFIED",
        "REGISTRATION_IN_PROGRESS",
        "INTAKE_COMPLETED",
        "APPOINTMENT_SELECTION",
        "APPOINTMENT_CONFIRMED",
        "PREPARATION_PENDING",
        "PREPARATION_COMPLETED",
        "IN_HOSPITAL_COORDINATION",
        "FOLLOW_UP",
        "ESCALATION",
        "COMPLETED",
    }
    assert {s.value for s in JourneyState} == expected
    assert set(VALID_JOURNEY_TRANSITIONS.keys()) == set(JourneyState)


def test_valid_and_invalid_transitions() -> None:
    assert (
        validate_transition(JourneyState.CALL_STARTED, JourneyState.INTENT_IDENTIFIED)
        == JourneyState.INTENT_IDENTIFIED
    )
    assert (
        validate_transition(JourneyState.VERIFICATION_PENDING, JourneyState.VERIFIED)
        == JourneyState.VERIFIED
    )

    # Cannot skip OTP verification
    with pytest.raises(InvalidJourneyTransitionError):
        validate_transition(JourneyState.IDENTIFICATION_REQUIRED, JourneyState.VERIFIED)

    # Cannot transition out of COMPLETED
    with pytest.raises(InvalidJourneyTransitionError):
        validate_transition(JourneyState.COMPLETED, JourneyState.APPOINTMENT_SELECTION)


def test_escalation_interrupts_normal_workflow() -> None:
    ctx = ConversationContext(session_id="j-1", journey_state=JourneyState.APPOINTMENT_SELECTION)
    mgr = ConversationManager(llm=MockLLMProvider(), context=ctx)
    mgr.set_pending_action(
        PendingAction(action_type="book_appointment", summary="Cardiology 10 AM")
    )

    res = asyncio.run(mgr.handle_user_utterance("I have severe chest pain right now"))
    assert res.escalate_to_human is True
    assert res.journey_state == JourneyState.ESCALATION
    assert ctx.pending_action is None


def test_session_recovery_and_returning_patient_resumption() -> None:
    ctx = ConversationContext(session_id="j-2")
    mgr = ConversationManager(llm=MockLLMProvider(), context=ctx)

    # Reconcile authoritative backend state
    mgr.reconcile_backend_journey_state(
        JourneyState.PREPARATION_PENDING,
        allowed_next_states=(JourneyState.PREPARATION_COMPLETED, JourneyState.ESCALATION),
        journey_id="journey-uuid-123",
    )
    assert ctx.journey_state == JourneyState.PREPARATION_PENDING
    assert ctx.journey_id == "journey-uuid-123"
    assert mgr.transition_journey_state(JourneyState.PREPARATION_COMPLETED) == JourneyState.PREPARATION_COMPLETED

    # Returning patient on a new call: unverified until verified in this call
    mgr.restore_from_backend_checkpoint(
        journey_id="journey-uuid-123",
        journey_state=JourneyState.APPOINTMENT_CONFIRMED,
        is_patient_verified_this_call=False,
        verified_patient_ref="PT-999",
    )
    assert ctx.patient_verified is False
    assert ctx.verified_patient_ref is None
    assert ctx.journey_state == JourneyState.APPOINTMENT_CONFIRMED

