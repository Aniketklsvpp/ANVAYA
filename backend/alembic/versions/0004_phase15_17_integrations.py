"""Add Phase 15-17 telephony, escalation transfer, HIS/consent preferences, and notification delivery fields.

Revision ID: 0004_phase15_17_integrations
Revises: 0003_rag_knowledge_chunks
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_phase15_17_integrations"
down_revision: str | Sequence[str] | None = "0003_rag_knowledge_chunks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("patients") as batch_op:
        batch_op.add_column(sa.Column("consent_source", sa.String(length=48), nullable=True))
        batch_op.add_column(
            sa.Column(
                "preferred_channel", sa.String(length=24), nullable=False, server_default="SMS"
            )
        )
        batch_op.add_column(
            sa.Column("sms_opt_in", sa.Boolean(), nullable=False, server_default=sa.true())
        )
        batch_op.add_column(
            sa.Column("whatsapp_opt_in", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column("email_opt_in", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("opted_out_at", sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table("escalation_records") as batch_op:
        batch_op.add_column(
            sa.Column(
                "transfer_state",
                sa.String(length=32),
                nullable=False,
                server_default="ESCALATION_CREATED",
            )
        )
        batch_op.add_column(
            sa.Column("transfer_destination_type", sa.String(length=48), nullable=True)
        )
        batch_op.add_column(sa.Column("transfer_target", sa.String(length=120), nullable=True))
        batch_op.add_column(
            sa.Column("transfer_provider_ref", sa.String(length=128), nullable=True)
        )
        batch_op.add_column(
            sa.Column("transfer_failure_reason", sa.String(length=500), nullable=True)
        )
        batch_op.add_column(
            sa.Column("staff_notified_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("transfer_requested_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(
            sa.Column("transfer_completed_at", sa.DateTime(timezone=True), nullable=True)
        )

    with op.batch_alter_table("notifications") as batch_op:
        batch_op.add_column(
            sa.Column("provider_name", sa.String(length=64), nullable=False, server_default="mock")
        )
        batch_op.add_column(sa.Column("provider_message_id", sa.String(length=160), nullable=True))
        batch_op.add_column(sa.Column("destination_masked", sa.String(length=120), nullable=True))
        batch_op.add_column(
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("last_error", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("trigger_event", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("appointment_id", sa.Uuid(), nullable=True))

    if op.get_bind().dialect.name == "postgresql":
        op.create_foreign_key(
            op.f("fk_notifications_appointment_id_appointments"),
            "notifications",
            "appointments",
            ["appointment_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.create_table(
        "telephony_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("call_id", sa.Uuid(), nullable=True),
        sa.Column("provider_name", sa.String(length=48), nullable=False),
        sa.Column("provider_event_id", sa.String(length=128), nullable=False),
        sa.Column("external_call_sid", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=48), nullable=False),
        sa.Column("transfer_state", sa.String(length=32), nullable=True),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["branch_id"],
            ["branches.id"],
            name=op.f("fk_telephony_events_branch_id_branches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["call_id"],
            ["call_sessions.id"],
            name=op.f("fk_telephony_events_call_id_call_sessions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["hospital_id"],
            ["hospitals.id"],
            name=op.f("fk_telephony_events_hospital_id_hospitals"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_telephony_events")),
        sa.UniqueConstraint(
            "hospital_id",
            "provider_name",
            "provider_event_id",
            name="uq_telephony_events_provider_id",
        ),
    )
    op.create_index(
        "ix_telephony_events_call_sid",
        "telephony_events",
        ["hospital_id", "external_call_sid"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_telephony_events_call_sid", table_name="telephony_events")
    op.drop_table("telephony_events")
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint(
            op.f("fk_notifications_appointment_id_appointments"),
            "notifications",
            type_="foreignkey",
        )
    with op.batch_alter_table("notifications") as batch_op:
        batch_op.drop_column("appointment_id")
        batch_op.drop_column("trigger_event")
        batch_op.drop_column("delivered_at")
        batch_op.drop_column("last_error")
        batch_op.drop_column("next_retry_at")
        batch_op.drop_column("retry_count")
        batch_op.drop_column("destination_masked")
        batch_op.drop_column("provider_message_id")
        batch_op.drop_column("provider_name")
    with op.batch_alter_table("escalation_records") as batch_op:
        batch_op.drop_column("transfer_completed_at")
        batch_op.drop_column("transfer_requested_at")
        batch_op.drop_column("staff_notified_at")
        batch_op.drop_column("transfer_failure_reason")
        batch_op.drop_column("transfer_provider_ref")
        batch_op.drop_column("transfer_target")
        batch_op.drop_column("transfer_destination_type")
        batch_op.drop_column("transfer_state")
    with op.batch_alter_table("patients") as batch_op:
        batch_op.drop_column("opted_out_at")
        batch_op.drop_column("email_opt_in")
        batch_op.drop_column("whatsapp_opt_in")
        batch_op.drop_column("sms_opt_in")
        batch_op.drop_column("preferred_channel")
        batch_op.drop_column("consent_source")
