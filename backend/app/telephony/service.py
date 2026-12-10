"""Telephony lifecycle orchestration, signed webhook handling, replay guard, and human transfer."""

from __future__ import annotations

import hashlib
import importlib.util
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.calls.service import end_call_session, start_call_session
from app.common.enums import (
    ActorType,
    CallChannel,
    CallStatus,
    EndCallReason,
    RealtimeEventType,
    TelephonyCallEventType,
    TransferDestinationType,
    TransferState,
)
from app.common.webhook_security import (
    compute_hmac_sha256_signature as _compute_hmac_sha256_signature,
)
from app.common.webhook_security import (
    verify_webhook_hmac,
)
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
from app.telephony.adapters import TelephonyProviderPort, build_telephony_adapter


def mask_phone_number(number: str | None) -> str | None:
    if not number:
        return None
    s = number.strip()
    if len(s) <= 4:
        return "****"
    return f"{s[:3]}***{s[-4:]}"


def compute_hmac_sha256_signature(raw_body: bytes, secret: str) -> str:
    return _compute_hmac_sha256_signature(raw_body, secret)


def get_telephony_readiness(
    settings: Settings,
    *,
    adapter: TelephonyProviderPort | None = None,
) -> TelephonyReadinessResponse:
    active_adapter = adapter or build_telephony_adapter(settings)
    info = active_adapter.evaluate_readiness()
    local_worker_ready = bool(
        importlib.util.find_spec("faster_whisper") is not None
        or settings.local_stt_model
    )
    return TelephonyReadinessResponse(
        telephony_provider=active_adapter.provider_name,
        local_voice_worker_ready=local_worker_ready,
        livekit_connectivity_ready=bool(info.get("livekit_connectivity_ready", False)),
        sip_trunk_ready=bool(info.get("sip_trunk_ready", False)),
        inbound_dispatch_ready=bool(info.get("inbound_dispatch_ready", False)),
        human_transfer_ready=bool(info.get("human_transfer_ready", False)),
        pstn_operational=bool(info.get("pstn_operational", False)),
        fallback_did_configured=bool(settings.telephony_fallback_did.strip()),
        detail=str(info.get("detail", "")),
    )


async def _resolve_did_tenant(
    db: AsyncSession,
    *,
    dialed_number: str,
) -> tuple[Hospital, Branch | None]:
    clean_did = dialed_number.strip()
    row = (
        await db.execute(
            select(InboundNumber, Hospital, Branch)
            .join(Hospital, InboundNumber.hospital_id == Hospital.id)
            .outerjoin(Branch, InboundNumber.branch_id == Branch.id)
            .where(InboundNumber.phone_number == clean_did, Hospital.is_active.is_(True))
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


async def handle_inbound_telephony_webhook(
    db: AsyncSession,
    *,
    raw_body: bytes,
    signature_header: str | None,
    payload: InboundTelephonyWebhookRequest,
    settings: Settings,
    adapter: TelephonyProviderPort | None = None,
) -> InboundTelephonyWebhookResponse:
    """Verify signed inbound telephony event, isolate tenant via DID, guard replay, and track lifecycle."""
    verify_webhook_hmac(
        raw_body=raw_body,
        signature_header=signature_header,
        secret=settings.telephony_webhook_secret,
        timestamp_epoch=payload.timestamp_epoch,
        replay_ttl_seconds=settings.telephony_replay_ttl_seconds,
    )

    hospital, branch = await _resolve_did_tenant(db, dialed_number=payload.dialed_number)
    branch_id = branch.id if branch else None

    existing_evt = (
        await db.execute(
            select(TelephonyEvent).where(
                TelephonyEvent.hospital_id == hospital.id,
                TelephonyEvent.provider_name == payload.provider_name,
                TelephonyEvent.provider_event_id == payload.provider_event_id,
            )
        )
    ).scalar_one_or_none()
    if existing_evt is not None:
        existing_call = (
            await db.execute(
                select(CallSession).where(
                    CallSession.hospital_id == hospital.id,
                    CallSession.external_call_sid == payload.external_call_sid,
                )
            )
        ).scalar_one_or_none()
        return InboundTelephonyWebhookResponse(
            accepted=True,
            duplicate=True,
            call_id=existing_call.id if existing_call else existing_evt.call_id,
            journey_id=existing_call.journey_id if existing_call else None,
            hospital_id=hospital.id,
            branch_id=branch_id,
            call_status=existing_call.status if existing_call else "DUPLICATE_IGNORED",
            detail="Duplicate provider webhook ignored idempotently.",
        )

    active_adapter = adapter or build_telephony_adapter(settings)
    call_rec = (
        await db.execute(
            select(CallSession).where(
                CallSession.hospital_id == hospital.id,
                CallSession.external_call_sid == payload.external_call_sid,
            )
        )
    ).scalar_one_or_none()

    detail = "Event recorded."
    if payload.event_type in {
        TelephonyCallEventType.INBOUND_RINGING,
        TelephonyCallEventType.DISPATCHED,
        TelephonyCallEventType.PARTICIPANT_JOINED,
    }:
        if call_rec is None:
            dispatch_res = await active_adapter.dispatch_inbound_call(
                external_call_sid=payload.external_call_sid,
                hospital_id=str(hospital.id),
                branch_id=str(branch_id) if branch_id else None,
                dialed_number=payload.dialed_number,
            )
            if not dispatch_res.dispatched:
                db.add(
                    TelephonyEvent(
                        hospital_id=hospital.id,
                        branch_id=branch_id,
                        provider_name=payload.provider_name,
                        provider_event_id=payload.provider_event_id,
                        external_call_sid=payload.external_call_sid,
                        event_type="DISPATCH_FAILED",
                        payload_sha256=hashlib.sha256(raw_body).hexdigest(),
                    )
                )
                record_audit_log(
                    db,
                    hospital_id=hospital.id,
                    actor_type=ActorType.SYSTEM,
                    actor_id=payload.provider_name,
                    action="TELEPHONY_DISPATCH_FAILED",
                    resource_type="telephony_call",
                    resource_id=payload.external_call_sid,
                    metadata={
                        "dialed_number": payload.dialed_number,
                        "caller_masked": mask_phone_number(payload.caller_number),
                        "detail": dispatch_res.detail,
                    },
                )
                await db.commit()
                return InboundTelephonyWebhookResponse(
                    accepted=False,
                    hospital_id=hospital.id,
                    branch_id=branch_id,
                    call_status="DISPATCH_FAILED",
                    detail=dispatch_res.detail,
                )

            _sc, call_body = await start_call_session(
                db,
                hospital_id=hospital.id,
                branch_id=branch_id,
                payload=StartCallRequest(
                    external_call_sid=payload.external_call_sid,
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
        reason = (
            EndCallReason.CALL_DROPPED
            if payload.event_type == TelephonyCallEventType.CALL_INTERRUPTED
            else (
                EndCallReason.SYSTEM_TIMEOUT
                if payload.event_type == TelephonyCallEventType.CALL_TIMEOUT
                else EndCallReason.CALLER_HANGUP
            )
        )
        await end_call_session(
            db,
            hospital_id=hospital.id,
            call_id=call_rec.id,
            payload=EndCallRequest(
                end_reason=reason,
                summary_note=f"Ended via telephony event {payload.event_type.value}",
            ),
            actor_id=payload.provider_name,
        )
        await db.refresh(call_rec)
        detail = f"Call ended cleanly ({reason.value})."

    db.add(
        TelephonyEvent(
            hospital_id=hospital.id,
            branch_id=branch_id,
            call_id=call_rec.id if call_rec else None,
            provider_name=payload.provider_name,
            provider_event_id=payload.provider_event_id,
            external_call_sid=payload.external_call_sid,
            event_type=payload.event_type.value,
            payload_sha256=hashlib.sha256(raw_body).hexdigest(),
        )
    )
    await db.commit()

    return InboundTelephonyWebhookResponse(
        accepted=True,
        duplicate=False,
        call_id=call_rec.id if call_rec else None,
        journey_id=call_rec.journey_id if call_rec else None,
        hospital_id=hospital.id,
        branch_id=branch_id,
        call_status=call_rec.status if call_rec else "RECORDED",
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
    fallback = settings.telephony_fallback_did.strip() or "hospital reception main line"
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
    settings: Settings,
    adapter: TelephonyProviderPort | None = None,
    broker: RealtimeEventBroker | None = None,
) -> TransferStatusResponse:
    """Request human transfer for an existing escalation without fabricating completion."""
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

    call = (
        await db.execute(select(CallSession).where(CallSession.id == esc.call_id))
    ).scalar_one()

    target = _resolve_transfer_target(settings, payload.destination_type)
    active_adapter = adapter or build_telephony_adapter(settings)

    esc.transfer_destination_type = payload.destination_type.value
    esc.transfer_target = target
    esc.transfer_requested_at = utcnow()
    if esc.staff_notified_at is None:
        esc.staff_notified_at = utcnow()

    result = await active_adapter.initiate_transfer(
        external_call_sid=call.external_call_sid,
        destination_type=payload.destination_type,
        destination_target=target,
    )
    esc.transfer_state = result.state.value
    esc.transfer_provider_ref = result.provider_ref
    esc.transfer_failure_reason = result.failure_reason
    if result.state == TransferState.TRANSFER_COMPLETED:
        esc.transfer_completed_at = utcnow()

    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=esc.call_id,
        actor_type=ActorType.SUPERVISOR,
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
        event_type=RealtimeEventType.ESCALATION_CREATED,
        payload={
            "escalation_id": str(esc.id),
            "call_id": str(esc.call_id),
            "transfer_state": result.state.value,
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


async def process_transfer_status_webhook(
    db: AsyncSession,
    *,
    raw_body: bytes,
    signature_header: str | None,
    payload: TransferWebhookStatusRequest,
    settings: Settings,
) -> TransferStatusResponse:
    """Confirm or fail transfer exclusively upon signed provider callback."""
    verify_webhook_hmac(
        raw_body=raw_body,
        signature_header=signature_header,
        secret=settings.telephony_webhook_secret,
        timestamp_epoch=payload.timestamp_epoch,
        replay_ttl_seconds=settings.telephony_replay_ttl_seconds,
    )

    esc = (
        await db.execute(
            select(EscalationRecord).where(
                EscalationRecord.id == payload.escalation_id,
                EscalationRecord.hospital_id == payload.hospital_id,
            )
        )
    ).scalar_one_or_none()
    if esc is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Escalation record not found.")
    if esc.call_id != payload.call_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Escalation record not found.")

    dup = (
        await db.execute(
            select(TelephonyEvent).where(
                TelephonyEvent.hospital_id == esc.hospital_id,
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
        if dup.call_id != esc.call_id:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "WEBHOOK_EVENT_CONFLICT",
                "Provider event ID is already associated with another call.",
            )
        if dup.payload_sha256 != hashlib.sha256(raw_body).hexdigest():
            raise AppError(
                status.HTTP_409_CONFLICT,
                "WEBHOOK_EVENT_CONFLICT",
                "Provider event ID was replayed with different contents.",
            )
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

    esc.transfer_state = payload.transfer_state
    if payload.provider_ref:
        esc.transfer_provider_ref = payload.provider_ref
    if payload.transfer_state == TransferState.TRANSFER_COMPLETED.value:
        esc.transfer_completed_at = utcnow()
        esc.transfer_failure_reason = None
    elif payload.transfer_state == TransferState.TRANSFER_FAILED.value:
        esc.transfer_failure_reason = payload.failure_reason or "Provider transfer failed."

    call = (
        await db.execute(
            select(CallSession).where(
                CallSession.id == esc.call_id,
                CallSession.hospital_id == esc.hospital_id,
            )
        )
    ).scalar_one_or_none()
    if call is None or call.branch_id != esc.branch_id:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Escalation record not found.")
    db.add(
        TelephonyEvent(
            hospital_id=esc.hospital_id,
            branch_id=esc.branch_id,
            call_id=esc.call_id,
            provider_name=payload.provider_name,
            provider_event_id=payload.provider_event_id,
            external_call_sid=call.external_call_sid,
            event_type=TelephonyCallEventType.TRANSFER_UPDATE.value,
            transfer_state=payload.transfer_state,
            payload_sha256=hashlib.sha256(raw_body).hexdigest(),
        )
    )
    record_audit_log(
        db,
        hospital_id=esc.hospital_id,
        call_id=esc.call_id,
        actor_type=ActorType.SYSTEM,
        actor_id=payload.provider_name,
        action="ESCALATION_TRANSFER_STATUS_UPDATED",
        resource_type="escalation",
        resource_id=str(esc.id),
        metadata={"transfer_state": payload.transfer_state},
    )
    await db.commit()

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
