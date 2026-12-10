"""Safety evaluation and human escalation models."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class SafetyEvaluation(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "safety_evaluations"
    __table_args__ = (Index("ix_safety_evals_hospital_call", "hospital_id", "call_id"),)

    hospital_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    call_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("call_sessions.id", ondelete="CASCADE"), nullable=False
    )
    journey_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patient_journeys.id", ondelete="SET NULL"), nullable=True
    )
    risk_level: Mapped[str] = mapped_column(String(24), nullable=False)
    requires_escalation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recommended_action: Mapped[str] = mapped_column(String(48), nullable=False)
    triggered_rules: Mapped[list[dict]] = mapped_column(JSONType, nullable=False, default=list)
    safe_response_guidance: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evaluated_by: Mapped[str] = mapped_column(
        String(48), nullable=False, default="DETERMINISTIC_RULES_ENGINE"
    )
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class EscalationRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "escalation_records"
    __table_args__ = (
        Index("ix_escalations_hospital_status", "hospital_id", "status", "severity"),
        Index("ix_escalations_journey", "journey_id"),
    )

    hospital_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    call_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("call_sessions.id", ondelete="CASCADE"), nullable=False
    )
    journey_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patient_journeys.id", ondelete="CASCADE"), nullable=False
    )
    patient_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patients.id", ondelete="SET NULL"), nullable=True
    )
    is_patient_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    safety_evaluation_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("safety_evaluations.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN")
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    summary: Mapped[str] = mapped_column(String(2000), nullable=False)
    transcript_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    recommended_next_action: Mapped[str] = mapped_column(String(500), nullable=False)
    assigned_staff_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    transfer_state: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ESCALATION_CREATED"
    )
    transfer_destination_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    transfer_target: Mapped[str | None] = mapped_column(String(120), nullable=True)
    transfer_provider_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    transfer_failure_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    staff_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    transfer_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    transfer_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
