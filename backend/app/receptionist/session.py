"""Short-lived, narrowly scoped browser receptionist sessions."""

import ipaddress
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

import jwt
from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.common.enums import AppointmentStatus, ConsultationType
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.schemas.appointments import SlotSummary
from app.schemas.receptionist import VerifiedPatientAppointmentSummary

_bearer_scheme = HTTPBearer(auto_error=False)
_SESSION_ISSUER = "anvaya-local-receptionist"
_SESSION_AUDIENCE = "anvaya-receptionist-session"


@dataclass(frozen=True, slots=True)
class ReceptionAppointmentRecord:
    appointment_id: UUID
    booking_reference: str
    doctor_name: str
    department_name: str
    doctor_id: UUID
    branch_id: UUID
    start_time: datetime
    status: AppointmentStatus
    consultation_type: ConsultationType


@dataclass(slots=True)
class PendingReceptionAppointmentAction:
    action_type: Literal["RESCHEDULE_APPOINTMENT", "CANCEL_APPOINTMENT"]
    idempotency_key: str = field(default_factory=lambda: uuid4().hex)
    appointment_id: UUID | None = None
    appointment_options: list[ReceptionAppointmentRecord] = field(default_factory=list)
    requested_date: date | None = None
    available_slots: list[SlotSummary] = field(default_factory=list)
    new_slot_id: UUID | None = None
    awaiting_confirmation: bool = False


@dataclass(slots=True)
class ReceptionSession:
    session_id: UUID
    hospital_id: UUID
    branch_id: UUID
    call_id: UUID
    journey_id: UUID
    language: str
    expires_at: datetime
    preferred_language: str | None = None
    candidate_ref: str | None = None
    verification_id: UUID | None = None
    verification_token: str | None = None
    patient_id: UUID | None = None
    lookup_attempts: int = 0
    failed_verification_attempts: int = 0
    last_safety_evaluation_id: UUID | None = None
    escalation_id: UUID | None = None
    safety_escalated: bool = False
    ended_at: datetime | None = None
    intent: str | None = None
    department: str | None = None
    preferred_date: date | None = None
    call_language: str | None = None
    pending_otp_ids: set[UUID] = field(default_factory=set)
    appointment_summaries: list[VerifiedPatientAppointmentSummary] | None = None
    appointment_records: list[ReceptionAppointmentRecord] | None = None
    pending_appointment_action: PendingReceptionAppointmentAction | None = None
    returning_patient_acknowledged: bool = False


def new_session(
    *,
    hospital_id: UUID,
    branch_id: UUID,
    call_id: UUID,
    journey_id: UUID,
    language: str,
    ttl_seconds: int,
    settings: Settings,
    call_language: str | None = None,
) -> tuple[ReceptionSession, str]:
    now = datetime.now(UTC)
    session = ReceptionSession(
        session_id=uuid4(),
        hospital_id=hospital_id,
        branch_id=branch_id,
        call_id=call_id,
        journey_id=journey_id,
        language=language,
        call_language=call_language or language,
        expires_at=now + timedelta(seconds=ttl_seconds),
    )
    return session, encode_session_token(session, settings)


def encode_session_token(session: ReceptionSession, settings: Settings) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "iss": _SESSION_ISSUER,
            "aud": _SESSION_AUDIENCE,
            "sub": str(session.session_id),
            "iat": int(now.timestamp()),
            "exp": int(session.expires_at.timestamp()),
            "typ": "local_reception_session",
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def is_loopback_request(request: Request) -> bool:
    if request.client is None:
        return False
    host = request.client.host
    if host == "testclient":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


async def require_reception_session(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> ReceptionSession:
    if not is_loopback_request(request):
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "LOCAL_ONLY",
            "The patient receptionist is available only from this computer.",
        )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "RECEPTION_SESSION_REQUIRED",
            "Start a local receptionist session before using this tool.",
        )
    token = credentials.credentials
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=settings.allowed_jwt_algorithms_list,
            audience=_SESSION_AUDIENCE,
            issuer=_SESSION_ISSUER,
            options={"require": ["iss", "aud", "sub", "iat", "exp"]},
        )
        if claims.get("typ") != "local_reception_session":
            raise ValueError("Unexpected token type.")
        session_id = UUID(str(claims["sub"]))
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError) as exc:
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "RECEPTION_SESSION_INVALID",
            "The local receptionist session is invalid or expired. Start a new conversation.",
        ) from exc

    registry = getattr(request.app.state, "receptionist_sessions", {})
    session = registry.get(session_id)
    now = datetime.now(UTC)
    if session is None or session.expires_at <= now:
        registry.pop(session_id, None)
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "RECEPTION_SESSION_EXPIRED",
            "The local receptionist session has expired. Start a new conversation.",
        )
    if session.ended_at is not None:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "RECEPTION_SESSION_ENDED",
            "This receptionist conversation has ended. Start a new conversation.",
        )
    return session


def require_routine_access(session: ReceptionSession) -> None:
    if session.safety_escalated:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "SAFETY_ESCALATED",
            "Routine actions are paused while hospital staff handle this escalation.",
        )
