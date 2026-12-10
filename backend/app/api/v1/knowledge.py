"""Approved hospital knowledge query, ingestion, approval workflow, and status endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.enums import KnowledgeCategory, KnowledgeDocumentStatus
from app.core.config import Settings, get_settings
from app.core.dependencies import (
    TenantContext,
    get_service_principal,
    get_tenant_context,
    require_roles,
    require_scopes,
)
from app.core.security import ServicePrincipal
from app.database.session import get_db_session
from app.knowledge import ingestion as ingestion_service
from app.knowledge import service as knowledge_service
from app.schemas.knowledge import (
    KnowledgeDocumentIngestRequest,
    KnowledgeDocumentListResponse,
    KnowledgeDocumentRecord,
    KnowledgeDocumentReingestRequest,
    KnowledgeDocumentReviewRequest,
    KnowledgeQueryRequest,
    KnowledgeQueryResponse,
    KnowledgeSubsystemStatusResponse,
)

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])


@router.post("/query", response_model=KnowledgeQueryResponse)
async def query_approved_knowledge(
    payload: KnowledgeQueryRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    db: AsyncSession = Depends(get_db_session),
) -> KnowledgeQueryResponse:
    return await knowledge_service.query_approved_knowledge(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        payload=payload,
        actor_id=principal.subject,
    )


@router.get(
    "/status",
    response_model=KnowledgeSubsystemStatusResponse,
    dependencies=[Depends(require_roles("supervisor")), Depends(require_scopes("supervisor:read"))],
)
async def get_knowledge_status(
    tenant: TenantContext = Depends(get_tenant_context),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> KnowledgeSubsystemStatusResponse:
    return await ingestion_service.get_knowledge_subsystem_status(
        db,
        hospital_id=tenant.hospital_id,
        settings=settings,
    )


@router.get(
    "/documents",
    response_model=KnowledgeDocumentListResponse,
    dependencies=[Depends(require_roles("supervisor")), Depends(require_scopes("supervisor:read"))],
)
async def list_knowledge_documents(
    status_filter: KnowledgeDocumentStatus | None = Query(default=None, alias="status"),
    category: KnowledgeCategory | None = Query(default=None),
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db_session),
) -> KnowledgeDocumentListResponse:
    return await ingestion_service.list_knowledge_documents(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        status_filter=status_filter,
        category_filter=category,
    )


@router.post(
    "/documents",
    response_model=KnowledgeDocumentRecord,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("supervisor")), Depends(require_scopes("supervisor:write"))],
)
async def ingest_knowledge_document(
    payload: KnowledgeDocumentIngestRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> KnowledgeDocumentRecord:
    return await ingestion_service.ingest_knowledge_document(
        db,
        hospital_id=tenant.hospital_id,
        default_branch_id=tenant.branch_id,
        payload=payload,
        actor_id=principal.subject,
        settings=settings,
    )


@router.post(
    "/documents/upload",
    response_model=KnowledgeDocumentRecord,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("supervisor")), Depends(require_scopes("supervisor:write"))],
)
async def upload_knowledge_document(
    file: UploadFile = File(...),
    title: str = Form(..., min_length=3, max_length=200),
    category: KnowledgeCategory = Form(...),
    language: str = Form(default="en"),
    branch_id: UUID | None = Form(default=None),
    submit_for_approval: bool = Form(default=True),
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> KnowledgeDocumentRecord:
    raw_bytes = await file.read(settings.rag_max_document_bytes + 1)
    fmt, decoded = ingestion_service.validate_upload_format_and_decode(
        filename=file.filename,
        raw_bytes=raw_bytes,
        max_bytes=settings.rag_max_document_bytes,
    )
    ingest_payload = KnowledgeDocumentIngestRequest(
        title=title,
        category=category,
        language=language,
        content=decoded,
        source_format="md" if fmt == "md" else "txt",
        source_filename=file.filename,
        branch_id=branch_id,
        submit_for_approval=submit_for_approval,
    )
    return await ingestion_service.ingest_knowledge_document(
        db,
        hospital_id=tenant.hospital_id,
        default_branch_id=tenant.branch_id,
        payload=ingest_payload,
        actor_id=principal.subject,
        settings=settings,
    )


@router.get(
    "/documents/{document_id}",
    response_model=KnowledgeDocumentRecord,
    dependencies=[Depends(require_roles("supervisor")), Depends(require_scopes("supervisor:read"))],
)
async def get_knowledge_document(
    document_id: UUID,
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db_session),
) -> KnowledgeDocumentRecord:
    return await ingestion_service.get_knowledge_document(
        db,
        hospital_id=tenant.hospital_id,
        document_id=document_id,
    )


@router.post(
    "/documents/{document_id}/submit",
    response_model=KnowledgeDocumentRecord,
    dependencies=[Depends(require_roles("supervisor")), Depends(require_scopes("supervisor:write"))],
)
async def submit_knowledge_document(
    document_id: UUID,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    db: AsyncSession = Depends(get_db_session),
) -> KnowledgeDocumentRecord:
    return await ingestion_service.submit_document_for_approval(
        db,
        hospital_id=tenant.hospital_id,
        document_id=document_id,
        actor_id=principal.subject,
    )


@router.post(
    "/documents/{document_id}/review",
    response_model=KnowledgeDocumentRecord,
    dependencies=[Depends(require_roles("supervisor")), Depends(require_scopes("supervisor:write"))],
)
async def review_knowledge_document(
    document_id: UUID,
    payload: KnowledgeDocumentReviewRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    db: AsyncSession = Depends(get_db_session),
) -> KnowledgeDocumentRecord:
    return await ingestion_service.review_knowledge_document(
        db,
        hospital_id=tenant.hospital_id,
        document_id=document_id,
        payload=payload,
        actor_id=principal.subject,
    )


@router.post(
    "/documents/{document_id}/reingest",
    response_model=KnowledgeDocumentRecord,
    dependencies=[Depends(require_roles("supervisor")), Depends(require_scopes("supervisor:write"))],
)
async def reingest_knowledge_document(
    document_id: UUID,
    payload: KnowledgeDocumentReingestRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> KnowledgeDocumentRecord:
    return await ingestion_service.reingest_knowledge_document(
        db,
        hospital_id=tenant.hospital_id,
        document_id=document_id,
        payload=payload,
        actor_id=principal.subject,
        settings=settings,
    )
