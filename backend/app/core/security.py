"""Short-lived service JWT verification, patient verification tokens, and OTP hashing."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from uuid import UUID, uuid4

from fastapi import status
import jwt
from jwt import InvalidTokenError

from app.core.config import Settings
from app.core.exceptions import AppError


@dataclass(frozen=True)
class ServicePrincipal:
    """Authenticated caller service or supervisor identity (NEVER patient identity)."""

    subject: str
    role: str
    hospital_id: UUID | None
    branch_id: UUID | None
    call_id: UUID | None
    scopes: frozenset[str]


@dataclass(frozen=True)
class VerificationClaims:
    """Claims extracted from a signed X-Verification-Token."""

    jti: str
    hospital_id: UUID
    call_id: UUID
    patient_id: UUID
    expires_at: datetime


def _parse_optional_uuid(value: str | None, claim_name: str) -> UUID | None:
    if value is None:
        return None
    try:
        return UUID(str(value))
    except ValueError as exc:
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "UNAUTHORIZED",
            f"Invalid UUID in token claim '{claim_name}'.",
        ) from exc


def create_service_jwt(
    *,
    settings: Settings,
    subject: str,
    role: str = "voice_agent",
    issuer: str | None = None,
    hospital_id: UUID | None = None,
    branch_id: UUID | None = None,
    call_id: UUID | None = None,
    scopes: list[str] | None = None,
    ttl_seconds: int | None = None,
) -> str:
    """Mint a short-lived signed service or supervisor JWT."""
    now = datetime.now(timezone.utc)
    ttl = ttl_seconds or settings.voice_agent_jwt_ttl_seconds
    iss = issuer or (
        settings.supervisor_jwt_issuer if role == "supervisor" else settings.voice_agent_jwt_issuer
    )
    payload: dict = {
        "iss": iss,
        "aud": settings.voice_agent_jwt_audience,
        "sub": subject,
        "role": role,
        "scopes": scopes or [],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl)).timestamp()),
    }
    if hospital_id is not None:
        payload["hospital_id"] = str(hospital_id)
    if branch_id is not None:
        payload["branch_id"] = str(branch_id)
    if call_id is not None:
        payload["call_id"] = str(call_id)
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_service_jwt(token: str, settings: Settings) -> ServicePrincipal:
    """Validate JWT signature, explicit algorithm allowlist, issuer, audience, and claims."""
    try:
        header = jwt.get_unverified_header(token)
        alg = header.get("alg")
        if not alg or alg not in settings.allowed_jwt_algorithms_list:
            raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", "Disallowed token algorithm.")

        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=settings.allowed_jwt_algorithms_list,
            audience=settings.voice_agent_jwt_audience,
            options={"require": ["iss", "aud", "sub", "iat", "exp"]},
        )
    except AppError:
        raise
    except InvalidTokenError as exc:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", "Invalid or expired bearer token.") from exc

    if payload.get("iss") not in settings.trusted_jwt_issuers:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", "Untrusted token issuer.")

    raw_scopes = payload.get("scopes", [])
    if isinstance(raw_scopes, str):
        scopes = frozenset(s for s in raw_scopes.split() if s)
    elif isinstance(raw_scopes, list):
        scopes = frozenset(str(s) for s in raw_scopes)
    else:
        scopes = frozenset()

    return ServicePrincipal(
        subject=str(payload["sub"]),
        role=str(payload.get("role", "voice_agent")),
        hospital_id=_parse_optional_uuid(payload.get("hospital_id"), "hospital_id"),
        branch_id=_parse_optional_uuid(payload.get("branch_id"), "branch_id"),
        call_id=_parse_optional_uuid(payload.get("call_id"), "call_id"),
        scopes=scopes,
    )


def create_verification_token(
    *,
    settings: Settings,
    hospital_id: UUID,
    call_id: UUID,
    patient_id: UUID,
) -> tuple[str, str, datetime]:
    """Create a short-lived signed X-Verification-Token bound to call, patient, and tenant."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=settings.verification_token_ttl_seconds)
    jti = uuid4().hex
    payload = {
        "iss": "anvaya-verification",
        "aud": settings.voice_agent_jwt_audience,
        "sub": str(patient_id),
        "jti": jti,
        "token_type": "patient_verification",
        "hospital_id": str(hospital_id),
        "call_id": str(call_id),
        "patient_id": str(patient_id),
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, jti, expires_at


def decode_verification_token(token: str, settings: Settings) -> VerificationClaims:
    """Validate X-Verification-Token signature and extract patient verification bindings."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=settings.allowed_jwt_algorithms_list,
            audience=settings.voice_agent_jwt_audience,
            issuer="anvaya-verification",
            options={"require": ["iss", "aud", "sub", "jti", "iat", "exp"]},
        )
        if payload.get("token_type") != "patient_verification":
            raise ValueError("Invalid verification token type")
        return VerificationClaims(
            jti=str(payload["jti"]),
            hospital_id=UUID(str(payload["hospital_id"])),
            call_id=UUID(str(payload["call_id"])),
            patient_id=UUID(str(payload["patient_id"])),
            expires_at=datetime.fromtimestamp(int(payload["exp"]), tz=timezone.utc),
        )
    except Exception as exc:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Patient verification token is invalid or expired.",
        ) from exc


def generate_otp(length: int = 6) -> str:
    """Generate a cryptographically random numeric OTP."""
    return "".join(str(secrets.randbelow(10)) for _ in range(length))


def generate_salt() -> str:
    return secrets.token_hex(16)


def hash_otp(otp_code: str, salt: str) -> str:
    """Hash OTP using SHA-256 with per-challenge salt (never store raw OTP)."""
    return hashlib.sha256(f"{salt}:{otp_code}".encode("utf-8")).hexdigest()


def verify_otp_hash(otp_code: str, salt: str, expected_hash: str) -> bool:
    """Constant-time OTP hash verification."""
    candidate_hash = hash_otp(otp_code, salt)
    return hmac.compare_digest(candidate_hash, expected_hash)
