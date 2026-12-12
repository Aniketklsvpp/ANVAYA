"""Telephony lifecycle orchestration, signed webhook handling, replay guard, and human transfer."""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.calls.service import (
    build_correlation_map,
    end_call_session,
    find_correlated_call_session,
    has_terminal_telephony_event,
    merge_call_correlation_checkpoint,
    start_call_session,
)
from app.common.enums import (
    ActorType,
    CallChannel,
    CallStatus,
    EndCallReason,
    EscalationStatus,
    RealtimeEventType,
    TelephonyCallEventType,
    TransferDestinationType,
    TransferState,
)
from app.common.webhook_security import (
    compute_hmac_sha256_signature as _compute_hmac_sha256_signature,
)
from app.common.webhook_security import verify_webhook_hmac
from app.core.config import Settings
from app.core.exceptions import AppError
from app.dashboard.events import RealtimeEventBroker, default_event_broker, persist_realtime_event
from app.database.base import utcnow
from app.models.journey import CallSession
from app.models.safety import EscalationRecord
from app.models.telephony import TelephonyEvent
from app.models.tenant import Branch, Hospital, InboundNumber
from app.schemas.calls import EndCallRequest, StartCallRequest
from app.schemas.telephony import (
    InboundTelephonyWebhookRequest,
    InboundTelephonyWebhookResponse,
    TelephonyReadinessResponse,
    TransferRequestPayload,
    TransferStatusResponse,
    TransferWebhookStatusRequest,
)
from app.telephony.adapters import (
    CloudSipTelephonyAdapter,
    LiveKitSipTelephonyAdapter,
    NullTelephonyAdapter,
    TelephonyCapabilities,
    TelephonyDispatchResult,
    TelephonyProviderPort,
    TelephonyTransferDispatchResult,
    UnknownTelephonyAdapter,
    build_telephony_adapter,
)
from app.telephony.phone import (
    did_lookup_candidates,
    extract_sip_identity,
    sanitize_caller_id,
    sanitize_dialed_number,
)

_ALLOWED_TRANSFER_WEBHOOK_TRANSITIONS: dict[str, set[str]] = {
    TransferState.NOT_REQUESTED.value: {
        TransferState.TRANSFER_ACCEPTED.value,
        TransferState.TRANSFER_COMPLETED.value,
        TransferState.TRANSFER_FAILED.value,
    },
    TransferState.ESCALATION_CREATED.value: {
        TransferState.TRANSFER_ACCEPTED.value,
        TransferState.TRANSFER_COMPLETED.value,
        TransferState.TRANSFER_FAILED.value,
    },
    TransferState.STAFF_NOTIFIED.value: {
        TransferState.TRANSFER_ACCEPTED.value,
        TransferState.TRANSFER_COMPLETED.value,
        TransferState.TRANSFER_FAILED.value,
    },
    TransferState.TRANSFER_REQUESTED.value: {
        TransferState.TRANSFER_ACCEPTED.value,
        TransferState.TRANSFER_COMPLETED.value,
        TransferState.TRANSFER_FAILED.value,
    },
    TransferState.TRANSFER_ACCEPTED.value: {
        TransferState.TRANSFER_COMPLETED.value,
        TransferState.TRANSFER_FAILED.value,
    },
    TransferState.TRANSFER_COMPLETED.value: set(),
    TransferState.TRANSFER_FAILED.value: set(),
}


def mask_phone_number(number: str | None) -> str | None:
    if not number:
        return None
    s = number.strip()
    if len(s) <= 4:
        return "****"
    return f"{s[:3]}***{s[-4:]}"


def compute_hmac_sha256_signature(raw_body: bytes, secret: str) -> str:
    return _compute_hmac_sha256_signature(raw_body, secret)


def _canonical_payload_sha256(payload_dict: dict) -> str:
    canonical = json.dumps(payload_dict, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _verify_provider_signature(
    adapter: TelephonyProviderPort,
    *,
    raw_body: bytes,
    signature_header: str | None,
    settings: Settings,
    timestamp_epoch: int | None,
) -> None:
    verify_fn = getattr(adapter, "verify_webhook_signature", None)
    if callable(verify_fn):
        verify_fn(
            raw_body=raw_body,
            signature_header=signature_header,
            secret=settings.telephony_webhook_secret,
            timestamp_epoch=timestamp_epoch,
            replay_ttl_seconds=settings.telephony_replay_ttl_seconds,
        )
        return
    verify_webhook_hmac(
        raw_body=raw_body,
        signature_header=signature_header,
        secret=settings.telephony_webhook_secret,
        timestamp_epoch=timestamp_epoch,
        replay_ttl_seconds=settings.telephony_replay_ttl_seconds,
        require_timestamp=True,
    )


def _validate_webhook_provider_identity(
    *,
    adapter: TelephonyProviderPort,
    payload_provider_name: str,
    settings: Settings,
) -> None:
    if isinstance(adapter, NullTelephonyAdapter):
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "TELEPHONY_DISABLED",
            "Telephony webhooks are disabled.",
        )
    if isinstance(adapter, UnknownTelephonyAdapter):
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "TELEPHONY_PROVIDER_UNSUPPORTED",
            f"Configured telephony provider '{adapter.provider_name}' is unsupported.",
        )
    incoming = payload_provider_name.strip().lower()
    configured = adapter.provider_name.strip().lower()
    if isinstance(adapter, (CloudSipTelephonyAdapter, LiveKitSipTelephonyAdapter)):
        if not settings.telephony_enabled:
            raise AppError(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "TELEPHONY_DISABLED",
                f"Telephony provider '{configured}' is disabled (TELEPHONY_ENABLED=false).",
            )
        if incoming != configured:
            raise AppError(
                status.HTTP_400_BAD_REQUEST,
                "TELEPHONY_PROVIDER_MISMATCH",
                f"Webhook provider '{payload_provider_name}' does not match configured provider '{adapter.provider_name}'.",
            )


def get_telephony_readiness(
    settings: Settings,
    *,
    adapter: TelephonyProviderPort | None = None,
) -> TelephonyReadinessResponse:
    active_adapter = adapter or build_telephony_adapter(settings)
    info = active_adapter.evaluate_readiness()
    caps_fn = getattr(active_adapter, "capabilities", None)
    caps: TelephonyCapabilities = caps_fn() if callable(caps_fn) else TelephonyCapabilities()
    local_worker_ready = importlib.util.find_spec("faster_whisper") is not None
    return TelephonyReadinessResponse(
        telephony_provider=active_adapter.provider_name,
        telephony_enabled=settings.telephony_enabled,
        livekit_sip_inbound_enabled=settings.livekit_sip_inbound_enabled,
        local_voice_worker_ready=local_worker_ready,
        livekit_connectivity_ready=bool(info.get("livekit_connectivity_ready", False)),
        sip_trunk_ready=bool(info.get("sip_trunk_ready", False)),
        inbound_dispatch_ready=bool(info.get("inbound_dispatch_ready", False)),
        human_transfer_ready=bool(info.get("human_transfer_ready", False)),
        pstn_operational=bool(info.get("pstn_operational", False)),
        fallback_did_configured=bool(
            settings.telephony_fallback_did.strip() or settings.telephony_did.strip()
        ),
        capabilities=caps.as_dict(),
        detail=str(info.get("detail", "")),
    )


async def _resolve_did_tenant(
    db: AsyncSession,
    *,
    dialed_number: str,
) -> tuple[Hospital, Branch | None]:
    candidates = did_lookup_candidates(dialed_number)
    row = (
        await db.execute(
            select(InboundNumber, Hospital, Branch)
            .join(Hospital, InboundNumber.hospital_id == Hospital.id)
            .outerjoin(Branch, InboundNumber.branch_id == Branch.id)
            .where(
                InboundNumber.phone_number.in_(candidates),
                InboundNumber.is_active.is_(True),
                Hospital.is_active.is_(True),
            )
        )
    ).first()
    if row is None:
        raise AppError(
            status.HTTP_404_NOT_FOUND,
            "HOSPITAL_NOT_FOUND",
            "Dialed telephone number is not mapped to any active hospital tenant.",
        )
    _inbound, hospital, branch = row
    return hospital, branch


def _extract_webhook_correlation(
    payload: InboundTelephonyWebhookRequest,
) -> tuple[str | None, str | None, str | None]:
    meta = payload.metadata or {}
    provider_sid = (
        payload.provider_call_sid
        or meta.get("provider_call_sid")
        or meta.get("call_sid")
        or None
    )
    sip_call_id = (
        payload.sip_call_id
        or meta.get("sip_call_id")
        or meta.get("sip.callID")
        or None
    )
    room_name = (
        payload.livekit_room_name
        or meta.get("livekit_room_name")
        or meta.get("room_name")
        or None
    )
    return provider_sid, sip_call_id, room_name


async def _duplicate_inbound_response(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None,
    existing_evt: TelephonyEvent,
    payload_sha256: str,
    correlation: dict[str, str],
) -> InboundTelephonyWebhookResponse:
    if existing_evt.payload_sha256 != payload_sha256:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "WEBHOOK_CONFLICT",
            "Duplicate provider_event_id received with conflicting payload.",
        )
    matched = await find_correlated_call_session(db, hospital_id=hospital_id, correlation=correlation)
    existing_call = matched[0] if matched is not None else None
    return InboundTelephonyWebhookResponse(
        accepted=True,
        duplicate=True,
        call_id=existing_call.id if existing_call else existing_evt.call_id,
        journey_id=existing_call.journey_id if existing_call else None,
        hospital_id=hospital_id,
        branch_id=branch_id,
        call_status=existing_call.status if existing_call else "DUPLICATE_IGNORED",
        detail="Duplicate provider webhook ignored idempotently.",
    )


async def handle_inbound_telephony_webhook(
    db: AsyncSession,
    *,
    raw_body: bytes,
    signature_header: str | None,
    payload: InboundTelephonyWebhookRequest,
    settings: Settings,
    adapter: TelephonyProviderPort | None = None,
) -> InboundTelephonyWebhookResponse:
    """Verify signed inbound telephony event, correlate calls atomically, and guard ordering."""
    active_adapter = adapter or build_telephony_adapter(settings)
    _verify_provider_signature(
        active_adapter,
        raw_body=raw_body,
        signature_header=signature_header,
        settings=settings,
        timestamp_epoch=payload.timestamp_epoch,
    )
    _validate_webhook_provider_identity(
        adapter=active_adapter,
        payload_provider_name=payload.provider_name,
        settings=settings,
    )

    hospital, branch = await _resolve_did_tenant(db, dialed_number=payload.dialed_number)
    hospital_id = hospital.id
    branch_id = branch.id if branch else None

    provider_sid, sip_call_id, room_name = _extract_webhook_correlation(payload)
    correlation = build_correlation_map(
        external_call_sid=payload.external_call_sid,
        provider_call_sid=provider_sid,
        sip_call_id=sip_call_id,
        livekit_room_name=room_name,
    )
    payload_sha256 = _canonical_payload_sha256(payload.model_dump(mode="json"))

    existing_evt = (
        await db.execute(
            select(TelephonyEvent).where(
                TelephonyEvent.hospital_id == hospital_id,
                TelephonyEvent.provider_name == payload.provider_name,
                TelephonyEvent.provider_event_id == payload.provider_event_id,
            )
        )
    ).scalar_one_or_none()
    if existing_evt is not None:
        return await _duplicate_inbound_response(
            db,
            hospital_id=hospital_id,
            branch_id=branch_id,
            existing_evt=existing_evt,
            payload_sha256=payload_sha256,
            correlation=correlation,
        )

    safe_caller_cli, cli_status = sanitize_caller_id(payload.caller_number)
    safe_dialed = sanitize_dialed_number(payload.dialed_number)
    _dialed_user, dialed_host = extract_sip_identity(payload.dialed_number)

    matched = await find_correlated_call_session(db, hospital_id=hospital_id, correlation=correlation)
    call_rec = matched[0] if matched is not None else None
    journey_rec = matched[1] if matched is not None else None

    detail = "Event recorded."
    status_override: str | None = None

    if payload.event_type in {
        TelephonyCallEventType.INBOUND_RINGING,
        TelephonyCallEventType.DISPATCHED,
        TelephonyCallEventType.PARTICIPANT_JOINED,
    }:
        if call_rec is not None and journey_rec is not None:
            journey_rec.checkpoint = merge_call_correlation_checkpoint(
                journey_rec,
                correlation=correlation,
                raw_dialed_sip_host=dialed_host,
                caller_id_status=cli_status,
            )
            if call_rec.caller_number is None and safe_caller_cli is not None:
                call_rec.caller_number = safe_caller_cli
            if call_rec.status != CallStatus.ACTIVE.value:
                detail = "Delayed non-terminal event recorded after call termination."
                status_override = call_rec.status
            else:
                detail = "Correlated to existing active call session."
        elif await has_terminal_telephony_event(db, hospital_id=hospital_id, correlation=correlation):
            detail = "Delayed non-terminal event ignored because terminal event already recorded."
            status_override = "ALREADY_ENDED"
        else:
            try:
                dispatch_res = await asyncio.wait_for(
                    active_adapter.dispatch_inbound_call(
                        external_call_sid=payload.external_call_sid,
                        hospital_id=str(hospital_id),
                        branch_id=str(branch_id) if branch_id else None,
                        dialed_number=safe_dialed or "",
                    ),
                    timeout=float(settings.telephony_transfer_timeout_seconds),
                )
            except TimeoutError:
                dispatch_res = TelephonyDispatchResult(
                    dispatched=False,
                    detail="Telephony inbound dispatch timed out.",
                )
            if not dispatch_res.dispatched:
                db.add(
                    TelephonyEvent(
                        hospital_id=hospital_id,
                        branch_id=branch_id,
                        provider_name=payload.provider_name,
                        provider_event_id=payload.provider_event_id,
                        external_call_sid=payload.external_call_sid,
                        event_type="DISPATCH_FAILED",
                        payload_sha256=payload_sha256,
                    )
                )
                record_audit_log(
                    db,
                    hospital_id=hospital_id,
                    actor_type=ActorType.SYSTEM,
                    actor_id=payload.provider_name,
                    action="TELEPHONY_DISPATCH_FAILED",
                    resource_type="telephony_call",
                    resource_id=payload.external_call_sid,
                    metadata={
                        "dialed_masked": mask_phone_number(safe_dialed or payload.dialed_number),
                        "caller_masked": mask_phone_number(safe_caller_cli),
                        "caller_id_status": cli_status,
                        "detail": dispatch_res.detail,
                    },
                )
                try:
                    await db.commit()
                except IntegrityError:
                    await db.rollback()
                    raced = (
                        await db.execute(
                            select(TelephonyEvent).where(
                                TelephonyEvent.hospital_id == hospital_id,
                                TelephonyEvent.provider_name == payload.provider_name,
                                TelephonyEvent.provider_event_id == payload.provider_event_id,
                            )
                        )
                    ).scalar_one_or_none()
                    if raced is not None:
                        return await _duplicate_inbound_response(
                            db,
                            hospital_id=hospital_id,
                            branch_id=branch_id,
                            existing_evt=raced,
                            payload_sha256=payload_sha256,
                            correlation=correlation,
                        )
                    raise
                return InboundTelephonyWebhookResponse(
                    accepted=False,
                    hospital_id=hospital_id,
                    branch_id=branch_id,
                    call_status="DISPATCH_FAILED",
                    detail=dispatch_res.detail,
                )

            resolved_room = room_name or dispatch_res.room_name
            _sc, call_body = await start_call_session(
                db,
                hospital_id=hospital_id,
                branch_id=branch_id,
                payload=StartCallRequest(
                    external_call_sid=payload.external_call_sid,
                    provider_call_sid=provider_sid,
                    sip_call_id=sip_call_id,
                    livekit_room_name=resolved_room,
                    channel=CallChannel.PSTN,
                    dialed_number=payload.dialed_number,
                    caller_number=payload.caller_number,
                    language=payload.language,
                ),
                actor_id=payload.provider_name,
            )
            call_rec = (
                await db.execute(
                    select(CallSession).where(CallSession.id == UUID(call_body["call_id"]))
                )
            ).scalar_one()
            detail = dispatch_res.detail
    elif (
        payload.event_type
        in {
            TelephonyCallEventType.CALL_INTERRUPTED,
            TelephonyCallEventType.CALL_TIMEOUT,
            TelephonyCallEventType.CALL_ENDED,
        }
        and call_rec is not None
        and call_rec.status == CallStatus.ACTIVE.value
    ):
        completed_tx = None
        if payload.event_type == TelephonyCallEventType.CALL_ENDED:
            completed_tx = (
                await db.execute(
                    select(EscalationRecord.id)
                    .where(
                        EscalationRecord.hospital_id == hospital_id,
                        EscalationRecord.call_id == call_rec.id,
                        EscalationRecord.transfer_state == TransferState.TRANSFER_COMPLETED.value,
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
        reason = (
            EndCallReason.CALL_DROPPED
            if payload.event_type == TelephonyCallEventType.CALL_INTERRUPTED
            else (
                EndCallReason.SYSTEM_TIMEOUT
                if payload.event_type == TelephonyCallEventType.CALL_TIMEOUT
                else (
                    EndCallReason.TRANSFERRED_TO_HUMAN
                    if completed_tx is not None
                    else EndCallReason.CALLER_HANGUP
                )
            )
        )
        await end_call_session(
            db,
            hospital_id=hospital_id,
            call_id=call_rec.id,
            payload=EndCallRequest(
                end_reason=reason,
                summary_note=f"Ended via telephony event {payload.event_type.value}",
            ),
            actor_id=payload.provider_name,
        )
        await db.refresh(call_rec)
        detail = f"Call ended cleanly ({reason.value})."

    call_id_val = call_rec.id if call_rec else None
    journey_id_val = call_rec.journey_id if call_rec else None
    call_status_val = status_override or (call_rec.status if call_rec else "RECORDED")

    db.add(
        TelephonyEvent(
            hospital_id=hospital_id,
            branch_id=branch_id,
            call_id=call_id_val,
            provider_name=payload.provider_name,
            provider_event_id=payload.provider_event_id,
            external_call_sid=payload.external_call_sid,
            event_type=payload.event_type.value,
            payload_sha256=payload_sha256,
        )
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raced = (
            await db.execute(
                select(TelephonyEvent).where(
                    TelephonyEvent.hospital_id == hospital_id,
                    TelephonyEvent.provider_name == payload.provider_name,
                    TelephonyEvent.provider_event_id == payload.provider_event_id,
                )
            )
        ).scalar_one_or_none()
        if raced is not None:
            return await _duplicate_inbound_response(
                db,
                hospital_id=hospital_id,
                branch_id=branch_id,
                existing_evt=raced,
                payload_sha256=payload_sha256,
                correlation=correlation,
            )
        raise

    return InboundTelephonyWebhookResponse(
        accepted=True,
        duplicate=False,
        call_id=call_id_val,
        journey_id=journey_id_val,
        hospital_id=hospital_id,
        branch_id=branch_id,
        call_status=call_status_val,
        detail=detail,
    )


def _resolve_transfer_target(
    settings: Settings,
    destination_type: TransferDestinationType,
) -> str:
    mapping = {
        TransferDestinationType.RECEPTION_DESK: settings.telephony_reception_destination,
        TransferDestinationType.APPOINTMENT_DEPARTMENT: settings.telephony_appointment_destination
        or settings.telephony_reception_destination,
        TransferDestinationType.EMERGENCY_DESK: settings.telephony_emergency_destination
        or settings.telephony_fallback_did,
        TransferDestinationType.SUPERVISOR: settings.telephony_supervisor_destination
        or settings.telephony_reception_destination,
        TransferDestinationType.FALLBACK_NUMBER: settings.telephony_fallback_did,
    }
    return (mapping.get(destination_type) or settings.telephony_fallback_did or "UNCONFIGURED").strip()


def _fallback_instructions_for_transfer(
    *,
    state: TransferState,
    destination_type: TransferDestinationType | None,
    settings: Settings,
) -> str:
    if state == TransferState.TRANSFER_COMPLETED:
        return "Live call transfer confirmed by telephony provider."
    if state in {TransferState.TRANSFER_REQUESTED, TransferState.TRANSFER_ACCEPTED}:
        return "Transfer requested with telephony provider; await confirmation before assuming call connection."
    fallback = (
        settings.telephony_fallback_did.strip()
        or settings.telephony_did.strip()
        or "hospital reception main line"
    )
    return (
        f"Automated transfer to {destination_type.value if destination_type else 'human desk'} could not complete. "
        f"Instruct caller to call {fallback} directly or wait for supervisor callback."
    )


async def request_escalation_transfer(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    escalation_id: UUID,
    payload: TransferRequestPayload,
    actor_id: str,
    actor_role: str = "supervisor",
    settings: Settings,
    adapter: TelephonyProviderPort | None = None,
    broker: RealtimeEventBroker | None = None,
) -> TransferStatusResponse:
    """Request human transfer for an open escalation on an active call without fabricating completion."""
    esc = (
        await db.execute(
            select(EscalationRecord).where(
                EscalationRecord.id == escalation_id,
                EscalationRecord.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if esc is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Escalation record not found.")

    if esc.status in {EscalationStatus.RESOLVED.value, EscalationStatus.CLOSED.value}:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ESCALATION_ALREADY_RESOLVED",
            "Cannot initiate call transfer for a resolved or closed escalation.",
        )

    if esc.transfer_state in {
        TransferState.TRANSFER_REQUESTED.value,
        TransferState.TRANSFER_ACCEPTED.value,
        TransferState.TRANSFER_COMPLETED.value,
    }:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "TRANSFER_STATE_CONFLICT",
            f"Call transfer is already in state '{esc.transfer_state}'.",
        )

    call = (
        await db.execute(select(CallSession).where(CallSession.id == esc.call_id))
    ).scalar_one()
    if call.status != CallStatus.ACTIVE.value:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "CALL_NOT_ACTIVE",
            "Cannot initiate call transfer because the call session is no longer active.",
        )

    target = _resolve_transfer_target(settings, payload.destination_type)
    active_adapter = adapter or build_telephony_adapter(settings)

    esc.transfer_destination_type = payload.destination_type.value
    esc.transfer_target = target
    esc.transfer_requested_at = utcnow()
    if esc.staff_notified_at is None:
        esc.staff_notified_at = utcnow()

    caps_fn = getattr(active_adapter, "capabilities", None)
    caps: TelephonyCapabilities | None = caps_fn() if callable(caps_fn) else None
    if caps is not None and not (caps.sip_refer_transfer or caps.api_based_transfer):
        result = TelephonyTransferDispatchResult(
            state=TransferState.TRANSFER_FAILED,
            failure_reason=(
                f"Configured telephony provider '{active_adapter.provider_name}' does not support automated call transfer."
            ),
        )
    else:
        try:
            result = await asyncio.wait_for(
                active_adapter.initiate_transfer(
                    external_call_sid=call.external_call_sid,
                    destination_type=payload.destination_type,
                    destination_target=target,
                ),
                timeout=float(settings.telephony_transfer_timeout_seconds),
            )
        except TimeoutError:
            result = TelephonyTransferDispatchResult(
                state=TransferState.TRANSFER_FAILED,
                failure_reason="Telephony provider transfer request timed out.",
            )
    esc.transfer_state = result.state.value
    esc.transfer_provider_ref = result.provider_ref
    esc.transfer_failure_reason = result.failure_reason
    if result.state == TransferState.TRANSFER_COMPLETED:
        esc.transfer_completed_at = utcnow()

    actor_type = ActorType.SUPERVISOR if actor_role == "supervisor" else ActorType.VOICE_AGENT
    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=esc.call_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action="ESCALATION_TRANSFER_REQUESTED",
        resource_type="escalation",
        resource_id=str(esc.id),
        metadata={
            "destination_type": payload.destination_type.value,
            "destination_masked": mask_phone_number(target),
            "transfer_state": result.state.value,
        },
    )
    evt = await persist_realtime_event(
        db,
        hospital_id=hospital_id,
        branch_id=esc.branch_id,
        event_type=RealtimeEventType.TRANSFER_STATUS_UPDATED,
        payload={
            "escalation_id": str(esc.id),
            "call_id": str(esc.call_id),
            "transfer_state": result.state.value,
            "destination_type": payload.destination_type.value,
            "failure_reason": result.failure_reason,
        },
    )
    await db.commit()
    (broker or default_event_broker).fan_out(evt)

    return TransferStatusResponse(
        escalation_id=esc.id,
        call_id=esc.call_id,
        transfer_state=result.state,
        destination_type=payload.destination_type,
        destination_masked=mask_phone_number(target),
        provider_ref=esc.transfer_provider_ref,
        failure_reason=esc.transfer_failure_reason,
        fallback_instructions=_fallback_instructions_for_transfer(
            state=result.state,
            destination_type=payload.destination_type,
            settings=settings,
        ),
    )


def _duplicate_transfer_response(
    esc: EscalationRecord,
    *,
    dest_type: TransferDestinationType | None,
    settings: Settings,
) -> TransferStatusResponse:
    return TransferStatusResponse(
        escalation_id=esc.id,
        call_id=esc.call_id,
        transfer_state=TransferState(esc.transfer_state),
        destination_type=dest_type,
        destination_masked=mask_phone_number(esc.transfer_target),
        provider_ref=esc.transfer_provider_ref,
        failure_reason=esc.transfer_failure_reason,
        fallback_instructions=_fallback_instructions_for_transfer(
            state=TransferState(esc.transfer_state),
            destination_type=dest_type,
            settings=settings,
        ),
    )


async def process_transfer_status_webhook(
    db: AsyncSession,
    *,
    raw_body: bytes,
    signature_header: str | None,
    payload: TransferWebhookStatusRequest,
    settings: Settings,
    adapter: TelephonyProviderPort | None = None,
    broker: RealtimeEventBroker | None = None,
) -> TransferStatusResponse:
    """Confirm or fail transfer exclusively upon signed provider callback with forward-only transitions."""
    active_adapter = adapter or build_telephony_adapter(settings)
    _verify_provider_signature(
        active_adapter,
        raw_body=raw_body,
        signature_header=signature_header,
        settings=settings,
        timestamp_epoch=payload.timestamp_epoch,
    )
    _validate_webhook_provider_identity(
        adapter=active_adapter,
        payload_provider_name=payload.provider_name,
        settings=settings,
    )

    esc = (
        await db.execute(
            select(EscalationRecord).where(
                EscalationRecord.id == payload.escalation_id,
                EscalationRecord.hospital_id == payload.hospital_id,
            )
        )
    ).scalar_one_or_none()
    if esc is None or esc.call_id != payload.call_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Escalation record not found.")

    esc_id = esc.id
    esc_hospital_id = esc.hospital_id
    esc_call_id = esc.call_id

    payload_sha256 = _canonical_payload_sha256(payload.model_dump(mode="json"))
    dup = (
        await db.execute(
            select(TelephonyEvent).where(
                TelephonyEvent.hospital_id == esc_hospital_id,
                TelephonyEvent.provider_name == payload.provider_name,
                TelephonyEvent.provider_event_id == payload.provider_event_id,
            )
        )
    ).scalar_one_or_none()
    dest_type = (
        TransferDestinationType(esc.transfer_destination_type)
        if esc.transfer_destination_type
        else None
    )
    if dup is not None:
        if dup.call_id != esc_call_id or dup.payload_sha256 != payload_sha256:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "WEBHOOK_EVENT_CONFLICT",
                "Provider event ID is already associated with another call or different payload.",
            )
        return _duplicate_transfer_response(esc, dest_type=dest_type, settings=settings)

    allowed_next = _ALLOWED_TRANSFER_WEBHOOK_TRANSITIONS.get(esc.transfer_state, set())
    if payload.transfer_state not in allowed_next:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "TRANSFER_STATE_CONFLICT",
            f"Cannot transition transfer from '{esc.transfer_state}' to '{payload.transfer_state}'.",
        )

    call = (
        await db.execute(
            select(CallSession).where(
                CallSession.id == esc_call_id,
                CallSession.hospital_id == esc_hospital_id,
            )
        )
    ).scalar_one_or_none()
    if call is None or call.branch_id != esc.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Escalation record not found.")

    esc.transfer_state = payload.transfer_state
    if payload.provider_ref:
        esc.transfer_provider_ref = payload.provider_ref
    if payload.transfer_state == TransferState.TRANSFER_COMPLETED.value:
        esc.transfer_completed_at = utcnow()
        esc.transfer_failure_reason = None
    elif payload.transfer_state == TransferState.TRANSFER_FAILED.value:
        esc.transfer_failure_reason = payload.failure_reason or "Provider transfer failed."

    db.add(
        TelephonyEvent(
            hospital_id=esc_hospital_id,
            branch_id=esc.branch_id,
            call_id=esc_call_id,
            provider_name=payload.provider_name,
            provider_event_id=payload.provider_event_id,
            external_call_sid=call.external_call_sid,
            event_type=TelephonyCallEventType.TRANSFER_UPDATE.value,
            transfer_state=payload.transfer_state,
            payload_sha256=payload_sha256,
        )
    )
    record_audit_log(
        db,
        hospital_id=esc_hospital_id,
        call_id=esc_call_id,
        actor_type=ActorType.SYSTEM,
        actor_id=payload.provider_name,
        action="ESCALATION_TRANSFER_STATUS_UPDATED",
        resource_type="escalation",
        resource_id=str(esc_id),
        metadata={"transfer_state": payload.transfer_state},
    )
    evt = await persist_realtime_event(
        db,
        hospital_id=esc_hospital_id,
        branch_id=esc.branch_id,
        event_type=RealtimeEventType.TRANSFER_STATUS_UPDATED,
        payload={
            "escalation_id": str(esc_id),
            "call_id": str(esc_call_id),
            "transfer_state": payload.transfer_state,
            "destination_type": esc.transfer_destination_type,
            "failure_reason": esc.transfer_failure_reason,
        },
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raced = (
            await db.execute(
                select(TelephonyEvent).where(
                    TelephonyEvent.hospital_id == esc_hospital_id,
                    TelephonyEvent.provider_name == payload.provider_name,
                    TelephonyEvent.provider_event_id == payload.provider_event_id,
                )
            )
        ).scalar_one_or_none()
        if raced is not None:
            if raced.call_id != esc_call_id or raced.payload_sha256 != payload_sha256:
                raise AppError(
                    status.HTTP_409_CONFLICT,
                    "WEBHOOK_EVENT_CONFLICT",
                    "Provider event ID is already associated with another call or different payload.",
                )
            fresh_esc = (
                await db.execute(
                    select(EscalationRecord).where(
                        EscalationRecord.id == esc_id,
                        EscalationRecord.hospital_id == esc_hospital_id,
                    )
                )
            ).scalar_one()
            return _duplicate_transfer_response(fresh_esc, dest_type=dest_type, settings=settings)
        raise
    (broker or default_event_broker).fan_out(evt)

    return _duplicate_transfer_response(esc, dest_type=dest_type, settings=settings)
