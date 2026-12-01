"""Add realtime_events table for durable SSE Last-Event-ID replay.

Revision ID: 0002_realtime_events
Revises: 0001_initial_schema
Create Date: 2026-11-30
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_realtime_events"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "realtime_events",
        sa.Column("seq", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("payload", JSON_TYPE, nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["branch_id"], ["branches.id"], name=op.f("fk_realtime_events_branch_id_branches"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["hospital_id"], ["hospitals.id"], name=op.f("fk_realtime_events_hospital_id_hospitals"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("seq", name=op.f("pk_realtime_events")),
        sa.UniqueConstraint("event_id", name=op.f("uq_realtime_events_event_id")),
    )
    op.create_index("ix_realtime_events_hospital_seq", "realtime_events", ["hospital_id", "seq"], unique=False)
    op.create_index("ix_realtime_events_branch_seq", "realtime_events", ["hospital_id", "branch_id", "seq"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_realtime_events_branch_seq", table_name="realtime_events")
    op.drop_index("ix_realtime_events_hospital_seq", table_name="realtime_events")
    op.drop_table("realtime_events")
