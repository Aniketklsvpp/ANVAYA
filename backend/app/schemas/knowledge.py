"""Approved hospital knowledge & Phase 14 RAG schemas matching contracts/openapi.yaml."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.common.enums import (
    KnowledgeCategory,
    KnowledgeDocumentStatus,
    KnowledgeReviewAction,
)


class KnowledgeQueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    category: KnowledgeCategory | None = None
    language: str = Field(default="en", max_length=16)
    top_k: int = Field(default=3, ge=1, le=5)


class KnowledgeSnippet(BaseModel):
    document_id: UUID
    title: str
    category: str
    content: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    last_verified_at: datetime
    section_heading: str | None = None
    page_number: int | None = None
    chunk_id: UUID | None = None
    retrieval_mode: str | None = None


class KnowledgeQueryResponse(BaseModel):
    found: bool
    answer_policy: Literal["USE_ONLY_APPROVED_SNIPPETS", "DO_NOT_FABRICATE"]
    snippets: list[KnowledgeSnippet]
    fallback_message: str | None = None
    retrieval_mode: Literal["hybrid", "keyword", "vector", "none"] | None = None


class KnowledgeDocumentIngestRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    category: KnowledgeCategory
    language: str = Field(default="en", min_length=2, max_length=16)
    content: str = Field(..., min_length=1)
    source_format: Literal["txt", "md", "text"] = "md"
    source_filename: str | None = Field(default=None, max_length=255)
    branch_id: UUID | None = None
    submit_for_approval: bool = True


class KnowledgeDocumentReingestRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    content: str = Field(..., min_length=1)
    source_format: Literal["txt", "md", "text"] = "md"
    source_filename: str | None = Field(default=None, max_length=255)


class KnowledgeDocumentReviewRequest(BaseModel):
    action: KnowledgeReviewAction
    rejection_reason: str | None = Field(default=None, max_length=500)


class KnowledgeChunkSummary(BaseModel):
    chunk_id: UUID
    chunk_index: int
    document_version: int
    section_heading: str | None = None
    page_number: int | None = None
    token_count: int
    has_embedding: bool
    embedding_model: str | None = None
    embedding_dimensions: int | None = None
    content_preview: str


class KnowledgeDocumentRecord(BaseModel):
    document_id: UUID
    hospital_id: UUID
    branch_id: UUID | None = None
    title: str
    category: str
    language: str
    status: KnowledgeDocumentStatus
    is_approved: bool
    version: int
    source_format: str
    source_filename: str | None = None
    chunk_count: int
    embedded_chunk_count: int
    submitted_by: str | None = None
    approved_by: str | None = None
    rejection_reason: str | None = None
    ingestion_error: str | None = None
    prompt_injection_warnings: list[str] = Field(default_factory=list)
    ingested_at: datetime
    last_verified_at: datetime
    chunks: list[KnowledgeChunkSummary] | None = None


class KnowledgeDocumentListResponse(BaseModel):
    documents: list[KnowledgeDocumentRecord]


class KnowledgeSubsystemStatusResponse(BaseModel):
    pgvector_available: bool
    pgvector_installed: bool
    pgvector_activation_hint: str
    embedding_provider: str
    embedding_model: str
    embedding_dimensions: int
    embeddings_ready: bool
    keyword_fallback_active: bool
    total_documents: int
    approved_documents: int
    pending_documents: int
    total_chunks: int
    embedded_chunks_matching_model: int
