"""Persist notification delivery webhook event IDs for replay protection.

Revision ID: 0005_notification_webhook_replay_guard
Revises: 0004_phase15_17_integrations
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_notification_webhook_replay_guard"
down_revision: str | Sequence[str] | None = "0004_phase15_17_integrations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notification_webhook_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=False),
        sa.Column("notification_id", sa.Uuid(), nullable=False),
        sa.Column("provider_name", sa.String(length=64), nullable=False),
        sa.Column("provider_event_id", sa.String(length=160), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["hospital_id"],
            ["hospitals.id"],
            name=op.f("fk_notification_webhook_events_hospital_id_hospitals"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["notification_id"],
            ["notifications.id"],
            name=op.f("fk_notification_webhook_events_notification_id_notifications"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification_webhook_events")),
        sa.UniqueConstraint(
            "hospital_id",
            "provider_name",
            "provider_event_id",
            name="uq_notification_webhook_provider_event",
        ),
    )
    op.create_index(
        "ix_notification_webhook_notification",
        "notification_webhook_events",
        ["notification_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_notification_webhook_notification",
        table_name="notification_webhook_events",
    )
    op.drop_table("notification_webhook_events")
