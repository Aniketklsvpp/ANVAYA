"""Approved hospital knowledge schemas matching contracts/openapi.yaml."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.common.enums import KnowledgeCategory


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


class KnowledgeQueryResponse(BaseModel):
    found: bool
    answer_policy: Literal["USE_ONLY_APPROVED_SNIPPETS", "DO_NOT_FABRICATE"]
    snippets: list[KnowledgeSnippet]
    fallback_message: str | None = None
