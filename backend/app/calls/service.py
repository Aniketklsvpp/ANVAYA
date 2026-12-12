"""Call session lifecycle and authoritative call-correlation service."""

from __future__ import annotations

from typing import Any, cast
from uuid import UUID

from fastapi import status
from sqlalchemy import or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import (
    ActorType,
    CallStatus,
    JourneyState,
    RealtimeEventType,
    TelephonyCallEventType,
)
from app.core.exceptions import AppError
from app.core.idempotency import IdempotencyService, compute_request_hash
from app.dashboard.events import default_event_broker, persist_realtime_event
from app.database.base import utcnow
from app.models.journey import CallSession, JourneyEvent, PatientJourney
from app.models.patient import VerificationSession
from app.models.telephony import TelephonyEvent
from app.models.tenant import Branch, Hospital
from app.schemas.calls import CallSessionResponse, EndCallRequest, StartCallRequest
from app.telephony.phone import extract_sip_identity, sanitize_caller_id, sanitize_dialed_number

_TERMINAL_TELEPHONY_EVENTS = (
    TelephonyCallEventType.CALL_ENDED.value,
    TelephonyCallEventType.CALL_INTERRUPTED.value,
    TelephonyCallEventType.CALL_TIMEOUT.value,
)


def _clean_opt(val: str | None) -> str | None:
    if val is None:
        return None
    cleaned = val.strip()
    return cleaned or None


def build_correlation_map(
    *,
    external_call_sid: str,
    provider_call_sid: str | None = None,
    sip_call_id: str | None = None,
    livekit_room_name: str | None = None,
) -> dict[str, str]:
    """Build canonical non-empty correlation aliases for a physical call."""
    out: dict[str, str] = {}
    ext = _clean_opt(external_call_sid)
    if ext:
        out["external_call_sid"] = ext
    if prov := _clean_opt(provider_call_sid):
        out["provider_call_sid"] = prov
    if sip := _clean_opt(sip_call_id):
        out["sip_call_id"] = sip
    if room := _clean_opt(livekit_room_name):
        out["livekit_room_name"] = room
    return out


async def find_correlated_call_session(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    correlation: dict[str, str],
) -> tuple[CallSession, PatientJourney] | None:
    """Resolve an existing CallSession within `hospital_id` matching any supplied alias.

    Raises `409 CALL_CORRELATION_CONFLICT` if the supplied identifiers point to multiple
    distinct call sessions or conflict with stored identifiers on the matched session.
    """
    alias_values = {v for v in correlation.values() if v}
    if not alias_values:
        return None

    matched_by_id: dict[UUID, tuple[CallSession, PatientJourney]] = {}

    # 1. Direct external_call_sid and TelephonyEvent correlation (works on all SQL backends)
    evt_call_ids = select(TelephonyEvent.call_id).where(
        TelephonyEvent.hospital_id == hospital_id,
        TelephonyEvent.call_id.is_not(None),
        TelephonyEvent.external_call_sid.in_(alias_values),
    )
    direct_rows = (
        await db.execute(
            select(CallSession, PatientJourney)
            .join(PatientJourney, CallSession.journey_id == PatientJourney.id)
            .where(
                CallSession.hospital_id == hospital_id,
                or_(
                    CallSession.external_call_sid.in_(alias_values),
                    CallSession.id.in_(evt_call_ids),
                ),
            )
        )
    ).all()
    for call, journey in direct_rows:
        matched_by_id[call.id] = (call, journey)

    # 2. Cross-alias lookup via journey.checkpoint["call_correlation"] (SQLite + PostgreSQL safe)
    recent_rows = (
        await db.execute(
            select(CallSession, PatientJourney)
            .join(PatientJourney, CallSession.journey_id == PatientJourney.id)
            .where(CallSession.hospital_id == hospital_id)
            .order_by(CallSession.started_at.desc())
            .limit(250)
        )
    ).all()
    for call, journey in recent_rows:
        if call.id in matched_by_id:
            continue
        stored = (journey.checkpoint or {}).get("call_correlation")
        if not isinstance(stored, dict):
            continue
        stored_aliases = {call.external_call_sid, *(str(v) for v in stored.values() if v)}
        if stored_aliases.intersection(alias_values):
            matched_by_id[call.id] = (call, journey)

    if not matched_by_id:
        return None

    if len(matched_by_id) > 1:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "CALL_CORRELATION_CONFLICT",
            "Supplied call identifiers refer to multiple distinct call sessions.",
        )

    existing_call, existing_journey = next(iter(matched_by_id.values()))
    stored_corr = dict((existing_journey.checkpoint or {}).get("call_correlation") or {})
    for key in ("provider_call_sid", "sip_call_id", "livekit_room_name"):
        existing_val = stored_corr.get(key)
        incoming_val = correlation.get(key)
        if existing_val and incoming_val and existing_val != incoming_val:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "CALL_CORRELATION_CONFLICT",
                f"Conflicting '{key}' for existing call session.",
            )
    return existing_call, existing_journey


async def has_terminal_telephony_event(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    correlation: dict[str, str],
) -> bool:
    """Return True if a terminal call event (CALL_ENDED/INTERRUPTED/TIMEOUT) is already recorded."""
    alias_values = {v for v in correlation.values() if v}
    if not alias_values:
        return False
    term = (
        await db.execute(
            select(TelephonyEvent.id)
            .where(
                TelephonyEvent.hospital_id == hospital_id,
                TelephonyEvent.external_call_sid.in_(alias_values),
                TelephonyEvent.event_type.in_(_TERMINAL_TELEPHONY_EVENTS),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    return term is not None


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


def merge_call_correlation_checkpoint(
    journey: PatientJourney,
    *,
    correlation: dict[str, str],
    raw_dialed_sip_host: str | None = None,
    caller_id_status: str | None = None,
) -> dict[str, Any]:
    checkpoint = dict(journey.checkpoint or {})
    existing_corr = dict(checkpoint.get("call_correlation") or {})
    for key in ("external_call_sid", "provider_call_sid", "sip_call_id", "livekit_room_name"):
        if key not in existing_corr and correlation.get(key):
            existing_corr[key] = correlation[key]
    checkpoint["call_correlation"] = existing_corr
    if raw_dialed_sip_host or caller_id_status:
        ident = dict(checkpoint.get("telephony_identity") or {})
        if raw_dialed_sip_host and "dialed_sip_host" not in ident:
            ident["dialed_sip_host"] = raw_dialed_sip_host
        if caller_id_status and ident.get("caller_id_status") in {None, "MISSING"}:
            ident["caller_id_status"] = caller_id_status
        checkpoint["telephony_identity"] = ident
    return checkpoint


def _validate_existing_call_compatibility(
    existing_call: CallSession,
    *,
    branch_id: UUID | None,
    channel: str,
    normalized_dialed: str | None,
    normalized_caller: str | None,
) -> None:
    if branch_id is not None and existing_call.branch_id is not None and existing_call.branch_id != branch_id:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "CALL_CORRELATION_CONFLICT",
            "Branch ID conflicts with the correlated active call session.",
        )
    if existing_call.channel != channel:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "CALL_CORRELATION_CONFLICT",
            "Channel conflicts with the correlated active call session.",
        )
    if normalized_dialed and existing_call.dialed_number and existing_call.dialed_number != normalized_dialed:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "CALL_CORRELATION_CONFLICT",
            "Dialed number conflicts with the correlated active call session.",
        )
    if normalized_caller and existing_call.caller_number and existing_call.caller_number != normalized_caller:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "CALL_CORRELATION_CONFLICT",
            "Caller ID conflicts with the correlated active call session.",
        )
    if existing_call.status != CallStatus.ACTIVE.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "CALL_ALREADY_ENDED",
            "Call session has already ended.",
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
    """Start a call session idempotently, correlating SIP/LiveKit/provider identifiers."""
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

    safe_caller, cli_status = sanitize_caller_id(payload.caller_number)
    safe_dialed = sanitize_dialed_number(payload.dialed_number)
    _dialed_user, dialed_host = extract_sip_identity(payload.dialed_number)
    correlation = build_correlation_map(
        external_call_sid=payload.external_call_sid,
        provider_call_sid=payload.provider_call_sid,
        sip_call_id=payload.sip_call_id,
        livekit_room_name=payload.livekit_room_name,
    )

    matched = await find_correlated_call_session(db, hospital_id=hospital_id, correlation=correlation)
    if matched is not None:
        existing_call, existing_journey = matched
        _validate_existing_call_compatibility(
            existing_call,
            branch_id=branch_id,
            channel=payload.channel.value,
            normalized_dialed=safe_dialed,
            normalized_caller=safe_caller,
        )
        existing_journey.checkpoint = merge_call_correlation_checkpoint(
            existing_journey,
            correlation=correlation,
            raw_dialed_sip_host=dialed_host,
            caller_id_status=cli_status,
        )
        if existing_call.caller_number is None and safe_caller is not None:
            existing_call.caller_number = safe_caller
        if existing_call.dialed_number is None and safe_dialed is not None:
            existing_call.dialed_number = safe_dialed
        record_audit_log(
            db,
            hospital_id=hospital_id,
            call_id=existing_call.id,
            actor_type=ActorType.VOICE_AGENT,
            actor_id=actor_id,
            action="CALL_CORRELATION_ATTACHED",
            resource_type="call_session",
            resource_id=str(existing_call.id),
            metadata={"channel": payload.channel.value, "journey_id": str(existing_journey.id)},
        )
        resp_dict = _to_call_response(existing_call, existing_journey).model_dump(mode="json")
        if idempotency_key:
            IdempotencyService.store(
                db,
                hospital_id=hospital_id,
                endpoint_key="POST:/calls",
                idempotency_key=idempotency_key,
                request_hash=req_hash,
                response_status=status.HTTP_200_OK,
                response_body=resp_dict,
            )
        await db.commit()
        return status.HTTP_200_OK, resp_dict

    if await has_terminal_telephony_event(db, hospital_id=hospital_id, correlation=correlation):
        raise AppError(
            status.HTTP_409_CONFLICT,
            "CALL_ALREADY_ENDED",
            "Terminal telephony event already recorded for this call.",
        )

    journey = PatientJourney(
        hospital_id=hospital_id,
        branch_id=branch_id,
        current_state=JourneyState.CALL_STARTED.value,
        checkpoint={
            "language": payload.language,
            "channel": payload.channel.value,
            "call_correlation": correlation,
            "telephony_identity": {
                **({"dialed_sip_host": dialed_host} if dialed_host else {}),
                "caller_id_status": cli_status,
            },
        },
    )
    call: CallSession | None = None
    try:
        db.add(journey)
        await db.flush()

        # Caller ID is stored ONLY as unverified metadata; is_patient_verified is ALWAYS False
        call = CallSession(
            hospital_id=hospital_id,
            branch_id=branch_id,
            journey_id=journey.id,
            external_call_sid=payload.external_call_sid,
            channel=payload.channel.value,
            caller_number=safe_caller,
            dialed_number=safe_dialed,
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
    except IntegrityError:
        await db.rollback()
        raced = await find_correlated_call_session(db, hospital_id=hospital_id, correlation=correlation)
        if raced is not None:
            r_call, r_journey = raced
            _validate_existing_call_compatibility(
                r_call,
                branch_id=branch_id,
                channel=payload.channel.value,
                normalized_dialed=safe_dialed,
                normalized_caller=safe_caller,
            )
            return status.HTTP_200_OK, _to_call_response(r_call, r_journey).model_dump(mode="json")
        raise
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
