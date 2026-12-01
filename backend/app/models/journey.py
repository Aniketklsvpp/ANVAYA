"""Call session, persistent patient journey, and journey event models."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class PatientJourney(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "patient_journeys"
    __table_args__ = (
        Index("ix_journeys_hospital_state", "hospital_id", "current_state"),
        Index("ix_journeys_patient", "hospital_id", "patient_id"),
    )

    hospital_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    patient_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patients.id", ondelete="SET NULL"), nullable=True
    )
    active_call_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    current_state: Mapped[str] = mapped_column(String(48), nullable=False, default="CALL_STARTED")
    previous_state: Mapped[str | None] = mapped_column(String(48), nullable=True)
    intent: Mapped[str | None] = mapped_column(String(100), nullable=True)
    checkpoint: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class CallSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "call_sessions"
    __table_args__ = (
        UniqueConstraint("hospital_id", "external_call_sid", name="uq_calls_hospital_ext_sid"),
        Index("ix_calls_hospital_status", "hospital_id", "status"),
        Index("ix_calls_journey_id", "journey_id"),
    )

    hospital_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    journey_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patient_journeys.id", ondelete="RESTRICT"), nullable=False
    )
    external_call_sid: Mapped[str] = mapped_column(String(128), nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    caller_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    dialed_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    is_patient_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_patient_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patients.id", ondelete="SET NULL"), nullable=True
    )
    end_reason: Mapped[str | None] = mapped_column(String(48), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summary_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class JourneyEvent(UUIDPrimaryKeyMixin, Base):
    """Chronological state transition history for a patient journey."""

    __tablename__ = "journey_events"
    __table_args__ = (Index("ix_journey_events_journey_occurred", "journey_id", "occurred_at"),)

    hospital_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    journey_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patient_journeys.id", ondelete="CASCADE"), nullable=False
    )
    call_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("call_sessions.id", ondelete="SET NULL"), nullable=True
    )
    from_state: Mapped[str | None] = mapped_column(String(48), nullable=True)
    to_state: Mapped[str] = mapped_column(String(48), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
