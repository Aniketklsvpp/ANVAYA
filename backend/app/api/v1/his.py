"""HIS/EMR subsystem readiness and interoperability status endpoint."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.dependencies import (
    TenantContext,
    get_tenant_context,
    require_roles,
    require_scopes,
)
from app.database.session import get_db_session
from app.his.factory import get_his_readiness
from app.schemas.his import HISReadinessResponse

router = APIRouter(prefix="/his", tags=["HIS"])


@router.get(
    "/readiness",
    response_model=HISReadinessResponse,
    dependencies=[Depends(require_roles("supervisor")), Depends(require_scopes("supervisor:read"))],
)
async def get_his_status(
    request: Request,
    settings: Settings = Depends(get_settings),
    _tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db_session),
) -> HISReadinessResponse:
    injected = getattr(request.app.state, "his_adapter", None)
    health = await get_his_readiness(settings, db, injected_adapter=injected)
    return HISReadinessResponse(
        provider_mode=health.provider_mode,
        configured=health.configured,
        operational=health.operational,
        fhir_base_url_configured=health.fhir_base_url_configured,
        detail=health.detail,
    )
