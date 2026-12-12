"""Human escalation creation, retrieval, and supervisor resolution service."""

import re
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import (
    ActorType,
    EscalationAction,
    EscalationStatus,
    JourneyState,
    RealtimeEventType,
    SafetyRiskLevel,
    TransferDestinationType,
    TransferState,
)
from app.core.exceptions import AppError
from app.core.idempotency import IdempotencyService, compute_request_hash
from app.core.logging import redact_sensitive
from app.dashboard.events import RealtimeEventBroker, persist_realtime_event
from app.database.base import utcnow
from app.journey.service import apply_journey_transition
from app.models.journey import CallSession, PatientJourney
from app.models.safety import EscalationRecord, SafetyEvaluation
from app.schemas.escalations import (
    CreateEscalationRequest,
    EscalationResponse,
    ResolveEscalationRequest,
)

_OTP_DIGITS_RE = re.compile(r"\b(\d{4,8})\b")


def _minimize_transcript_excerpt(excerpt: str | None) -> str | None:
    if not excerpt:
        return None
    cleaned = redact_sensitive(excerpt.strip())
    # Scrub standalone 4-8 digit numeric codes (potential OTPs) from handoff excerpts
    cleaned = _OTP_DIGITS_RE.sub("[CODE]", cleaned)
    return cleaned[:2000]


def _mask_transfer_target(target: str | None) -> str | None:
    if not target:
        return None
    s = target.strip()
    if len(s) <= 4:
        return "****"
    return f"{s[:3]}***{s[-4:]}"


def to_escalation_response(esc: EscalationRecord) -> EscalationResponse:
    return EscalationResponse(
        escalation_id=esc.id,
        hospital_id=esc.hospital_id,
        branch_id=esc.branch_id,
        call_id=esc.call_id,
        journey_id=esc.journey_id,
        patient_id=esc.patient_id,
        is_patient_verified=esc.is_patient_verified,
        status=EscalationStatus(esc.status),
        reason_code=esc.reason_code,
        severity=SafetyRiskLevel(esc.severity),
        summary=esc.summary,
        transcript_excerpt=esc.transcript_excerpt,
        recommended_next_action=esc.recommended_next_action,
        assigned_staff_id=esc.assigned_staff_id,
        resolution_notes=esc.resolution_notes,
        created_at=esc.created_at,
        resolved_at=esc.resolved_at,
        transfer_state=TransferState(esc.transfer_state),
        transfer_destination_type=(
            TransferDestinationType(esc.transfer_destination_type)
            if esc.transfer_destination_type
            else None
        ),
        transfer_target=_mask_transfer_target(esc.transfer_target),
        transfer_provider_ref=esc.transfer_provider_ref,
        transfer_failure_reason=esc.transfer_failure_reason,
    )


async def create_escalation(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None,
    payload: CreateEscalationRequest,
    idempotency_key: str,
    actor_id: str,
    broker: RealtimeEventBroker | None = None,
) -> tuple[int, dict]:
    """Transactionally create structured human handoff, transition journey to ESCALATION, audit & notify SSE."""
    req_hash = compute_request_hash(payload.model_dump(mode="json"))
    existing = await IdempotencyService.get_existing(
        db,
        hospital_id=hospital_id,
        endpoint_key="POST:/escalations",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )
    if existing:
        return existing

    call = (
        await db.execute(
            select(CallSession).where(
                CallSession.id == payload.call_id,
                CallSession.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if call is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Call session not found.")

    journey = (
        await db.execute(
            select(PatientJourney).where(
                PatientJourney.id == payload.journey_id,
                PatientJourney.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if journey is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient journey not found.")

    if payload.safety_evaluation_id is not None:
        se = (
            await db.execute(
                select(SafetyEvaluation).where(
                    SafetyEvaluation.id == payload.safety_evaluation_id,
                    SafetyEvaluation.hospital_id == hospital_id,
                )
            )
        ).scalar_one_or_none()
        if se is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Safety evaluation not found.")

    # Never expose unverified patient_id if call is not verified
    effective_verified = bool(payload.is_patient_verified and call.is_patient_verified)
    effective_patient_id = call.verified_patient_id if effective_verified else None

    esc = EscalationRecord(
        hospital_id=hospital_id,
        branch_id=branch_id or call.branch_id,
        call_id=payload.call_id,
        journey_id=payload.journey_id,
        patient_id=effective_patient_id,
        is_patient_verified=effective_verified,
        safety_evaluation_id=payload.safety_evaluation_id,
        status=EscalationStatus.OPEN.value,
        reason_code=payload.reason_code.value,
        severity=payload.severity.value,
        summary=payload.summary.strip(),
        transcript_excerpt=_minimize_transcript_excerpt(payload.transcript_excerpt),
        recommended_next_action=payload.recommended_next_action.strip(),
        transfer_state=TransferState.STAFF_NOTIFIED.value,
        staff_notified_at=utcnow(),
    )
    db.add(esc)
    await db.flush()

    if journey.current_state != JourneyState.ESCALATION.value:
        await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=payload.call_id,
            target_state=JourneyState.ESCALATION,
            actor_type=ActorType.VOICE_AGENT,
            actor_id=actor_id,
            reason=f"Escalation {esc.id}: {payload.reason_code.value}",
            metadata={
                "escalation_id": str(esc.id),
                "escalation_severity": payload.severity.value,
                "escalation_reason": payload.reason_code.value,
                "is_patient_verified": effective_verified,
            },
        )

    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=payload.call_id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="ESCALATION_CREATED",
        resource_type="escalation",
        resource_id=str(esc.id),
        metadata={
            "reason_code": payload.reason_code.value,
            "severity": payload.severity.value,
            "is_patient_verified": effective_verified,
            "journey_id": str(journey.id),
        },
    )

    published_evt = await persist_realtime_event(
        db,
        hospital_id=hospital_id,
        branch_id=esc.branch_id,
        event_type=RealtimeEventType.ESCALATION_CREATED,
        payload={
            "escalation_id": str(esc.id),
            "call_id": str(esc.call_id),
            "journey_id": str(esc.journey_id),
            "reason_code": esc.reason_code,
            "severity": esc.severity,
            "status": esc.status,
            "is_patient_verified": esc.is_patient_verified,
        },
    )

    resp_dict = to_escalation_response(esc).model_dump(mode="json")
    IdempotencyService.store(
        db,
        hospital_id=hospital_id,
        endpoint_key="POST:/escalations",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=status.HTTP_201_CREATED,
        response_body=resp_dict,
    )
    await db.commit()
    if broker:
        broker.fan_out(published_evt)
    return status.HTTP_201_CREATED, resp_dict


async def get_escalation(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    escalation_id: UUID,
) -> EscalationResponse:
    esc = (
        await db.execute(
            select(EscalationRecord).where(
                EscalationRecord.id == escalation_id,
                EscalationRecord.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if esc is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Escalation not found.")
    return to_escalation_response(esc)


async def resolve_escalation(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    escalation_id: UUID,
    payload: ResolveEscalationRequest,
    actor_id: str,
    broker: RealtimeEventBroker | None = None,
) -> EscalationResponse:
    """Supervisor claim/resolve/close workflow with optional journey resumption."""
    esc = (
        await db.execute(
            select(EscalationRecord).where(
                EscalationRecord.id == escalation_id,
                EscalationRecord.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if esc is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Escalation not found.")

    current_status = EscalationStatus(esc.status)
    now = utcnow()

    if payload.action == EscalationAction.CLAIM:
        if current_status != EscalationStatus.OPEN:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "ESCALATION_CONFLICT",
                f"Cannot claim escalation in status '{current_status.value}'.",
            )
        esc.status = EscalationStatus.CLAIMED.value
        esc.assigned_staff_id = payload.staff_id
    elif payload.action == EscalationAction.RESOLVE:
        if current_status not in {EscalationStatus.OPEN, EscalationStatus.CLAIMED}:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "ESCALATION_CONFLICT",
                f"Cannot resolve escalation in status '{current_status.value}'.",
            )
        esc.status = EscalationStatus.RESOLVED.value
        esc.assigned_staff_id = payload.staff_id
        esc.resolution_notes = payload.resolution_notes
        esc.resolved_at = now
    elif payload.action == EscalationAction.CLOSE:
        if current_status == EscalationStatus.CLOSED:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "ESCALATION_CONFLICT",
                "Escalation is already CLOSED.",
            )
        esc.status = EscalationStatus.CLOSED.value
        esc.assigned_staff_id = payload.staff_id
        esc.resolution_notes = payload.resolution_notes or esc.resolution_notes
        esc.resolved_at = esc.resolved_at or now

    if payload.resume_journey_state is not None:
        target = JourneyState(payload.resume_journey_state)
        journey = (
            await db.execute(
                select(PatientJourney).where(
                    PatientJourney.id == esc.journey_id,
                    PatientJourney.hospital_id == hospital_id,
                )
            )
        ).scalar_one()
        if journey.current_state == JourneyState.ESCALATION.value:
            await apply_journey_transition(
                db,
                hospital_id=hospital_id,
                journey_id=journey.id,
                call_id=esc.call_id,
                target_state=target,
                actor_type=ActorType.SUPERVISOR,
                actor_id=payload.staff_id,
                reason=payload.resolution_notes or f"Supervisor {payload.action.value} escalation",
            )

    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=esc.call_id,
        actor_type=ActorType.SUPERVISOR,
        actor_id=actor_id,
        action=f"ESCALATION_{payload.action.value}",
        resource_type="escalation",
        resource_id=str(esc.id),
        metadata={
            "staff_id": payload.staff_id,
            "new_status": esc.status,
            "resume_journey_state": payload.resume_journey_state,
        },
    )

    published_evt = await persist_realtime_event(
        db,
        hospital_id=hospital_id,
        branch_id=esc.branch_id,
        event_type=RealtimeEventType.ESCALATION_RESOLVED,
        payload={
            "escalation_id": str(esc.id),
            "call_id": str(esc.call_id),
            "journey_id": str(esc.journey_id),
            "status": esc.status,
            "assigned_staff_id": esc.assigned_staff_id,
            "resume_journey_state": payload.resume_journey_state,
        },
    )

    await db.commit()
    await db.refresh(esc)
    if broker:
        broker.fan_out(published_evt)
    return to_escalation_response(esc)
