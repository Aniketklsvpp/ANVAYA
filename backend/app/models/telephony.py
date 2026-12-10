"""Telephony webhook replay guard & call dispatch event persistence model."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class TelephonyEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "telephony_events"
    __table_args__ = (
        UniqueConstraint(
            "hospital_id",
            "provider_name",
            "provider_event_id",
            name="uq_telephony_events_provider_id",
        ),
        Index("ix_telephony_events_call_sid", "hospital_id", "external_call_sid"),
    )

    hospital_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True
    )
    call_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("call_sessions.id", ondelete="SET NULL"), nullable=True
    )
    provider_name: Mapped[str] = mapped_column(String(48), nullable=False)
    provider_event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    external_call_sid: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    transfer_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
