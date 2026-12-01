"""Canonical 15-state patient-journey transition matrix and guards."""

from app.common.enums import JourneyState

ALLOWED_TRANSITIONS: dict[JourneyState, tuple[JourneyState, ...]] = {
    JourneyState.CALL_STARTED: (
        JourneyState.INTENT_IDENTIFIED,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    ),
    JourneyState.INTENT_IDENTIFIED: (
        JourneyState.IDENTIFICATION_REQUIRED,
        JourneyState.APPOINTMENT_SELECTION,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    ),
    JourneyState.IDENTIFICATION_REQUIRED: (
        JourneyState.VERIFICATION_PENDING,
        JourneyState.REGISTRATION_IN_PROGRESS,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    ),
    JourneyState.VERIFICATION_PENDING: (
        JourneyState.VERIFIED,
        JourneyState.IDENTIFICATION_REQUIRED,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    ),
    JourneyState.REGISTRATION_IN_PROGRESS: (
        JourneyState.VERIFIED,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    ),
    JourneyState.VERIFIED: (
        JourneyState.INTAKE_COMPLETED,
        JourneyState.APPOINTMENT_SELECTION,
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.FOLLOW_UP,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    ),
    JourneyState.INTAKE_COMPLETED: (
        JourneyState.APPOINTMENT_SELECTION,
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    ),
    JourneyState.APPOINTMENT_SELECTION: (
        JourneyState.APPOINTMENT_CONFIRMED,
        JourneyState.IDENTIFICATION_REQUIRED,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    ),
    JourneyState.APPOINTMENT_CONFIRMED: (
        JourneyState.PREPARATION_PENDING,
        JourneyState.PREPARATION_COMPLETED,
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    ),
    JourneyState.PREPARATION_PENDING: (
        JourneyState.PREPARATION_COMPLETED,
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.ESCALATION,
        JourneyState.COMPLETED,
    ),
    JourneyState.PREPARATION_COMPLETED: (
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    ),
    JourneyState.IN_HOSPITAL_COORDINATION: (
        JourneyState.FOLLOW_UP,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    ),
    JourneyState.FOLLOW_UP: (
        JourneyState.APPOINTMENT_SELECTION,
        JourneyState.COMPLETED,
        JourneyState.ESCALATION,
    ),
    JourneyState.ESCALATION: (
        JourneyState.VERIFIED,
        JourneyState.APPOINTMENT_SELECTION,
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.COMPLETED,
    ),
    JourneyState.COMPLETED: (),
}


def get_allowed_next_states(state: JourneyState) -> list[JourneyState]:
    """Return allowed next states for a given canonical journey state."""
    return list(ALLOWED_TRANSITIONS[state])


def is_valid_transition(current: JourneyState, target: JourneyState) -> bool:
    """Return True if transitioning from current -> target is structurally valid."""
    return target in ALLOWED_TRANSITIONS[current]
