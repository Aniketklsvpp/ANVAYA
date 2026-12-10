"""Patient lookup, verification, registration, and profile endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.dependencies import (
    TenantContext,
    VerifiedPatientContext,
    get_required_verified_patient,
    get_service_principal,
    get_tenant_context,
    require_scopes,
)
from app.core.security import ServicePrincipal
from app.database.session import get_db_session
from app.patients import service as patient_service
from app.schemas.patients import (
    CommunicationPreferencesResponse,
    PatientLookupRequest,
    PatientLookupResponse,
    PatientProfile,
    RegisterPatientRequest,
    RegisterPatientResponse,
    StartVerificationRequest,
    StartVerificationResponse,
    UpdateCommunicationPreferencesRequest,
    VerifyChallengeRequest,
    VerifyChallengeResponse,
)

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.post(
    "/lookup",
    response_model=PatientLookupResponse,
    dependencies=[Depends(require_scopes("patients:lookup"))],
)
async def lookup_patient_candidate(
    payload: PatientLookupRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> PatientLookupResponse:
    return await patient_service.lookup_patient_candidate(
        db,
        hospital_id=tenant.hospital_id,
        payload=payload,
        settings=settings,
    )


@router.post(
    "/verification/start",
    response_model=StartVerificationResponse,
    dependencies=[Depends(require_scopes("patients:verify"))],
)
async def start_patient_verification(
    request: Request,
    payload: StartVerificationRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=8, max_length=128
    ),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    otp_sink = getattr(request.app.state, "otp_sink", None)
    status_code, body = await patient_service.start_verification(
        db,
        hospital_id=tenant.hospital_id,
        payload=payload,
        settings=settings,
        actor_id=principal.subject,
        otp_sink=otp_sink,
        idempotency_key=idempotency_key,
    )
    return JSONResponse(status_code=status_code, content=body)


@router.post(
    "/verification/verify",
    response_model=VerifyChallengeResponse,
    dependencies=[Depends(require_scopes("patients:verify"))],
)
async def verify_patient_challenge(
    payload: VerifyChallengeRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> VerifyChallengeResponse:
    return await patient_service.verify_patient_challenge(
        db,
        hospital_id=tenant.hospital_id,
        payload=payload,
        settings=settings,
        actor_id=principal.subject,
    )


@router.get("/{patient_id}", response_model=PatientProfile)
async def get_verified_patient(
    patient_id: UUID,
    tenant: TenantContext = Depends(get_tenant_context),
    verified_ctx: VerifiedPatientContext = Depends(get_required_verified_patient),
    db: AsyncSession = Depends(get_db_session),
) -> PatientProfile:
    return await patient_service.get_verified_patient_profile(
        db,
        hospital_id=tenant.hospital_id,
        patient_id=patient_id,
        verified_ctx=verified_ctx,
    )


@router.post(
    "",
    response_model=RegisterPatientResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_scopes("patients:write"))],
)
async def register_patient(
    payload: RegisterPatientRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=8, max_length=128),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    status_code, body = await patient_service.register_patient(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        payload=payload,
        idempotency_key=idempotency_key,
        settings=settings,
        actor_id=principal.subject,
    )
    return JSONResponse(status_code=status_code, content=body)


@router.get("/{patient_id}/communication-preferences", response_model=CommunicationPreferencesResponse)
async def get_communication_preferences(
    patient_id: UUID,
    tenant: TenantContext = Depends(get_tenant_context),
    verified_ctx: VerifiedPatientContext = Depends(get_required_verified_patient),
    db: AsyncSession = Depends(get_db_session),
) -> CommunicationPreferencesResponse:
    return await patient_service.get_communication_preferences(
        db,
        hospital_id=tenant.hospital_id,
        patient_id=patient_id,
        verified_ctx=verified_ctx,
    )


@router.patch("/{patient_id}/communication-preferences", response_model=CommunicationPreferencesResponse)
async def update_communication_preferences(
    patient_id: UUID,
    payload: UpdateCommunicationPreferencesRequest,
    tenant: TenantContext = Depends(get_tenant_context),
    verified_ctx: VerifiedPatientContext = Depends(get_required_verified_patient),
    principal: ServicePrincipal = Depends(get_service_principal),
    db: AsyncSession = Depends(get_db_session),
) -> CommunicationPreferencesResponse:
    return await patient_service.update_communication_preferences(
        db,
        hospital_id=tenant.hospital_id,
        patient_id=patient_id,
        payload=payload,
        verified_ctx=verified_ctx,
        actor_id=principal.subject,
    )
