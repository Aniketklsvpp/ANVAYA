"""Hospital operations models: OPD queues, billing records, and report status records."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class QueueRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "queue_records"
    __table_args__ = (
        Index("ix_queue_records_scope", "hospital_id", "branch_id", "department_id"),
    )

    hospital_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    branch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    department_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), nullable=False
    )
    doctor_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("doctors.id", ondelete="SET NULL"), nullable=True
    )
    current_token: Mapped[str] = mapped_column(String(32), nullable=False)
    waiting_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_wait_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class BillingRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "billing_records"
    __table_args__ = (
        UniqueConstraint("hospital_id", "invoice_number", name="uq_billing_hospital_invoice"),
        Index("ix_billing_patient", "hospital_id", "patient_id"),
    )

    hospital_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False
    )
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(250), nullable=False, default="")
    total_amount: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    amount_paid: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    amount_due: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="INR")
    payment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class ReportStatusRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "report_status_records"
    __table_args__ = (Index("ix_reports_patient", "hospital_id", "patient_id"),)

    hospital_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hospitals.id", ondelete="RESTRICT"), nullable=False
    )
    patient_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("patients.id", ondelete="CASCADE"), nullable=False
    )
    test_name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(48), nullable=False)
    expected_ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pickup_location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ordered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
