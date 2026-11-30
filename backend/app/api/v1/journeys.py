"""Patient-journey state retrieval, transition, and history endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.enums import ActorType
from app.core.dependencies import (
    TenantContext,
    VerifiedPatientContext,
    get_optional_verified_patient,
    get_service_principal,
    get_tenant_context,
)
from app.core.security import ServicePrincipal
from app.database.session import get_db_session
from app.journey import service as journey_service
from app.schemas.journey import (
    JourneyHistoryResponse,
    JourneyResponse,
    JourneyTransitionRequest,
)

router = APIRouter(prefix="/journeys", tags=["Journeys"])


@router.get("/{journey_id}", response_model=JourneyResponse)
async def get_journey(
    journey_id: UUID,
    tenant: TenantContext = Depends(get_tenant_context),
    verified_ctx: VerifiedPatientContext | None = Depends(get_optional_verified_patient),
    db: AsyncSession = Depends(get_db_session),
) -> JourneyResponse:
    return await journey_service.get_journey(
        db,
        hospital_id=tenant.hospital_id,
        journey_id=journey_id,
        verified_ctx=verified_ctx,
    )


@router.post("/{journey_id}/transitions", response_model=JourneyResponse)
async def transition_journey_state(
    journey_id: UUID,
    payload: JourneyTransitionRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    verified_ctx: VerifiedPatientContext | None = Depends(get_optional_verified_patient),
    db: AsyncSession = Depends(get_db_session),
) -> JourneyResponse:
    actor_type = (
        ActorType.SUPERVISOR if principal.role == "supervisor" else ActorType.VOICE_AGENT
    )
    return await journey_service.transition_journey_endpoint(
        db,
        hospital_id=tenant.hospital_id,
        journey_id=journey_id,
        payload=payload,
        actor_type=actor_type,
        actor_id=principal.subject,
        verified_ctx=verified_ctx,
    )


@router.get("/{journey_id}/history", response_model=JourneyHistoryResponse)
async def get_journey_history(
    journey_id: UUID,
    tenant: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db_session),
) -> JourneyHistoryResponse:
    return await journey_service.get_journey_history(
        db,
        hospital_id=tenant.hospital_id,
        journey_id=journey_id,
    )
