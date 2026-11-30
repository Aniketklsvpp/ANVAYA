"""Approved hospital knowledge query endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext, get_service_principal, get_tenant_context
from app.core.security import ServicePrincipal
from app.database.session import get_db_session
from app.knowledge import service as knowledge_service
from app.schemas.knowledge import KnowledgeQueryRequest, KnowledgeQueryResponse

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
