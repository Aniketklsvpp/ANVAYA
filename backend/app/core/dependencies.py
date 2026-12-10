"""FastAPI dependency injection for auth, tenant scoping, and PHI verification."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from fastapi import Depends, Header, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import (
    ServicePrincipal,
    decode_service_jwt,
    decode_verification_token,
)
from app.database.session import get_db_session
from app.models.patient import VerificationSession

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class TenantContext:
    hospital_id: UUID
    branch_id: UUID | None = None


@dataclass(frozen=True)
class VerifiedPatientContext:
    hospital_id: UUID
    patient_id: UUID | None
    call_id: UUID | None
    is_supervisor: bool = False


async def get_service_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> ServicePrincipal:
    """Authenticate caller via short-lived Bearer JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", "Missing or invalid Bearer token.")
    return decode_service_jwt(credentials.credentials, settings)


def require_roles(*allowed_roles: str):
    """Enforce caller role membership (e.g., supervisor vs voice_agent)."""

    async def _check_role(
        principal: ServicePrincipal = Depends(get_service_principal),
    ) -> ServicePrincipal:
        if principal.role not in allowed_roles:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "INSUFFICIENT_ROLE",
                f"Role '{principal.role}' is not permitted to perform this operation.",
            )
        return principal

    return _check_role


def require_scopes(*required_scopes: str):
    """Enforce least-privilege scopes on the service JWT."""

    async def _check_scopes(
        principal: ServicePrincipal = Depends(get_service_principal),
    ) -> ServicePrincipal:
        if not set(required_scopes).issubset(principal.scopes):
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "INSUFFICIENT_ROLE",
                "Service token lacks required scopes.",
                {"required_scopes": list(required_scopes)},
            )
        return principal

    return _check_scopes


def require_any_scope(*allowed_scopes: str):
    """Enforce that the caller holds at least one of the allowed scopes."""

    async def _check_any_scope(
        principal: ServicePrincipal = Depends(get_service_principal),
    ) -> ServicePrincipal:
        if not set(allowed_scopes).intersection(principal.scopes):
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "INSUFFICIENT_ROLE",
                "Service token lacks required scopes.",
                {"allowed_scopes": list(allowed_scopes)},
            )
        return principal

    return _check_any_scope


async def get_tenant_context(
    x_hospital_id: UUID = Header(..., alias="X-Hospital-ID"),
    x_branch_id: UUID | None = Header(default=None, alias="X-Branch-ID"),
    principal: ServicePrincipal = Depends(get_service_principal),
) -> TenantContext:
    """Enforce X-Hospital-ID presence and cross-tenant isolation against the caller JWT."""
    if principal.hospital_id is not None and principal.hospital_id != x_hospital_id:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "TENANT_MISMATCH",
            "Authenticated token hospital_id does not match X-Hospital-ID header.",
        )
    if (
        principal.branch_id is not None
        and x_branch_id is not None
        and principal.branch_id != x_branch_id
    ):
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "TENANT_MISMATCH",
            "Authenticated token branch_id does not match X-Branch-ID header.",
        )
    return TenantContext(hospital_id=x_hospital_id, branch_id=x_branch_id)


async def get_required_branch_tenant_context(
    x_hospital_id: UUID = Header(..., alias="X-Hospital-ID"),
    x_branch_id: UUID = Header(..., alias="X-Branch-ID"),
    principal: ServicePrincipal = Depends(get_service_principal),
) -> TenantContext:
    """Enforce both X-Hospital-ID and X-Branch-ID headers."""
    ctx = await get_tenant_context(
        x_hospital_id=x_hospital_id,
        x_branch_id=x_branch_id,
        principal=principal,
    )
    return ctx


async def _validate_verification_header(
    token: str,
    hospital_id: UUID,
    db: AsyncSession,
    settings: Settings,
) -> VerifiedPatientContext:
    claims = decode_verification_token(token, settings)
    if claims.hospital_id != hospital_id:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "TENANT_MISMATCH",
            "Verification token does not belong to the requested hospital.",
        )
    result = await db.execute(
        select(VerificationSession).where(
            VerificationSession.hospital_id == hospital_id,
            VerificationSession.token_jti == claims.jti,
            VerificationSession.patient_id == claims.patient_id,
            VerificationSession.call_id == claims.call_id,
        )
    )
    session_row = result.scalar_one_or_none()
    now = datetime.now(UTC)
    if session_row is None or session_row.revoked_at is not None:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Patient verification session is missing or revoked.",
        )
    exp = session_row.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    if exp <= now:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Patient verification session has expired.",
        )
    return VerifiedPatientContext(
        hospital_id=hospital_id,
        patient_id=claims.patient_id,
        call_id=claims.call_id,
        is_supervisor=False,
    )


async def get_required_verified_patient(
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    x_verification_token: str | None = Header(default=None, alias="X-Verification-Token"),
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> VerifiedPatientContext:
    """Require valid patient verification token (or supervisor role)."""
    if principal.role == "supervisor" and not x_verification_token:
        return VerifiedPatientContext(
            hospital_id=tenant.hospital_id,
            patient_id=None,
            call_id=None,
            is_supervisor=True,
        )
    if not x_verification_token:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Patient identity verification (X-Verification-Token) is required.",
        )
    return await _validate_verification_header(
        token=x_verification_token,
        hospital_id=tenant.hospital_id,
        db=db,
        settings=settings,
    )


async def get_optional_verified_patient(
    tenant: TenantContext = Depends(get_tenant_context),
    principal: ServicePrincipal = Depends(get_service_principal),
    x_verification_token: str | None = Header(default=None, alias="X-Verification-Token"),
    db: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> VerifiedPatientContext | None:
    """Validate X-Verification-Token when supplied, or return supervisor/unverified context."""
    if x_verification_token:
        return await _validate_verification_header(
            token=x_verification_token,
            hospital_id=tenant.hospital_id,
            db=db,
            settings=settings,
        )
    if principal.role == "supervisor":
        return VerifiedPatientContext(
            hospital_id=tenant.hospital_id,
            patient_id=None,
            call_id=None,
            is_supervisor=True,
        )
    return None
