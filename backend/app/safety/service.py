"""Safety evaluation service persisting assessments, audit logs, and SSE safety alerts."""

from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import ActorType, RealtimeEventType, SafetyRiskLevel
from app.core.config import Settings
from app.core.exceptions import AppError
from app.dashboard.events import RealtimeEventBroker, persist_realtime_event
from app.models.journey import CallSession, PatientJourney
from app.models.safety import SafetyEvaluation
from app.safety.rules import evaluate_utterance_deterministic
from app.schemas.safety import SafetyEvaluateRequest, SafetyEvaluateResponse


async def evaluate_safety(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    payload: SafetyEvaluateRequest,
    settings: Settings,
    actor_id: str,
    broker: RealtimeEventBroker | None = None,
) -> SafetyEvaluateResponse:
    """Run deterministic safety evaluation, store record, audit high-risk events, and emit SSE."""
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

    if payload.journey_id is not None:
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

    assessment = evaluate_utterance_deterministic(
        payload.utterance_text,
        payload.signals,
        strict_mode=settings.safety_rules_strict_mode,
    )

    record = SafetyEvaluation(
        hospital_id=hospital_id,
        call_id=payload.call_id,
        journey_id=payload.journey_id or call.journey_id,
        risk_level=assessment.risk_level.value,
        requires_escalation=assessment.requires_escalation,
        recommended_action=assessment.recommended_action.value,
        triggered_rules=[r.model_dump(mode="json") for r in assessment.triggered_rules],
        safe_response_guidance=assessment.safe_response_guidance,
        evaluated_by="DETERMINISTIC_RULES_ENGINE",
    )
    db.add(record)
    await db.flush()

    published_evt = None
    if assessment.risk_level in {SafetyRiskLevel.HIGH, SafetyRiskLevel.CRITICAL} or assessment.requires_escalation:
        record_audit_log(
            db,
            hospital_id=hospital_id,
            call_id=payload.call_id,
            actor_type=ActorType.SYSTEM,
            actor_id=actor_id,
            action="SAFETY_EVALUATION_FLAGGED",
            resource_type="safety_evaluation",
            resource_id=str(record.id),
            metadata={
                "risk_level": assessment.risk_level.value,
                "recommended_action": assessment.recommended_action.value,
                "rule_ids": [r.rule_id for r in assessment.triggered_rules],
            },
        )
        published_evt = await persist_realtime_event(
            db,
            hospital_id=hospital_id,
            branch_id=call.branch_id,
            event_type=RealtimeEventType.SAFETY_FLAGGED,
            payload={
                "evaluation_id": str(record.id),
                "call_id": str(payload.call_id),
                "journey_id": str(record.journey_id),
                "risk_level": assessment.risk_level.value,
                "requires_escalation": assessment.requires_escalation,
                "recommended_action": assessment.recommended_action.value,
            },
        )

    await db.commit()
    if published_evt and broker:
        broker.fan_out(published_evt)

    return SafetyEvaluateResponse(
        evaluation_id=record.id,
        risk_level=assessment.risk_level,
        requires_escalation=assessment.requires_escalation,
        recommended_action=assessment.recommended_action,
        triggered_rules=assessment.triggered_rules,
        safe_response_guidance=assessment.safe_response_guidance,
        evaluated_by="DETERMINISTIC_RULES_ENGINE",
    )
