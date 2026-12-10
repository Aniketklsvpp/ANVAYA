"""Call session lifecycle service."""

from typing import Any, cast
from uuid import UUID

from fastapi import status
from sqlalchemy import select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import ActorType, CallStatus, JourneyState, RealtimeEventType
from app.core.exceptions import AppError
from app.core.idempotency import IdempotencyService, compute_request_hash
from app.dashboard.events import default_event_broker, persist_realtime_event
from app.database.base import utcnow
from app.models.journey import CallSession, JourneyEvent, PatientJourney
from app.models.patient import VerificationSession
from app.models.tenant import Branch, Hospital
from app.schemas.calls import CallSessionResponse, EndCallRequest, StartCallRequest


def _to_call_response(call: CallSession, journey: PatientJourney) -> CallSessionResponse:
    return CallSessionResponse(
        call_id=call.id,
        hospital_id=call.hospital_id,
        branch_id=call.branch_id,
        external_call_sid=call.external_call_sid,
        status=CallStatus(call.status),
        journey_id=journey.id,
        journey_state=JourneyState(journey.current_state),
        is_patient_verified=call.is_patient_verified,
        verified_patient_id=call.verified_patient_id,
        language=call.language,
        started_at=call.started_at,
        ended_at=call.ended_at,
    )


async def start_call_session(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None,
    payload: StartCallRequest,
    actor_id: str,
    idempotency_key: str | None = None,
) -> tuple[int, dict]:
    """Start a call session and initialize a CALL_STARTED patient journey."""
    req_hash = compute_request_hash(payload.model_dump(mode="json"))
    if idempotency_key:
        existing = await IdempotencyService.get_existing(
            db,
            hospital_id=hospital_id,
            endpoint_key="POST:/calls",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if existing:
            return existing

    # Verify tenant hospital (and optional branch) exist
    hosp = (await db.execute(select(Hospital).where(Hospital.id == hospital_id, Hospital.is_active.is_(True)))).scalar_one_or_none()
    if hosp is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Hospital not found.")

    if branch_id is not None:
        br = (
            await db.execute(
                select(Branch).where(Branch.id == branch_id, Branch.hospital_id == hospital_id)
            )
        ).scalar_one_or_none()
        if br is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Branch not found for hospital.")

    # Check duplicate external_call_sid
    dup = (
        await db.execute(
            select(CallSession).where(
                CallSession.hospital_id == hospital_id,
                CallSession.external_call_sid == payload.external_call_sid,
            )
        )
    ).scalar_one_or_none()
    if dup is not None:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "CALL_ALREADY_EXISTS",
            "Call session with this external_call_sid already exists.",
        )

    journey = PatientJourney(
        hospital_id=hospital_id,
        branch_id=branch_id,
        current_state=JourneyState.CALL_STARTED.value,
        checkpoint={"language": payload.language, "channel": payload.channel.value},
    )
    db.add(journey)
    await db.flush()

    # Caller ID is stored ONLY as unverified metadata; is_patient_verified is ALWAYS False
    call = CallSession(
        hospital_id=hospital_id,
        branch_id=branch_id,
        journey_id=journey.id,
        external_call_sid=payload.external_call_sid,
        channel=payload.channel.value,
        caller_number=payload.caller_number,
        dialed_number=payload.dialed_number,
        language=payload.language,
        status=CallStatus.ACTIVE.value,
        is_patient_verified=False,
        verified_patient_id=None,
    )
    db.add(call)
    await db.flush()

    journey.active_call_id = call.id
    db.add(
        JourneyEvent(
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=call.id,
            from_state=None,
            to_state=JourneyState.CALL_STARTED.value,
            actor_type=ActorType.VOICE_AGENT.value,
            actor_id=actor_id,
            reason="Inbound call session started",
        )
    )
    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=call.id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="CALL_STARTED",
        resource_type="call_session",
        resource_id=str(call.id),
        metadata={"channel": payload.channel.value, "journey_id": str(journey.id)},
    )

    published_evt = await persist_realtime_event(
        db,
        hospital_id=hospital_id,
        branch_id=branch_id,
        event_type=RealtimeEventType.CALL_STARTED,
        payload={
            "call_id": str(call.id),
            "journey_id": str(journey.id),
            "channel": payload.channel.value,
            "language": payload.language,
        },
    )

    resp_dict = _to_call_response(call, journey).model_dump(mode="json")
    if idempotency_key:
        IdempotencyService.store(
            db,
            hospital_id=hospital_id,
            endpoint_key="POST:/calls",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=status.HTTP_201_CREATED,
            response_body=resp_dict,
        )
    await db.commit()
    default_event_broker.fan_out(published_evt)
    return status.HTTP_201_CREATED, resp_dict


async def get_call_session(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    call_id: UUID,
) -> CallSessionResponse:
    res = await db.execute(
        select(CallSession, PatientJourney)
        .join(PatientJourney, CallSession.journey_id == PatientJourney.id)
        .where(CallSession.id == call_id, CallSession.hospital_id == hospital_id)
    )
    row = res.first()
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Call session not found.")
    call, journey = row
    return _to_call_response(call, journey)


async def end_call_session(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    call_id: UUID,
    payload: EndCallRequest,
    actor_id: str,
) -> CallSessionResponse:
    stmt = (
        select(CallSession, PatientJourney)
        .join(PatientJourney, CallSession.journey_id == PatientJourney.id)
        .where(CallSession.id == call_id, CallSession.hospital_id == hospital_id)
    )
    if db.get_bind().dialect.name == "postgresql":
        stmt = stmt.with_for_update(of=CallSession)
    res = await db.execute(stmt)
    row = res.first()
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Call session not found.")
    call, journey = row

    if call.status != CallStatus.ACTIVE.value:
        if (
            call.end_reason == payload.end_reason.value
            and call.duration_seconds == payload.duration_seconds
            and call.summary_note == payload.summary_note
        ):
            return _to_call_response(call, journey)
        raise AppError(status.HTTP_409_CONFLICT, "CALL_ALREADY_ENDED", "Call session has already ended.")

    now = utcnow()
    call.status = (
        CallStatus.TRANSFERRED.value
        if payload.end_reason.value == "TRANSFERRED_TO_HUMAN"
        else CallStatus.DROPPED.value
        if payload.end_reason.value == "CALL_DROPPED"
        else CallStatus.ENDED.value
    )
    call.end_reason = payload.end_reason.value
    call.duration_seconds = payload.duration_seconds
    call.summary_note = payload.summary_note
    call.ended_at = now

    checkpoint = dict(journey.checkpoint or {})
    checkpoint["last_call_end_reason"] = payload.end_reason.value
    checkpoint["last_call_ended_at"] = now.isoformat()
    if payload.summary_note:
        checkpoint["last_call_summary"] = payload.summary_note
    journey.checkpoint = checkpoint

    # Revoke active verification tokens issued for this call so ended calls cannot access PHI
    await db.execute(
        update(VerificationSession)
        .where(
            VerificationSession.hospital_id == hospital_id,
            VerificationSession.call_id == call.id,
            VerificationSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=call.id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="CALL_ENDED",
        resource_type="call_session",
        resource_id=str(call.id),
        metadata={"end_reason": payload.end_reason.value, "journey_state": journey.current_state},
    )

    published_evt = await persist_realtime_event(
        db,
        hospital_id=hospital_id,
        branch_id=call.branch_id,
        event_type=RealtimeEventType.CALL_ENDED,
        payload={
            "call_id": str(call.id),
            "journey_id": str(journey.id),
            "status": call.status,
            "end_reason": payload.end_reason.value,
        },
    )

    await db.commit()
    default_event_broker.fan_out(published_evt)
    await db.refresh(call)
    await db.refresh(journey)
    return _to_call_response(call, journey)


async def update_call_language(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    call_id: UUID,
    language: str,
    actor_id: str,
    journey_id: UUID | None = None,
) -> bool:
    """Atomically update active CallSession.language without altering verification or journey state.

    Returns False without modifying unrelated or completed calls.
    """
    now = utcnow()
    stmt = (
        update(CallSession)
        .where(
            CallSession.id == call_id,
            CallSession.hospital_id == hospital_id,
            CallSession.status == CallStatus.ACTIVE.value,
        )
        .values(language=language, updated_at=now)
    )
    res = cast(CursorResult[Any], await db.execute(stmt))
    if res.rowcount != 1:
        await db.rollback()
        return False

    journey_filter = (
        (PatientJourney.id == journey_id) | (PatientJourney.active_call_id == call_id)
        if journey_id is not None
        else (PatientJourney.active_call_id == call_id)
    )
    journeys = (
        await db.execute(
            select(PatientJourney).where(
                PatientJourney.hospital_id == hospital_id,
                journey_filter,
            )
        )
    ).scalars().all()
    for journey in journeys:
        checkpoint = dict(journey.checkpoint or {})
        checkpoint["language"] = language
        journey.checkpoint = checkpoint

    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=call_id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="CALL_LANGUAGE_UPDATED",
        resource_type="call_session",
        resource_id=str(call_id),
        metadata={"language": language},
    )
    await db.commit()
    return True
