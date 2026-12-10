"""PostgreSQL pgvector extension inspection and SQL activation helpers."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class PgVectorStatus:
    """Live inspection result of PostgreSQL pgvector availability."""

    dialect: str
    server_version: str | None
    extension_available: bool
    extension_installed: bool
    installed_version: str | None


async def inspect_pgvector_status(db: AsyncSession) -> PgVectorStatus:
    """Inspect whether the active database dialect supports and has `vector` enabled."""
    bind = db.get_bind()
    dialect = bind.dialect.name if bind is not None else "unknown"
    if dialect != "postgresql":
        return PgVectorStatus(
            dialect=dialect,
            server_version=None,
            extension_available=False,
            extension_installed=False,
            installed_version=None,
        )
    try:
        ver_row = (await db.execute(text("SELECT version()"))).scalar_one_or_none()
        ext_row = (
            await db.execute(
                text(
                    "SELECT default_version, installed_version "
                    "FROM pg_available_extensions WHERE name = 'vector'"
                )
            )
        ).first()
    except SQLAlchemyError:
        return PgVectorStatus(
            dialect=dialect,
            server_version=None,
            extension_available=False,
            extension_installed=False,
            installed_version=None,
        )

    if ext_row is None:
        return PgVectorStatus(
            dialect=dialect,
            server_version=str(ver_row) if ver_row else None,
            extension_available=False,
            extension_installed=False,
            installed_version=None,
        )

    installed_ver = ext_row[1]
    return PgVectorStatus(
        dialect=dialect,
        server_version=str(ver_row) if ver_row else None,
        extension_available=True,
        extension_installed=installed_ver is not None,
        installed_version=str(installed_ver) if installed_ver is not None else None,
    )


def get_pgvector_activation_sql(dimensions: int = 384) -> str:
    """Return exact idempotent SQL required once Postgres runs `pgvector/pgvector:pg16`."""
    return (
        "CREATE EXTENSION IF NOT EXISTS vector;\n"
        f"ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS embedding_vector vector({dimensions});\n"
        "CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_hnsw "
        "ON knowledge_chunks USING hnsw (embedding_vector vector_cosine_ops);"
    )
