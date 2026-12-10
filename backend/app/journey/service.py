"""Persistent 15-state patient-journey orchestration and transition enforcement."""

from typing import Any, cast
from uuid import UUID

from fastapi import status
from sqlalchemy import select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import ActorType, JourneyState, RealtimeEventType
from app.core.dependencies import VerifiedPatientContext
from app.core.exceptions import AppError
from app.dashboard.events import default_event_broker, persist_realtime_event
from app.database.base import utcnow
from app.journey.state_machine import get_allowed_next_states, is_valid_transition
from app.models.journey import CallSession, JourneyEvent, PatientJourney
from app.schemas.journey import (
    JourneyHistoryResponse,
    JourneyResponse,
    JourneyTransitionRecord,
    JourneyTransitionRequest,
)

_PHI_SENSITIVE_CHECKPOINT_KEYS = {"patient_name", "phone_number", "mrn", "date_of_birth", "email"}


def _sanitize_checkpoint(checkpoint: dict | None, is_verified: bool) -> dict:
    data = dict(checkpoint or {})
    if is_verified:
        return data
    return {k: v for k, v in data.items() if k not in _PHI_SENSITIVE_CHECKPOINT_KEYS}


def to_journey_response(
    journey: PatientJourney,
    *,
    is_verified: bool,
) -> JourneyResponse:
    state = JourneyState(journey.current_state)
    prev = JourneyState(journey.previous_state) if journey.previous_state else None
    return JourneyResponse(
        journey_id=journey.id,
        hospital_id=journey.hospital_id,
        branch_id=journey.branch_id,
        patient_id=journey.patient_id if is_verified else None,
        active_call_id=journey.active_call_id,
        current_state=state,
        previous_state=prev,
        intent=journey.intent,
        allowed_next_states=get_allowed_next_states(state),
        checkpoint=_sanitize_checkpoint(journey.checkpoint, is_verified),
        updated_at=journey.updated_at,
    )


async def _load_journey(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    journey_id: UUID,
) -> PatientJourney:
    res = await db.execute(
        select(PatientJourney).where(
            PatientJourney.id == journey_id,
            PatientJourney.hospital_id == hospital_id,
        )
    )
    journey = res.scalar_one_or_none()
    if journey is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient journey not found.")
    return journey


async def get_journey(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    journey_id: UUID,
    verified_ctx: VerifiedPatientContext | None,
) -> JourneyResponse:
    journey = await _load_journey(db, hospital_id=hospital_id, journey_id=journey_id)
    is_verified = bool(
        verified_ctx
        and (
            verified_ctx.is_supervisor
            or (journey.patient_id is not None and verified_ctx.patient_id == journey.patient_id)
        )
    )
    return to_journey_response(journey, is_verified=is_verified)


async def apply_journey_transition(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    journey_id: UUID,
    call_id: UUID | None,
    target_state: JourneyState,
    actor_type: ActorType,
    actor_id: str,
    intent: str | None = None,
    reason: str | None = None,
    metadata: dict | None = None,
    internal_verified_grant: bool = False,
    internal_appointment_grant: bool = False,
    verified_ctx: VerifiedPatientContext | None = None,
) -> PatientJourney:
    """Validate and atomically commit a journey state transition with optimistic version check."""
    journey = await _load_journey(db, hospital_id=hospital_id, journey_id=journey_id)
    current = JourneyState(journey.current_state)

    if not is_valid_transition(current, target_state):
        raise AppError(
            status.HTTP_409_CONFLICT,
            "INVALID_STATE_TRANSITION",
            f"Transition from '{current}' to '{target_state}' is not permitted.",
            {
                "current_state": current,
                "target_state": target_state,
                "allowed_next_states": [s.value for s in get_allowed_next_states(current)],
            },
        )

    # Guard: cannot leave ESCALATION without supervisor role
    if current == JourneyState.ESCALATION and actor_type != ActorType.SUPERVISOR:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "INSUFFICIENT_ROLE",
            "Only supervisor staff may transition a journey out of ESCALATION.",
        )

    # Guard: cannot transition into VERIFIED via generic API without verification/registration grant
    if target_state == JourneyState.VERIFIED and not (
        internal_verified_grant or actor_type == ActorType.SUPERVISOR
    ):
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Transition to VERIFIED requires completing patient verification or registration.",
        )

    # Guard: cannot enter APPOINTMENT_CONFIRMED without atomic booking commit
    if target_state == JourneyState.APPOINTMENT_CONFIRMED and not internal_appointment_grant:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "INVALID_STATE_TRANSITION",
            "APPOINTMENT_CONFIRMED can only be entered via an explicit confirmed booking.",
        )

    # Guard: verified-only downstream operational states require active verification
    if target_state in {
        JourneyState.INTAKE_COMPLETED,
        JourneyState.IN_HOSPITAL_COORDINATION,
        JourneyState.FOLLOW_UP,
    }:
        session_verified = bool(
            internal_verified_grant
            or (
                verified_ctx
                and (
                    verified_ctx.is_supervisor
                    or (journey.patient_id is not None and verified_ctx.patient_id == journey.patient_id)
                )
            )
        )
        if not session_verified:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "PATIENT_NOT_VERIFIED",
                f"Transition to '{target_state}' requires a verified patient session.",
            )

    new_checkpoint = dict(journey.checkpoint or {})
    if target_state == JourneyState.ESCALATION:
        new_checkpoint["escalated_from_state"] = current.value
    if metadata:
        new_checkpoint.update(metadata)

    next_intent = intent if intent is not None else journey.intent
    expected_version = journey.version

    upd = (
        update(PatientJourney)
        .where(
            PatientJourney.id == journey.id,
            PatientJourney.hospital_id == hospital_id,
            PatientJourney.version == expected_version,
        )
        .values(
            previous_state=current.value,
            current_state=target_state.value,
            intent=next_intent,
            active_call_id=call_id or journey.active_call_id,
            checkpoint=new_checkpoint,
            version=expected_version + 1,
            updated_at=utcnow(),
        )
    )
    res = cast(CursorResult[Any], await db.execute(upd))
    if res.rowcount != 1:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "CONCURRENT_JOURNEY_MODIFICATION",
            "Journey state was modified concurrently; retry after fetching current state.",
        )

    await db.refresh(journey)

    event = JourneyEvent(
        hospital_id=hospital_id,
        journey_id=journey.id,
        call_id=call_id,
        from_state=current.value,
        to_state=target_state.value,
        actor_type=actor_type.value,
        actor_id=actor_id,
        reason=reason,
        metadata_json=metadata or {},
    )
    db.add(event)

    if target_state == JourneyState.ESCALATION or current == JourneyState.ESCALATION:
        record_audit_log(
            db,
            hospital_id=hospital_id,
            call_id=call_id,
            actor_type=actor_type,
            actor_id=actor_id,
            action=f"JOURNEY_{target_state.value}",
            resource_type="patient_journey",
            resource_id=str(journey.id),
            metadata={"from_state": current.value, "to_state": target_state.value, "reason": reason},
        )
    return journey


async def transition_journey_endpoint(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    journey_id: UUID,
    payload: JourneyTransitionRequest,
    actor_type: ActorType,
    actor_id: str,
    verified_ctx: VerifiedPatientContext | None,
) -> JourneyResponse:
    # Validate call_id belongs to this hospital
    call_res = await db.execute(
        select(CallSession).where(
            CallSession.id == payload.call_id,
            CallSession.hospital_id == hospital_id,
        )
    )
    call_session = call_res.scalar_one_or_none()
    if call_session is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Call session not found.")

    journey = await apply_journey_transition(
        db,
        hospital_id=hospital_id,
        journey_id=journey_id,
        call_id=payload.call_id,
        target_state=payload.target_state,
        actor_type=actor_type,
        actor_id=actor_id,
        intent=payload.intent,
        reason=payload.reason,
        metadata=payload.metadata,
        verified_ctx=verified_ctx,
    )
    published_evt = await persist_realtime_event(
        db,
        hospital_id=hospital_id,
        branch_id=journey.branch_id,
        event_type=RealtimeEventType.JOURNEY_TRANSITIONED,
        payload={
            "journey_id": str(journey.id),
            "call_id": str(payload.call_id),
            "from_state": journey.previous_state,
            "to_state": journey.current_state,
            "intent": journey.intent,
        },
    )
    await db.commit()
    default_event_broker.fan_out(published_evt)
    await db.refresh(journey)

    is_verified = bool(
        verified_ctx
        and (
            verified_ctx.is_supervisor
            or (journey.patient_id is not None and verified_ctx.patient_id == journey.patient_id)
        )
    )
    return to_journey_response(journey, is_verified=is_verified)


async def get_journey_history(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    journey_id: UUID,
) -> JourneyHistoryResponse:
    await _load_journey(db, hospital_id=hospital_id, journey_id=journey_id)
    events = (
        await db.execute(
            select(JourneyEvent)
            .where(
                JourneyEvent.hospital_id == hospital_id,
                JourneyEvent.journey_id == journey_id,
            )
            .order_by(JourneyEvent.occurred_at.asc())
        )
    ).scalars().all()

    return JourneyHistoryResponse(
        journey_id=journey_id,
        transitions=[
            JourneyTransitionRecord(
                transition_id=e.id,
                call_id=e.call_id,
                from_state=JourneyState(e.from_state) if e.from_state else None,
                to_state=JourneyState(e.to_state),
                actor_type=ActorType(e.actor_type),
                reason=e.reason,
                occurred_at=e.occurred_at,
            )
            for e in events
        ],
    )
