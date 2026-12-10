"""Approved hospital knowledge retrieval: keyword fallback + local hybrid vector RAG."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Literal, Protocol
from uuid import UUID

import numpy as np
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import ActorType, KnowledgeDocumentStatus
from app.core.config import Settings, get_settings
from app.knowledge.embeddings import (
    EmbeddingProviderError,
    EmbeddingProviderPort,
    build_embedding_provider,
)
from app.knowledge.prompt_defense import sanitize_snippet_content
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.schemas.knowledge import (
    KnowledgeQueryRequest,
    KnowledgeQueryResponse,
    KnowledgeSnippet,
)

logger = logging.getLogger("anvaya.knowledge.retrieval")

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "what", "when", "where", "who",
    "how", "for", "of", "to", "in", "on", "at", "and", "or", "do", "does", "can",
    "i", "my", "we", "you", "your", "me", "about", "please", "tell", "hospital",
}

_MIN_CONFIDENCE_THRESHOLD = 0.34
_GENERIC_QUERY_TOKENS = {
    "policy",
    "rules",
    "info",
    "information",
    "details",
    "help",
    "hours",
    "before",
    "after",
    "bring",
    "into",
    "patient",
    "patients",
    "room",
    "rooms",
    "scan",
    "scans",
    "scanning",
    "someone",
    "person",
    "have",
    "need",
    "required",
    "precautions",
}


def _tokenize(text: str) -> set[str]:
    tokens = set(re.findall(r"[a-z0-9]+", text.lower()))
    return {t for t in tokens if len(t) > 1 and t not in _STOPWORDS}


def _score_keyword_unit(
    *,
    query: str,
    language: str,
    title: str,
    body: str,
    doc_language: str,
) -> float:
    q_tokens = _tokenize(query)
    if not q_tokens:
        return 0.0
    title_tokens = _tokenize(title)
    body_tokens = _tokenize(body)
    all_tokens = title_tokens | body_tokens
    if not all_tokens:
        return 0.0
    overlap = q_tokens & all_tokens
    if not overlap:
        return 0.0
    title_hits = len(q_tokens & title_tokens)
    total_hits = len(overlap)
    # Require >= 2 overlapping tokens for multi-term queries before adding title/language boosts
    if len(q_tokens) >= 3 and total_hits == 1:
        return round(total_hits / len(q_tokens), 4)
    raw_score = (total_hits + 0.5 * title_hits) / len(q_tokens)
    if doc_language == language:
        raw_score = min(1.0, raw_score + 0.05)
    return round(min(1.0, raw_score), 4)


def _has_minimum_lexical_support(*, query: str, title: str, body: str) -> bool:
    """Require two informative lexical anchors for multi-term vector matches."""
    query_tokens = _tokenize(query) - _GENERIC_QUERY_TOKENS
    if len(query_tokens) < 2:
        return True

    document_tokens = _tokenize(f"{title} {body}")
    matched_tokens = 0
    for query_token in query_tokens:
        if query_token in document_tokens:
            matched_tokens += 1
            continue
        if len(query_token) >= 5 and any(
            len(document_token) >= 5
            and SequenceMatcher(None, query_token, document_token).ratio() >= 0.9
            for document_token in document_tokens
        ):
            matched_tokens += 1
    return matched_tokens >= 2


def _calibrate_cosine_similarity(raw_cosine: float, model_id: str) -> float:
    """Calibrate raw cosine similarity into [0, 1] accounting for E5 dense score clustering."""
    lowered = model_id.lower()
    if "e5" in lowered:
        # E5 small models cluster unrelated sentence cosine similarity around ~0.72–0.77
        floor, ceiling = 0.78, 0.92
    else:
        floor, ceiling = 0.25, 0.85
    if raw_cosine <= floor:
        return 0.0
    scaled = (raw_cosine - floor) / (ceiling - floor)
    return round(min(1.0, max(0.0, scaled)), 4)


class KnowledgeRetrieverPort(Protocol):
    """Port interface allowing keyword, hybrid vector, or pgvector implementations."""

    async def search(
        self,
        db: AsyncSession,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        payload: KnowledgeQueryRequest,
    ) -> list[KnowledgeSnippet]: ...


def _approved_doc_filters(
    *,
    hospital_id: UUID,
    branch_id: UUID | None,
    payload: KnowledgeQueryRequest,
) -> list[Any]:
    filters: list[Any] = [
        KnowledgeDocument.hospital_id == hospital_id,
        KnowledgeDocument.is_approved.is_(True),
        KnowledgeDocument.status == KnowledgeDocumentStatus.APPROVED.value,
    ]
    if branch_id is not None:
        filters.append(
            or_(
                KnowledgeDocument.branch_id == branch_id,
                KnowledgeDocument.branch_id.is_(None),
            )
        )
    else:
        # When no branch header is supplied, never leak branch-specific policies unexpectedly
        filters.append(KnowledgeDocument.branch_id.is_(None))
    if payload.category is not None:
        filters.append(KnowledgeDocument.category == payload.category.value)
    return filters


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
            *_approved_doc_filters(
                hospital_id=hospital_id,
                branch_id=branch_id,
                payload=payload,
            )
        )
        docs = (await db.execute(stmt)).scalars().all()
        if not docs:
            return []

        scored: list[tuple[float, KnowledgeDocument]] = []
        for doc in docs:
            confidence = _score_keyword_unit(
                query=payload.query,
                language=payload.language,
                title=doc.title,
                body=doc.content,
                doc_language=doc.language,
            )
            if confidence >= _MIN_CONFIDENCE_THRESHOLD:
                scored.append((confidence, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            KnowledgeSnippet(
                document_id=doc.id,
                title=doc.title,
                category=doc.category,
                content=sanitize_snippet_content(doc.content),
                confidence=conf,
                last_verified_at=doc.last_verified_at,
                section_heading=doc.title,
                retrieval_mode="keyword",
            )
            for conf, doc in scored[: payload.top_k]
        ]


@dataclass(frozen=True)
class _CandidateUnit:
    doc: KnowledgeDocument
    chunk_id: UUID | None
    section_heading: str | None
    page_number: int | None
    content: str
    embedding: list[float] | None
    embedding_model: str | None
    embedding_dimensions: int | None


class HybridApprovedKnowledgeAdapter:
    """Hybrid keyword + dense vector retriever over approved chunked documents with keyword fallback."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        embedder: EmbeddingProviderPort | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._embedder = embedder

    async def search_with_diagnostics(
        self,
        db: AsyncSession,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        payload: KnowledgeQueryRequest,
    ) -> tuple[list[KnowledgeSnippet], str]:
        stmt = select(KnowledgeDocument).where(
            *_approved_doc_filters(
                hospital_id=hospital_id,
                branch_id=branch_id,
                payload=payload,
            )
        )
        docs = (await db.execute(stmt)).scalars().all()
        if not docs:
            return [], "none"

        doc_map = {doc.id: doc for doc in docs}
        chunks = (
            await db.execute(
                select(KnowledgeChunk)
                .where(
                    KnowledgeChunk.hospital_id == hospital_id,
                    KnowledgeChunk.document_id.in_(list(doc_map.keys())),
                )
                .order_by(KnowledgeChunk.document_id, KnowledgeChunk.chunk_index.asc())
            )
        ).scalars().all()

        chunks_by_doc: dict[UUID, list[KnowledgeChunk]] = {}
        for ch in chunks:
            if ch.document_version == doc_map[ch.document_id].version:
                chunks_by_doc.setdefault(ch.document_id, []).append(ch)

        units: list[_CandidateUnit] = []
        for doc in docs:
            doc_chunks = chunks_by_doc.get(doc.id, [])
            if doc_chunks:
                for ch in doc_chunks:
                    units.append(
                        _CandidateUnit(
                            doc=doc,
                            chunk_id=ch.id,
                            section_heading=ch.section_heading,
                            page_number=ch.page_number,
                            content=ch.content,
                            embedding=ch.embedding,
                            embedding_model=ch.embedding_model,
                            embedding_dimensions=ch.embedding_dimensions,
                        )
                    )
            else:
                units.append(
                    _CandidateUnit(
                        doc=doc,
                        chunk_id=None,
                        section_heading=doc.title,
                        page_number=None,
                        content=doc.content,
                        embedding=None,
                        embedding_model=None,
                        embedding_dimensions=None,
                    )
                )

        provider = self._embedder or build_embedding_provider(self._settings)
        vec_scores: dict[int, float] = {}
        used_vector = False

        if provider.is_available():
            eligible_indices = [
                idx
                for idx, u in enumerate(units)
                if (
                    u.embedding is not None
                    and u.embedding_model == provider.model_id
                    and u.embedding_dimensions == provider.dimensions
                    and len(u.embedding) == provider.dimensions
                )
            ]
            if eligible_indices:
                try:
                    q_emb = await provider.embed_query(payload.query)
                    q_vec = np.asarray(q_emb.vector, dtype=np.float32)
                    mat = np.asarray(
                        [units[idx].embedding for idx in eligible_indices],
                        dtype=np.float32,
                    )
                    norms = np.linalg.norm(mat, axis=1, keepdims=True)
                    norms = np.where(norms > 1e-12, norms, 1.0)
                    mat_norm = mat / norms
                    raw_sims = mat_norm @ q_vec
                    for pos, unit_idx in enumerate(eligible_indices):
                        raw_cos = float(raw_sims[pos])
                        vec_scores[unit_idx] = _calibrate_cosine_similarity(
                            raw_cos, provider.model_id
                        )
                    used_vector = True
                except (EmbeddingProviderError, ValueError, TypeError) as exc:
                    logger.warning("knowledge_vector_search_fallback: %s", type(exc).__name__)
                    used_vector = False

        kw_w = self._settings.rag_keyword_weight
        vec_w = self._settings.rag_vector_weight
        min_threshold = self._settings.rag_min_relevance_score

        best_per_doc: dict[UUID, tuple[float, _CandidateUnit, str]] = {}
        for idx, unit in enumerate(units):
            if used_vector and idx in vec_scores and not _has_minimum_lexical_support(
                query=payload.query,
                title=f"{unit.doc.title} {unit.section_heading or ''}",
                body=unit.content,
            ):
                continue

            s_kw = _score_keyword_unit(
                query=payload.query,
                language=payload.language,
                title=f"{unit.doc.title} {unit.section_heading or ''}",
                body=unit.content,
                doc_language=unit.doc.language,
            )
            s_vec = vec_scores.get(idx, 0.0) if used_vector else 0.0

            if used_vector and idx in vec_scores:
                # Preserve exact high-confidence keyword hits cleanly while rewarding hybrid consensus
                hybrid = round(min(1.0, kw_w * s_kw + vec_w * s_vec), 4)
                final_score = max(hybrid, round(s_kw * 0.9, 4) if s_kw >= 0.6 else 0.0, s_vec)
                mode = "hybrid" if s_kw > 0.0 and s_vec > 0.0 else ("vector" if s_vec >= s_kw else "keyword")
            else:
                final_score = s_kw
                mode = "keyword"

            effective_threshold = (
                min_threshold if used_vector else max(min_threshold, _MIN_CONFIDENCE_THRESHOLD)
            )
            if final_score < effective_threshold:
                continue

            existing = best_per_doc.get(unit.doc.id)
            if existing is None or final_score > existing[0]:
                best_per_doc[unit.doc.id] = (final_score, unit, mode)

        ranked = sorted(best_per_doc.values(), key=lambda item: item[0], reverse=True)
        snippets = [
            KnowledgeSnippet(
                document_id=unit.doc.id,
                title=unit.doc.title,
                category=unit.doc.category,
                content=sanitize_snippet_content(unit.content),
                confidence=score,
                last_verified_at=unit.doc.last_verified_at,
                section_heading=unit.section_heading,
                page_number=unit.page_number,
                chunk_id=unit.chunk_id,
                retrieval_mode=mode,
            )
            for score, unit, mode in ranked[: payload.top_k]
        ]
        overall_mode = "hybrid" if used_vector else ("keyword" if snippets else "none")
        if not snippets:
            overall_mode = "none"
        return snippets, overall_mode

    async def search(
        self,
        db: AsyncSession,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        payload: KnowledgeQueryRequest,
    ) -> list[KnowledgeSnippet]:
        snippets, _mode = await self.search_with_diagnostics(
            db,
            hospital_id=hospital_id,
            branch_id=branch_id,
            payload=payload,
        )
        return snippets


class PgVectorKnowledgeAdapterPlaceholder:
    """Legacy symbol preserved; delegates fail-explicitly if called directly without pgvector."""

    async def search(
        self,
        db: AsyncSession,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        payload: KnowledgeQueryRequest,
    ) -> list[KnowledgeSnippet]:
        raise NotImplementedError(
            "Use HybridApprovedKnowledgeAdapter for local vector/hybrid retrieval with keyword fallback."
        )


async def query_approved_knowledge(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None,
    payload: KnowledgeQueryRequest,
    actor_id: str,
    retriever: KnowledgeRetrieverPort | None = None,
) -> KnowledgeQueryResponse:
    """Query strictly approved knowledge documents/chunks; never fabricate when unmatched."""
    adapter = retriever or HybridApprovedKnowledgeAdapter()
    retrieval_mode = "keyword"
    if isinstance(adapter, HybridApprovedKnowledgeAdapter):
        snippets, retrieval_mode = await adapter.search_with_diagnostics(
            db,
            hospital_id=hospital_id,
            branch_id=branch_id,
            payload=payload,
        )
    else:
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
            "retrieval_mode": retrieval_mode if found else "none",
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
            retrieval_mode="none",
        )

    final_mode: Literal["hybrid", "keyword", "vector"] = (
        "hybrid"
        if retrieval_mode == "hybrid"
        else ("vector" if retrieval_mode == "vector" else "keyword")
    )
    return KnowledgeQueryResponse(
        found=True,
        answer_policy="USE_ONLY_APPROVED_SNIPPETS",
        snippets=snippets,
        fallback_message=None,
        retrieval_mode=final_mode,
    )
