"""Safe knowledge document validation, ingestion, lifecycle transitions, and chunk persistence."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from fastapi import status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import (
    ActorType,
    KnowledgeCategory,
    KnowledgeDocumentStatus,
    KnowledgeReviewAction,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.database.base import utcnow
from app.knowledge.chunking import chunk_document_text, compute_sha256, normalize_document_text
from app.knowledge.embeddings import (
    EmbeddingProviderError,
    EmbeddingProviderPort,
    build_embedding_provider,
)
from app.knowledge.pgvector_support import get_pgvector_activation_sql, inspect_pgvector_status
from app.knowledge.prompt_defense import detect_prompt_injection_signals
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.models.tenant import Branch
from app.schemas.knowledge import (
    KnowledgeChunkSummary,
    KnowledgeDocumentIngestRequest,
    KnowledgeDocumentListResponse,
    KnowledgeDocumentRecord,
    KnowledgeDocumentReingestRequest,
    KnowledgeDocumentReviewRequest,
    KnowledgeSubsystemStatusResponse,
)

_ALLOWED_FORMATS = {"txt", "md", "text"}


def validate_upload_format_and_decode(
    *,
    filename: str | None,
    raw_bytes: bytes,
    max_bytes: int,
) -> tuple[str, str]:
    """Validate uploaded filename suffix, byte limits, and UTF-8 text integrity."""
    if len(raw_bytes) == 0:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "EMPTY_DOCUMENT",
            "Uploaded document cannot be empty.",
        )
    if len(raw_bytes) > max_bytes:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "DOCUMENT_TOO_LARGE",
            f"Document exceeds maximum allowed size of {max_bytes} bytes.",
        )

    suffix = Path(filename).suffix.lower().lstrip(".") if filename else "txt"
    if suffix not in {"txt", "md", "markdown"}:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "UNSUPPORTED_DOCUMENT_FORMAT",
            f"Unsupported document format '.{suffix or 'unknown'}'. Only UTF-8 .txt and .md files are supported.",
        )
    fmt = "md" if suffix == "markdown" else suffix

    if b"\x00" in raw_bytes:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "MALFORMED_DOCUMENT",
            "Binary or null-byte content is not permitted in text policy documents.",
        )
    try:
        decoded = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "MALFORMED_DOCUMENT",
            "Document must be valid UTF-8 encoded text.",
        ) from exc
    return fmt, decoded


def _validate_normalized_text(
    *,
    content: str,
    source_format: str,
    max_bytes: int,
) -> tuple[str, str]:
    if source_format not in _ALLOWED_FORMATS:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "UNSUPPORTED_DOCUMENT_FORMAT",
            f"Unsupported format '{source_format}'. Supported: txt, md, text.",
        )
    if "\x00" in content:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "MALFORMED_DOCUMENT",
            "Document text contains invalid null bytes.",
        )
    raw_size = len(content.encode("utf-8"))
    if raw_size > max_bytes:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "DOCUMENT_TOO_LARGE",
            f"Document exceeds maximum allowed size of {max_bytes} bytes.",
        )
    normalized = normalize_document_text(content)
    if not normalized:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "EMPTY_DOCUMENT",
            "Document contains no extractable text after whitespace normalization.",
        )
    return normalized, compute_sha256(normalized)


async def _validate_branch_in_hospital(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None,
) -> None:
    if branch_id is None:
        return
    row = (
        await db.execute(
            select(Branch.id).where(Branch.id == branch_id, Branch.hospital_id == hospital_id)
        )
    ).scalar_one_or_none()
    if row is None:
        raise AppError(
            status.HTTP_404_NOT_FOUND,
            "BRANCH_NOT_FOUND",
            "Branch does not belong to the authenticated hospital.",
        )


async def _materialize_document_chunks(
    db: AsyncSession,
    *,
    doc: KnowledgeDocument,
    settings: Settings,
    embedder: EmbeddingProviderPort | None,
) -> tuple[int, int, str | None]:
    """Replace versioned chunks for `doc` cleanly and compute embeddings if provider is ready."""
    await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id))

    candidates = chunk_document_text(
        document_id=doc.id,
        version=doc.version,
        title=doc.title,
        text=doc.content,
        chunk_size_chars=settings.rag_chunk_size_chars,
        chunk_overlap_chars=settings.rag_chunk_overlap_chars,
    )
    if not candidates:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "EMPTY_DOCUMENT",
            "Document yielded zero semantic chunks.",
        )

    vectors: list[list[float]] | None = None
    model_id: str | None = None
    dims: int | None = None
    ingestion_error: str | None = None

    provider = embedder or build_embedding_provider(settings)
    if provider.is_available():
        try:
            texts = [
                f"{c.section_heading or doc.title}\n{c.content}" for c in candidates
            ]
            emb_results = await provider.embed_documents(texts)
            if len(emb_results) == len(candidates):
                vectors = [item.vector for item in emb_results]
                model_id = emb_results[0].model_id
                dims = emb_results[0].dimensions
        except EmbeddingProviderError as exc:
            ingestion_error = str(exc)[:300]

    embedded_count = 0
    for idx, cand in enumerate(candidates):
        vec = vectors[idx] if vectors is not None else None
        if vec is not None:
            embedded_count += 1
        db.add(
            KnowledgeChunk(
                id=cand.chunk_id,
                hospital_id=doc.hospital_id,
                branch_id=doc.branch_id,
                document_id=doc.id,
                document_version=doc.version,
                chunk_index=cand.chunk_index,
                section_heading=cand.section_heading,
                page_number=cand.page_number,
                content=cand.content,
                content_sha256=cand.content_sha256,
                token_count=cand.token_count,
                embedding=vec,
                embedding_model=model_id if vec is not None else None,
                embedding_dimensions=dims if vec is not None else None,
                metadata_json={
                    "title": doc.title,
                    "category": doc.category,
                    "language": doc.language,
                    "version": doc.version,
                },
            )
        )
    doc.ingestion_error = ingestion_error
    await db.flush()
    return len(candidates), embedded_count, ingestion_error


async def _serialize_document(
    db: AsyncSession,
    doc: KnowledgeDocument,
    *,
    include_chunks: bool = False,
) -> KnowledgeDocumentRecord:
    chunks = (
        await db.execute(
            select(KnowledgeChunk)
            .where(KnowledgeChunk.document_id == doc.id)
            .order_by(KnowledgeChunk.chunk_index.asc())
        )
    ).scalars().all()
    embedded_count = sum(1 for c in chunks if c.embedding is not None)
    chunk_items = (
        [
            KnowledgeChunkSummary(
                chunk_id=c.id,
                chunk_index=c.chunk_index,
                document_version=c.document_version,
                section_heading=c.section_heading,
                page_number=c.page_number,
                token_count=c.token_count,
                has_embedding=c.embedding is not None,
                embedding_model=c.embedding_model,
                embedding_dimensions=c.embedding_dimensions,
                content_preview=c.content[:180],
            )
            for c in chunks
        ]
        if include_chunks
        else None
    )
    return KnowledgeDocumentRecord(
        document_id=doc.id,
        hospital_id=doc.hospital_id,
        branch_id=doc.branch_id,
        title=doc.title,
        category=doc.category,
        language=doc.language,
        status=KnowledgeDocumentStatus(doc.status),
        is_approved=doc.is_approved,
        version=doc.version,
        source_format=doc.source_format,
        source_filename=doc.source_filename,
        chunk_count=len(chunks),
        embedded_chunk_count=embedded_count,
        submitted_by=doc.submitted_by,
        approved_by=doc.approved_by,
        rejection_reason=doc.rejection_reason,
        ingestion_error=doc.ingestion_error,
        prompt_injection_warnings=detect_prompt_injection_signals(doc.content),
        ingested_at=doc.ingested_at,
        last_verified_at=doc.last_verified_at,
        chunks=chunk_items,
    )


async def ingest_knowledge_document(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    default_branch_id: UUID | None,
    payload: KnowledgeDocumentIngestRequest,
    actor_id: str,
    settings: Settings | None = None,
    embedder: EmbeddingProviderPort | None = None,
) -> KnowledgeDocumentRecord:
    """Ingest a validated hospital policy document; never auto-approves uploaded content."""
    cfg = settings or get_settings()
    target_branch_id = payload.branch_id if payload.branch_id is not None else default_branch_id
    await _validate_branch_in_hospital(db, hospital_id=hospital_id, branch_id=target_branch_id)

    normalized, content_hash = _validate_normalized_text(
        content=payload.content,
        source_format=payload.source_format,
        max_bytes=cfg.rag_max_document_bytes,
    )

    # Prevent duplicate active ingestion within the hospital/branch scope
    dup_stmt = select(KnowledgeDocument).where(
        KnowledgeDocument.hospital_id == hospital_id,
        KnowledgeDocument.content_sha256 == content_hash,
        KnowledgeDocument.status != KnowledgeDocumentStatus.ARCHIVED.value,
    )
    if target_branch_id is None:
        dup_stmt = dup_stmt.where(KnowledgeDocument.branch_id.is_(None))
    else:
        dup_stmt = dup_stmt.where(KnowledgeDocument.branch_id == target_branch_id)

    if (await db.execute(dup_stmt)).scalar_one_or_none() is not None:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "DUPLICATE_DOCUMENT",
            "An identical non-archived policy document already exists for this hospital scope.",
        )

    initial_status = (
        KnowledgeDocumentStatus.PENDING_APPROVAL
        if payload.submit_for_approval
        else KnowledgeDocumentStatus.UPLOADED
    )
    now = utcnow()
    doc = KnowledgeDocument(
        hospital_id=hospital_id,
        branch_id=target_branch_id,
        title=payload.title.strip(),
        category=payload.category.value,
        language=payload.language.strip().lower(),
        content=normalized,
        is_approved=False,  # Strict invariant: uploaded documents NEVER auto-approve
        status=initial_status.value,
        version=1,
        source_format=payload.source_format,
        source_filename=payload.source_filename,
        content_sha256=content_hash,
        submitted_by=actor_id,
        approved_by=None,
        ingested_at=now,
        last_verified_at=now,
    )
    db.add(doc)
    await db.flush()

    chunk_count, embedded_count, ingestion_err = await _materialize_document_chunks(
        db,
        doc=doc,
        settings=cfg,
        embedder=embedder,
    )
    injection_warnings = detect_prompt_injection_signals(normalized)

    record_audit_log(
        db,
        hospital_id=hospital_id,
        actor_type=ActorType.SUPERVISOR,
        actor_id=actor_id,
        action="KNOWLEDGE_INGESTED",
        resource_type="knowledge_document",
        resource_id=str(doc.id),
        metadata={
            "status": doc.status,
            "version": doc.version,
            "chunk_count": chunk_count,
            "embedded_chunk_count": embedded_count,
            "prompt_injection_signals_count": len(injection_warnings),
            "had_ingestion_error": ingestion_err is not None,
        },
    )
    await db.commit()
    await db.refresh(doc)
    return await _serialize_document(db, doc, include_chunks=True)


async def list_knowledge_documents(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None = None,
    status_filter: KnowledgeDocumentStatus | None = None,
    category_filter: KnowledgeCategory | None = None,
) -> KnowledgeDocumentListResponse:
    """List tenant-scoped knowledge documents across lifecycle states for supervisor inspection."""
    stmt = select(KnowledgeDocument).where(KnowledgeDocument.hospital_id == hospital_id)
    if branch_id is not None:
        stmt = stmt.where(
            (KnowledgeDocument.branch_id == branch_id) | KnowledgeDocument.branch_id.is_(None)
        )
    if status_filter is not None:
        stmt = stmt.where(KnowledgeDocument.status == status_filter.value)
    if category_filter is not None:
        stmt = stmt.where(KnowledgeDocument.category == category_filter.value)
    stmt = stmt.order_by(KnowledgeDocument.updated_at.desc())

    docs = (await db.execute(stmt)).scalars().all()
    items = [await _serialize_document(db, doc, include_chunks=False) for doc in docs]
    return KnowledgeDocumentListResponse(documents=items)


async def get_knowledge_document(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    document_id: UUID,
) -> KnowledgeDocumentRecord:
    doc = (
        await db.execute(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise AppError(
            status.HTTP_404_NOT_FOUND,
            "DOCUMENT_NOT_FOUND",
            "Knowledge document not found for this hospital.",
        )
    return await _serialize_document(db, doc, include_chunks=True)


async def submit_document_for_approval(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    document_id: UUID,
    actor_id: str,
) -> KnowledgeDocumentRecord:
    doc = (
        await db.execute(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "DOCUMENT_NOT_FOUND", "Knowledge document not found.")
    if doc.status not in {
        KnowledgeDocumentStatus.UPLOADED.value,
        KnowledgeDocumentStatus.REJECTED.value,
    }:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "INVALID_DOCUMENT_TRANSITION",
            f"Cannot submit document in status '{doc.status}' for approval.",
        )

    doc.status = KnowledgeDocumentStatus.PENDING_APPROVAL.value
    doc.is_approved = False
    doc.rejection_reason = None
    doc.submitted_by = actor_id
    record_audit_log(
        db,
        hospital_id=hospital_id,
        actor_type=ActorType.SUPERVISOR,
        actor_id=actor_id,
        action="KNOWLEDGE_SUBMITTED",
        resource_type="knowledge_document",
        resource_id=str(doc.id),
        metadata={"version": doc.version, "status": doc.status},
    )
    await db.commit()
    await db.refresh(doc)
    return await _serialize_document(db, doc, include_chunks=True)


async def review_knowledge_document(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    document_id: UUID,
    payload: KnowledgeDocumentReviewRequest,
    actor_id: str,
) -> KnowledgeDocumentRecord:
    doc = (
        await db.execute(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "DOCUMENT_NOT_FOUND", "Knowledge document not found.")

    if payload.action == KnowledgeReviewAction.APPROVE:
        if doc.status not in {
            KnowledgeDocumentStatus.UPLOADED.value,
            KnowledgeDocumentStatus.PENDING_APPROVAL.value,
        }:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "INVALID_DOCUMENT_TRANSITION",
                f"Cannot approve document in status '{doc.status}'.",
            )
        doc.status = KnowledgeDocumentStatus.APPROVED.value
        doc.is_approved = True
        doc.approved_by = actor_id
        doc.rejection_reason = None
        doc.last_verified_at = utcnow()
        audit_action = "KNOWLEDGE_APPROVED"
    elif payload.action == KnowledgeReviewAction.REJECT:
        if not (payload.rejection_reason and payload.rejection_reason.strip()):
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "VALIDATION_ERROR",
                "rejection_reason is required when rejecting a knowledge document.",
            )
        doc.status = KnowledgeDocumentStatus.REJECTED.value
        doc.is_approved = False
        doc.approved_by = None
        doc.rejection_reason = payload.rejection_reason.strip()
        audit_action = "KNOWLEDGE_REJECTED"
    else:
        doc.status = KnowledgeDocumentStatus.ARCHIVED.value
        doc.is_approved = False
        audit_action = "KNOWLEDGE_ARCHIVED"

    record_audit_log(
        db,
        hospital_id=hospital_id,
        actor_type=ActorType.SUPERVISOR,
        actor_id=actor_id,
        action=audit_action,
        resource_type="knowledge_document",
        resource_id=str(doc.id),
        metadata={"version": doc.version, "status": doc.status},
    )
    await db.commit()
    await db.refresh(doc)
    return await _serialize_document(db, doc, include_chunks=True)


async def reingest_knowledge_document(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    document_id: UUID,
    payload: KnowledgeDocumentReingestRequest,
    actor_id: str,
    settings: Settings | None = None,
    embedder: EmbeddingProviderPort | None = None,
) -> KnowledgeDocumentRecord:
    """Update and re-chunk/re-embed an existing document, incrementing version and requiring re-approval."""
    cfg = settings or get_settings()
    doc = (
        await db.execute(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "DOCUMENT_NOT_FOUND", "Knowledge document not found.")

    normalized, content_hash = _validate_normalized_text(
        content=payload.content,
        source_format=payload.source_format,
        max_bytes=cfg.rag_max_document_bytes,
    )
    if payload.title is not None:
        doc.title = payload.title.strip()
    doc.content = normalized
    doc.content_sha256 = content_hash
    doc.source_format = payload.source_format
    if payload.source_filename is not None:
        doc.source_filename = payload.source_filename
    doc.version += 1
    doc.status = KnowledgeDocumentStatus.PENDING_APPROVAL.value
    doc.is_approved = False  # Updated policy MUST be re-approved before voice retrieval
    doc.approved_by = None
    doc.rejection_reason = None
    doc.ingested_at = utcnow()

    chunk_count, embedded_count, ingestion_err = await _materialize_document_chunks(
        db,
        doc=doc,
        settings=cfg,
        embedder=embedder,
    )
    record_audit_log(
        db,
        hospital_id=hospital_id,
        actor_type=ActorType.SUPERVISOR,
        actor_id=actor_id,
        action="KNOWLEDGE_REINGESTED",
        resource_type="knowledge_document",
        resource_id=str(doc.id),
        metadata={
            "version": doc.version,
            "status": doc.status,
            "chunk_count": chunk_count,
            "embedded_chunk_count": embedded_count,
            "had_ingestion_error": ingestion_err is not None,
        },
    )
    await db.commit()
    await db.refresh(doc)
    return await _serialize_document(db, doc, include_chunks=True)


async def backfill_knowledge_chunks(
    db: AsyncSession,
    *,
    hospital_id: UUID | None = None,
    settings: Settings | None = None,
    embedder: EmbeddingProviderPort | None = None,
) -> dict[str, int]:
    """Chunk and embed any existing documents missing current-version chunks or embeddings."""
    cfg = settings or get_settings()
    provider = embedder or build_embedding_provider(cfg)
    stmt = select(KnowledgeDocument)
    if hospital_id is not None:
        stmt = stmt.where(KnowledgeDocument.hospital_id == hospital_id)
    docs = (await db.execute(stmt)).scalars().all()

    processed_docs = 0
    total_chunks = 0
    embedded_chunks = 0
    for doc in docs:
        existing_chunks = (
            await db.execute(
                select(KnowledgeChunk).where(
                    KnowledgeChunk.document_id == doc.id,
                    KnowledgeChunk.document_version == doc.version,
                )
            )
        ).scalars().all()
        needs_rebuild = (not existing_chunks) or (
            provider.is_available()
            and any(
                c.embedding is None
                or c.embedding_model != provider.model_id
                or c.embedding_dimensions != provider.dimensions
                for c in existing_chunks
            )
        )
        if not needs_rebuild:
            continue
        if not doc.content_sha256:
            doc.content_sha256 = compute_sha256(normalize_document_text(doc.content))
        c_cnt, e_cnt, _ = await _materialize_document_chunks(
            db, doc=doc, settings=cfg, embedder=provider
        )
        processed_docs += 1
        total_chunks += c_cnt
        embedded_chunks += e_cnt

    await db.commit()
    return {
        "processed_documents": processed_docs,
        "chunks_written": total_chunks,
        "chunks_embedded": embedded_chunks,
    }


async def get_knowledge_subsystem_status(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    settings: Settings | None = None,
    embedder: EmbeddingProviderPort | None = None,
) -> KnowledgeSubsystemStatusResponse:
    """Return honest RAG readiness, pgvector extension status, and chunk/embedding coverage."""
    cfg = settings or get_settings()
    pgv = await inspect_pgvector_status(db)
    provider = embedder or build_embedding_provider(cfg)
    embeddings_ready = provider.is_available()

    total_docs = (
        await db.execute(
            select(func.count(KnowledgeDocument.id)).where(
                KnowledgeDocument.hospital_id == hospital_id
            )
        )
    ).scalar_one()
    approved_docs = (
        await db.execute(
            select(func.count(KnowledgeDocument.id)).where(
                KnowledgeDocument.hospital_id == hospital_id,
                KnowledgeDocument.is_approved.is_(True),
                KnowledgeDocument.status == KnowledgeDocumentStatus.APPROVED.value,
            )
        )
    ).scalar_one()
    pending_docs = (
        await db.execute(
            select(func.count(KnowledgeDocument.id)).where(
                KnowledgeDocument.hospital_id == hospital_id,
                KnowledgeDocument.status.in_(
                    [
                        KnowledgeDocumentStatus.UPLOADED.value,
                        KnowledgeDocumentStatus.PENDING_APPROVAL.value,
                    ]
                ),
            )
        )
    ).scalar_one()
    total_chunks = (
        await db.execute(
            select(func.count(KnowledgeChunk.id)).where(
                KnowledgeChunk.hospital_id == hospital_id
            )
        )
    ).scalar_one()
    matching_embedded = (
        await db.execute(
            select(func.count(KnowledgeChunk.id)).where(
                KnowledgeChunk.hospital_id == hospital_id,
                KnowledgeChunk.embedding_model == provider.model_id,
                KnowledgeChunk.embedding_dimensions == provider.dimensions,
                KnowledgeChunk.embedding.is_not(None),
            )
        )
    ).scalar_one()

    hint = (
        "pgvector active in PostgreSQL."
        if pgv.extension_installed
        else "pgvector extension is unavailable on current PostgreSQL instance; "
        "exact cosine vector similarity runs in NumPy over PostgreSQL JSONB embeddings "
        "with keyword fallback. To activate native pgvector ANN index: "
        + get_pgvector_activation_sql(provider.dimensions).replace("\n", " ")
    )
    return KnowledgeSubsystemStatusResponse(
        pgvector_available=pgv.extension_available,
        pgvector_installed=pgv.extension_installed,
        pgvector_activation_hint=hint,
        embedding_provider=cfg.embedding_provider,
        embedding_model=provider.model_id,
        embedding_dimensions=provider.dimensions,
        embeddings_ready=embeddings_ready,
        keyword_fallback_active=True,
        total_documents=int(total_docs),
        approved_documents=int(approved_docs),
        pending_documents=int(pending_docs),
        total_chunks=int(total_chunks),
        embedded_chunks_matching_model=int(matching_embedded),
    )
