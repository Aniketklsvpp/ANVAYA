"""Add knowledge document lifecycle columns and knowledge_chunks table for Phase 14 RAG.

Revision ID: 0003_rag_knowledge_chunks
Revises: 0002_realtime_events
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_rag_knowledge_chunks"
down_revision: str | Sequence[str] | None = "0002_realtime_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    with op.batch_alter_table("knowledge_documents") as batch_op:
        batch_op.add_column(
            sa.Column("status", sa.String(length=24), nullable=False, server_default="APPROVED")
        )
        batch_op.add_column(
            sa.Column("version", sa.Integer(), nullable=False, server_default="1")
        )
        batch_op.add_column(
            sa.Column("source_format", sa.String(length=24), nullable=False, server_default="text")
        )
        batch_op.add_column(sa.Column("source_filename", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("content_sha256", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("submitted_by", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("approved_by", sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column("rejection_reason", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("ingestion_error", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "ingested_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            )
        )

    # Preserve accurate lifecycle status for any pre-existing unapproved rows
    op.execute(
        sa.text(
            "UPDATE knowledge_documents SET status = 'PENDING_APPROVAL' WHERE is_approved = FALSE"
        )
    )

    op.create_index(
        "ix_knowledge_hospital_status",
        "knowledge_documents",
        ["hospital_id", "status", "is_approved"],
        unique=False,
    )
    op.create_index(
        "ix_knowledge_hospital_sha",
        "knowledge_documents",
        ["hospital_id", "content_sha256"],
        unique=False,
    )

    op.create_table(
        "knowledge_chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("hospital_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("document_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("section_heading", sa.String(length=255), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embedding", JSON_TYPE, nullable=True),
        sa.Column("embedding_model", sa.String(length=128), nullable=True),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=True),
        sa.Column("metadata_json", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["branch_id"],
            ["branches.id"],
            name=op.f("fk_knowledge_chunks_branch_id_branches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["knowledge_documents.id"],
            name=op.f("fk_knowledge_chunks_document_id_knowledge_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["hospital_id"],
            ["hospitals.id"],
            name=op.f("fk_knowledge_chunks_hospital_id_hospitals"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_chunks")),
        sa.UniqueConstraint(
            "document_id",
            "document_version",
            "chunk_index",
            name="uq_knowledge_chunk_doc_ver_idx",
        ),
    )
    op.create_index(
        "ix_knowledge_chunks_scope",
        "knowledge_chunks",
        ["hospital_id", "branch_id", "document_id"],
        unique=False,
    )
    op.create_index(
        "ix_knowledge_chunks_embed_ver",
        "knowledge_chunks",
        ["hospital_id", "embedding_model", "embedding_dimensions"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_knowledge_chunks_embed_ver", table_name="knowledge_chunks")
    op.drop_index("ix_knowledge_chunks_scope", table_name="knowledge_chunks")
    op.drop_table("knowledge_chunks")
    op.drop_index("ix_knowledge_hospital_sha", table_name="knowledge_documents")
    op.drop_index("ix_knowledge_hospital_status", table_name="knowledge_documents")
    with op.batch_alter_table("knowledge_documents") as batch_op:
        batch_op.drop_column("ingested_at")
        batch_op.drop_column("ingestion_error")
        batch_op.drop_column("rejection_reason")
        batch_op.drop_column("approved_by")
        batch_op.drop_column("submitted_by")
        batch_op.drop_column("content_sha256")
        batch_op.drop_column("source_filename")
        batch_op.drop_column("source_format")
        batch_op.drop_column("version")
        batch_op.drop_column("status")
