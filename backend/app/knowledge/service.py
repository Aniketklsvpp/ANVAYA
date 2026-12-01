"""Approved hospital knowledge retrieval with adapter abstraction and DO_NOT_FABRICATE policy."""

import re
from typing import Protocol
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import ActorType
from app.models.knowledge import KnowledgeDocument
from app.schemas.knowledge import (
    KnowledgeQueryRequest,
    KnowledgeQueryResponse,
    KnowledgeSnippet,
)

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "what", "when", "where", "who",
    "how", "for", "of", "to", "in", "on", "at", "and", "or", "do", "does", "can",
    "i", "my", "we", "you", "your", "me", "about", "please", "tell", "hospital",
}

_MIN_CONFIDENCE_THRESHOLD = 0.34


def _tokenize(text: str) -> set[str]:
    tokens = set(re.findall(r"[a-z0-9]+", text.lower()))
    return {t for t in tokens if len(t) > 1 and t not in _STOPWORDS}


class KnowledgeRetrieverPort(Protocol):
    """Port interface allowing future swap to pgvector embeddings without changing routes."""

    async def search(
        self,
        db: AsyncSession,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        payload: KnowledgeQueryRequest,
    ) -> list[KnowledgeSnippet]: ...


class KeywordApprovedKnowledgeAdapter:
    """Baseline deterministic retrieval strictly over approved PostgreSQL knowledge_documents."""

    async def search(
        self,
        db: AsyncSession,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        payload: KnowledgeQueryRequest,
    ) -> list[KnowledgeSnippet]:
        stmt = select(KnowledgeDocument).where(
            KnowledgeDocument.hospital_id == hospital_id,
            KnowledgeDocument.is_approved.is_(True),
        )
        if branch_id is not None:
            stmt = stmt.where(
                or_(
                    KnowledgeDocument.branch_id == branch_id,
                    KnowledgeDocument.branch_id.is_(None),
                )
            )
        if payload.category is not None:
            stmt = stmt.where(KnowledgeDocument.category == payload.category.value)

        docs = (await db.execute(stmt)).scalars().all()
        if not docs:
            return []

        q_tokens = _tokenize(payload.query)
        if not q_tokens:
            return []

        scored: list[tuple[float, KnowledgeDocument]] = []
        for doc in docs:
            title_tokens = _tokenize(doc.title)
            body_tokens = _tokenize(doc.content)
            all_tokens = title_tokens | body_tokens
            if not all_tokens:
                continue
            overlap = q_tokens & all_tokens
            if not overlap:
                continue
            # Weighted overlap: title hits weighted higher than body hits
            title_hits = len(q_tokens & title_tokens)
            total_hits = len(overlap)
            raw_score = (total_hits + 0.5 * title_hits) / len(q_tokens)
            # Small preference for exact language match
            if doc.language == payload.language:
                raw_score = min(1.0, raw_score + 0.05)
            confidence = round(min(1.0, raw_score), 4)
            if confidence >= _MIN_CONFIDENCE_THRESHOLD:
                scored.append((confidence, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            KnowledgeSnippet(
                document_id=doc.id,
                title=doc.title,
                category=doc.category,
                content=doc.content,
                confidence=conf,
                last_verified_at=doc.last_verified_at,
            )
            for conf, doc in scored[: payload.top_k]
        ]


class PgVectorKnowledgeAdapterPlaceholder:
    """Prepared adapter hook for future pgvector semantic search (not yet enabled)."""

    async def search(
        self,
        db: AsyncSession,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        payload: KnowledgeQueryRequest,
    ) -> list[KnowledgeSnippet]:
        raise NotImplementedError("pgvector embeddings are not configured in this milestone.")


async def query_approved_knowledge(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None,
    payload: KnowledgeQueryRequest,
    actor_id: str,
    retriever: KnowledgeRetrieverPort | None = None,
) -> KnowledgeQueryResponse:
    """Query strictly approved knowledge documents; never fabricate when unmatched."""
    adapter = retriever or KeywordApprovedKnowledgeAdapter()
    snippets = await adapter.search(
        db,
        hospital_id=hospital_id,
        branch_id=branch_id,
        payload=payload,
    )

    found = len(snippets) > 0
    record_audit_log(
        db,
        hospital_id=hospital_id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="KNOWLEDGE_QUERIED",
        resource_type="knowledge_document",
        resource_id=str(snippets[0].document_id) if found else "none",
        metadata={
            "found": found,
            "result_count": len(snippets),
            "category": payload.category.value if payload.category else None,
        },
    )
    await db.commit()

    if not found:
        return KnowledgeQueryResponse(
            found=False,
            answer_policy="DO_NOT_FABRICATE",
            snippets=[],
            fallback_message="No approved hospital policy found for this query; offer human desk transfer.",
        )

    return KnowledgeQueryResponse(
        found=True,
        answer_policy="USE_ONLY_APPROVED_SNIPPETS",
        snippets=snippets,
        fallback_message=None,
    )
