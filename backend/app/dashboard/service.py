"""Supervisor dashboard snapshot and paginated audit/call/escalation queries."""

from datetime import datetime, time, timezone
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.enums import (
    ActorType,
    AppointmentStatus,
    CallStatus,
    EscalationStatus,
    JourneyState,
    SafetyRiskLevel,
)
from app.database.base import utcnow
from app.escalations.service import to_escalation_response
from app.models.appointment import Appointment
from app.models.journey import CallSession, PatientJourney
from app.models.reliability import AuditLog
from app.models.safety import EscalationRecord
from app.schemas.dashboard import (
    AuditLogEntry,
    AuditLogListResponse,
    DashboardCallItem,
    DashboardCallsResponse,
    DashboardEscalationsResponse,
    DashboardOverviewResponse,
)


async def get_dashboard_overview(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None = None,
) -> DashboardOverviewResponse:
    """Compute operational snapshot strictly from stored PostgreSQL records."""
    call_filters = [
        CallSession.hospital_id == hospital_id,
        CallSession.status == CallStatus.ACTIVE.value,
    ]
    if branch_id is not None:
        call_filters.append(CallSession.branch_id == branch_id)
    active_calls = (await db.execute(select(func.count()).select_from(CallSession).where(*call_filters))).scalar_one()

    open_esc_filters = [
        EscalationRecord.hospital_id == hospital_id,
        EscalationRecord.status.in_([EscalationStatus.OPEN.value, EscalationStatus.CLAIMED.value]),
    ]
    if branch_id is not None:
        open_esc_filters.append(EscalationRecord.branch_id == branch_id)
    open_escs = (
        await db.execute(select(func.count()).select_from(EscalationRecord).where(*open_esc_filters))
    ).scalar_one()

    crit_escs = (
        await db.execute(
            select(func.count())
            .select_from(EscalationRecord)
            .where(*open_esc_filters, EscalationRecord.severity == SafetyRiskLevel.CRITICAL.value)
        )
    ).scalar_one()

    j_stmt = select(PatientJourney.current_state, func.count()).where(
        PatientJourney.hospital_id == hospital_id
    )
    if branch_id is not None:
        j_stmt = j_stmt.where(PatientJourney.branch_id == branch_id)
    j_stmt = j_stmt.group_by(PatientJourney.current_state)
    j_rows = (await db.execute(j_stmt)).all()
    journeys_by_state = {str(state): int(cnt) for state, cnt in j_rows}

    now = utcnow()
    today_start = datetime.combine(now.date(), time.min, tzinfo=timezone.utc)
    appt_filters = [
        Appointment.hospital_id == hospital_id,
        Appointment.created_at >= today_start,
        Appointment.status.in_(
            [
                AppointmentStatus.CONFIRMED.value,
                AppointmentStatus.RESCHEDULED.value,
                AppointmentStatus.CHECKED_IN.value,
            ]
        ),
    ]
    if branch_id is not None:
        appt_filters.append(Appointment.branch_id == branch_id)
    appts_today = (
        await db.execute(select(func.count()).select_from(Appointment).where(*appt_filters))
    ).scalar_one()

    return DashboardOverviewResponse(
        hospital_id=hospital_id,
        branch_id=branch_id,
        active_calls_count=int(active_calls),
        open_escalations_count=int(open_escs),
        critical_escalations_count=int(crit_escs),
        journeys_by_state=journeys_by_state,
        appointments_booked_today=int(appts_today),
        generated_at=now,
    )


async def list_dashboard_calls(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None = None,
    status_filter: CallStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> DashboardCallsResponse:
    filters = [CallSession.hospital_id == hospital_id]
    if branch_id is not None:
        filters.append(CallSession.branch_id == branch_id)
    if status_filter is not None:
        filters.append(CallSession.status == status_filter.value)

    total = (
        await db.execute(select(func.count()).select_from(CallSession).where(*filters))
    ).scalar_one()

    stmt = (
        select(CallSession, PatientJourney)
        .join(PatientJourney, CallSession.journey_id == PatientJourney.id)
        .where(*filters)
        .order_by(CallSession.started_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(stmt)).all()

    call_ids = [c.id for c, _ in rows]
    open_esc_calls: set[UUID] = set()
    if call_ids:
        esc_rows = (
            await db.execute(
                select(EscalationRecord.call_id).where(
                    EscalationRecord.hospital_id == hospital_id,
                    EscalationRecord.call_id.in_(call_ids),
                    EscalationRecord.status.in_(
                        [EscalationStatus.OPEN.value, EscalationStatus.CLAIMED.value]
                    ),
                )
            )
        ).scalars().all()
        open_esc_calls = set(esc_rows)

    return DashboardCallsResponse(
        total=int(total),
        limit=limit,
        offset=offset,
        items=[
            DashboardCallItem(
                call_id=c.id,
                branch_id=c.branch_id,
                status=CallStatus(c.status),
                journey_id=j.id,
                journey_state=JourneyState(j.current_state),
                intent=j.intent,
                is_patient_verified=c.is_patient_verified,
                language=c.language,
                has_open_escalation=c.id in open_esc_calls,
                started_at=c.started_at,
                ended_at=c.ended_at,
            )
            for c, j in rows
        ],
    )


async def list_dashboard_escalations(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None = None,
    status_filter: EscalationStatus | None = None,
    severity_filter: SafetyRiskLevel | None = None,
    limit: int = 20,
    offset: int = 0,
) -> DashboardEscalationsResponse:
    filters = [EscalationRecord.hospital_id == hospital_id]
    if branch_id is not None:
        filters.append(EscalationRecord.branch_id == branch_id)
    if status_filter is not None:
        filters.append(EscalationRecord.status == status_filter.value)
    if severity_filter is not None:
        filters.append(EscalationRecord.severity == severity_filter.value)

    total = (
        await db.execute(select(func.count()).select_from(EscalationRecord).where(*filters))
    ).scalar_one()

    rows = (
        await db.execute(
            select(EscalationRecord)
            .where(*filters)
            .order_by(EscalationRecord.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()

    return DashboardEscalationsResponse(
        total=int(total),
        limit=limit,
        offset=offset,
        items=[to_escalation_response(e) for e in rows],
    )


async def list_audit_logs(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    resource_type: str | None = None,
    resource_id: str | None = None,
    call_id: UUID | None = None,
    limit: int = 20,
    offset: int = 0,
) -> AuditLogListResponse:
    filters = [AuditLog.hospital_id == hospital_id]
    if resource_type is not None:
        filters.append(AuditLog.resource_type == resource_type)
    if resource_id is not None:
        filters.append(AuditLog.resource_id == resource_id)
    if call_id is not None:
        filters.append(AuditLog.call_id == call_id)

    total = (
        await db.execute(select(func.count()).select_from(AuditLog).where(*filters))
    ).scalar_one()

    rows = (
        await db.execute(
            select(AuditLog)
            .where(*filters)
            .order_by(AuditLog.occurred_at.desc())
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()

    return AuditLogListResponse(
        total=int(total),
        limit=limit,
        offset=offset,
        items=[
            AuditLogEntry(
                audit_id=r.id,
                hospital_id=r.hospital_id,
                call_id=r.call_id,
                actor_type=ActorType(r.actor_type),
                actor_id=r.actor_id,
                action=r.action,
                resource_type=r.resource_type,
                resource_id=r.resource_id,
                metadata=dict(r.metadata_json or {}),
                occurred_at=r.occurred_at,
            )
            for r in rows
        ],
    )
