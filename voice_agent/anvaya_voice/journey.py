"""Canonical 15-state Patient-Journey model aligned with contracts/openapi.yaml."""

from __future__ import annotations

from collections.abc import Iterable
from enum import Enum


class JourneyState(str, Enum):
    """Canonical 15 patient-journey states owned by the backend state machine."""

    CALL_STARTED = "CALL_STARTED"
    INTENT_IDENTIFIED = "INTENT_IDENTIFIED"
    IDENTIFICATION_REQUIRED = "IDENTIFICATION_REQUIRED"
    VERIFICATION_PENDING = "VERIFICATION_PENDING"
    VERIFIED = "VERIFIED"
    REGISTRATION_IN_PROGRESS = "REGISTRATION_IN_PROGRESS"
    INTAKE_COMPLETED = "INTAKE_COMPLETED"
    APPOINTMENT_SELECTION = "APPOINTMENT_SELECTION"
    APPOINTMENT_CONFIRMED = "APPOINTMENT_CONFIRMED"
    PREPARATION_PENDING = "PREPARATION_PENDING"
    PREPARATION_COMPLETED = "PREPARATION_COMPLETED"
    IN_HOSPITAL_COORDINATION = "IN_HOSPITAL_COORDINATION"
    FOLLOW_UP = "FOLLOW_UP"
    ESCALATION = "ESCALATION"
    COMPLETED = "COMPLETED"


class InvalidJourneyTransitionError(ValueError):
    """Raised when a local state transition violates docs/architecture.md guards."""


VALID_JOURNEY_TRANSITIONS: dict[JourneyState, frozenset[JourneyState]] = {
    JourneyState.CALL_STARTED: frozenset({
        JourneyState.INTENT_IDENTIFIED,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    }),
    JourneyState.INTENT_IDENTIFIED: frozenset({
        JourneyState.IDENTIFICATION_REQUIRED,
        JourneyState.APPOINTMENT_SELECTION,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    }),
    JourneyState.IDENTIFICATION_REQUIRED: frozenset({
        JourneyState.VERIFICATION_PENDING,
        JourneyState.REGISTRATION_IN_PROGRESS,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    }),
    JourneyState.VERIFICATION_PENDING: frozenset({
        JourneyState.VERIFIED,
        JourneyState.IDENTIFICATION_REQUIRED,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    }),
    JourneyState.REGISTRATION_IN_PROGRESS: frozenset({
        JourneyState.VERIFIED,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    }),
    JourneyState.VERIFIED: frozenset({
        JourneyState.INTAKE_COMPLETED,
        JourneyState.APPOINTMENT_SELECTION,
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.FOLLOW_UP,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    }),
    JourneyState.INTAKE_COMPLETED: frozenset({
        JourneyState.APPOINTMENT_SELECTION,
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    }),
    JourneyState.APPOINTMENT_SELECTION: frozenset({
        JourneyState.APPOINTMENT_CONFIRMED,
        JourneyState.IDENTIFICATION_REQUIRED,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    }),
    JourneyState.APPOINTMENT_CONFIRMED: frozenset({
        JourneyState.PREPARATION_PENDING,
        JourneyState.PREPARATION_COMPLETED,
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    }),
    JourneyState.PREPARATION_PENDING: frozenset({
        JourneyState.PREPARATION_COMPLETED,
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    }),
    JourneyState.PREPARATION_COMPLETED: frozenset({
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    }),
    JourneyState.IN_HOSPITAL_COORDINATION: frozenset({
        JourneyState.FOLLOW_UP,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    }),
    JourneyState.FOLLOW_UP: frozenset({
        JourneyState.APPOINTMENT_SELECTION,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    }),
    JourneyState.ESCALATION: frozenset({
        JourneyState.VERIFIED,
        JourneyState.APPOINTMENT_SELECTION,
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.COMPLETED,
    }),
    JourneyState.COMPLETED: frozenset(),
}


def validate_transition(
    current: JourneyState,
    target: JourneyState,
    *,
    allowed_override: Iterable[JourneyState] | None = None,
) -> JourneyState:
    """Validate a transition against backend-allowed states or canonical rules."""
    if current == target:
        return target
    allowed = (
        frozenset(allowed_override)
        if allowed_override is not None
        else VALID_JOURNEY_TRANSITIONS[current]
    )
    if target not in allowed:
        raise InvalidJourneyTransitionError(
            f"Illegal journey transition: {current.value} -> {target.value}"
        )
    return target

