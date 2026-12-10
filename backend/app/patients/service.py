"""Patient lookup, OTP verification, registration, and PHI-gated profile retrieval."""

import hashlib
import logging
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

import jwt
from fastapi import status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_log
from app.common.enums import (
    ActorType,
    CommunicationConsentSource,
    Gender,
    JourneyState,
    NotificationChannel,
    RealtimeEventType,
    VerificationMethod,
)
from app.core.config import Settings
from app.core.dependencies import VerifiedPatientContext
from app.core.exceptions import AppError
from app.core.idempotency import IdempotencyService, compute_request_hash
from app.core.security import (
    create_verification_token,
    generate_otp,
    generate_salt,
    hash_otp,
    verify_otp_hash,
)
from app.dashboard.events import default_event_broker, persist_realtime_event
from app.database.base import utcnow
from app.journey.service import apply_journey_transition
from app.models.journey import CallSession, PatientJourney
from app.models.patient import (
    Patient,
    PatientIdentifier,
    VerificationChallenge,
    VerificationSession,
)
from app.patients.otp import MockOtpProvider, OtpProviderPort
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

logger = logging.getLogger("anvaya.patients")

# Injectable OTP delivery callback for mock/testing without logging secrets
OtpDispatcher = callable


def _mask_phone(phone: str) -> str:
    digits = phone.strip()
    if len(digits) <= 4:
        return "****"
    return f"{digits[:3]}{'*' * max(2, len(digits) - 7)}{digits[-4:]}"


def _encode_candidate_ref(
    *, settings: Settings, hospital_id: UUID, call_id: UUID, patient_id: UUID
) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "typ": "candidate_ref",
            "hospital_id": str(hospital_id),
            "call_id": str(call_id),
            "patient_id": str(patient_id),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def _decode_candidate_ref(
    candidate_ref: str, *, settings: Settings, hospital_id: UUID, call_id: UUID
) -> UUID:
    try:
        payload = jwt.decode(
            candidate_ref,
            settings.jwt_secret_key,
            algorithms=settings.allowed_jwt_algorithms_list,
        )
        if (
            payload.get("typ") != "candidate_ref"
            or UUID(payload["hospital_id"]) != hospital_id
            or UUID(payload["call_id"]) != call_id
        ):
            raise ValueError("Candidate binding mismatch")
        return UUID(payload["patient_id"])
    except Exception as exc:
        raise AppError(
            status.HTTP_400_BAD_REQUEST,
            "INVALID_CANDIDATE_REF",
            "Candidate reference is invalid or expired.",
        ) from exc


def _to_patient_profile(patient: Patient) -> PatientProfile:
    return PatientProfile(
        patient_id=patient.id,
        hospital_id=patient.hospital_id,
        mrn=patient.mrn,
        full_name=patient.full_name,
        date_of_birth=patient.date_of_birth,
        gender=Gender(patient.gender),
        phone_number=patient.phone_number,
        email=patient.email,
        preferred_language=patient.preferred_language,
    )


async def lookup_patient_candidate(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    payload: PatientLookupRequest,
    settings: Settings,
) -> PatientLookupResponse:
    """Lookup candidate existence within hospital scope returning ZERO PHI."""
    if not any([payload.phone_number, payload.mrn, payload.email]):
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            "Provide at least one lookup key: phone_number, mrn, or email.",
        )

    call = (
        await db.execute(
            select(CallSession).where(
                CallSession.id == payload.call_id,
                CallSession.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if call is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Call session not found.")

    filters = []
    if payload.phone_number:
        filters.append(Patient.phone_number == payload.phone_number.strip())
    if payload.mrn:
        filters.append(Patient.mrn == payload.mrn.strip())
    if payload.email:
        filters.append(Patient.email == payload.email.strip().lower())

    patient = (
        await db.execute(
            select(Patient).where(Patient.hospital_id == hospital_id, or_(*filters)).limit(1)
        )
    ).scalar_one_or_none()

    if patient is None:
        return PatientLookupResponse(
            match_found=False,
            candidate_ref=None,
            masked_contact_hint=None,
            available_methods=[],
        )

    methods = [
        VerificationMethod.SMS_OTP,
        VerificationMethod.WHATSAPP_OTP,
    ]
    if patient.email:
        methods.append(VerificationMethod.EMAIL_OTP)
    methods.append(VerificationMethod.STAFF_ASSISTED)

    return PatientLookupResponse(
        match_found=True,
        candidate_ref=_encode_candidate_ref(
            settings=settings,
            hospital_id=hospital_id,
            call_id=payload.call_id,
            patient_id=patient.id,
        ),
        masked_contact_hint=_mask_phone(patient.phone_number),
        available_methods=methods,
    )


async def start_verification(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    payload: StartVerificationRequest,
    settings: Settings,
    actor_id: str,
    otp_sink: list[dict] | None = None,
    otp_provider: OtpProviderPort | None = None,
    idempotency_key: str | None = None,
) -> tuple[int, dict]:
    """Issue expiring single-use OTP challenge and advance journey to VERIFICATION_PENDING."""
    req_hash = compute_request_hash(payload.model_dump(mode="json"))
    if idempotency_key:
        existing = await IdempotencyService.get_existing(
            db,
            hospital_id=hospital_id,
            endpoint_key="POST:/patients/verification/start",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if existing:
            return existing

    patient_id = _decode_candidate_ref(
        payload.candidate_ref,
        settings=settings,
        hospital_id=hospital_id,
        call_id=payload.call_id,
    )
    call = (
        await db.execute(
            select(CallSession).where(
                CallSession.id == payload.call_id,
                CallSession.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if call is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Call session not found.")

    patient = (
        await db.execute(
            select(Patient).where(Patient.id == patient_id, Patient.hospital_id == hospital_id)
        )
    ).scalar_one_or_none()
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient candidate not found.")

    # Rate-limit repeated verification starts per patient in window
    window_start = utcnow() - timedelta(seconds=settings.otp_rate_limit_window_seconds)
    recent_challenges = (
        await db.execute(
            select(VerificationChallenge).where(
                VerificationChallenge.hospital_id == hospital_id,
                VerificationChallenge.patient_id == patient.id,
                VerificationChallenge.created_at >= window_start,
            )
        )
    ).scalars().all()
    if len(recent_challenges) >= settings.otp_rate_limit_max_starts:
        raise AppError(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "OTP_RATE_LIMITED",
            "Too many verification challenges requested. Offer staff-assisted verification.",
        )

    if payload.method == VerificationMethod.EMAIL_OTP and not patient.email:
        raise AppError(
            status.HTTP_400_BAD_REQUEST,
            "VERIFICATION_METHOD_UNAVAILABLE",
            "Patient has no email on file for EMAIL_OTP.",
        )

    expires_at = utcnow() + timedelta(seconds=settings.otp_ttl_seconds)
    salt = generate_salt()

    challenge_status: Literal["CHALLENGE_SENT", "AWAITING_INPUT"]
    if payload.method == VerificationMethod.STAFF_ASSISTED:
        otp_code = ""
        otp_digest = hash_otp(uuid4().hex, salt)
        challenge_status = "AWAITING_INPUT"
        masked_dest = None
    else:
        otp_code = generate_otp(settings.otp_length)
        otp_digest = hash_otp(otp_code, salt)
        challenge_status = "CHALLENGE_SENT"
        masked_dest = _mask_phone(patient.phone_number) if payload.method != VerificationMethod.EMAIL_OTP else "***@***"

    challenge = VerificationChallenge(
        hospital_id=hospital_id,
        call_id=call.id,
        patient_id=patient.id,
        candidate_ref=hashlib.sha256(payload.candidate_ref.encode("utf-8")).hexdigest()[:32],
        method=payload.method.value,
        masked_destination=masked_dest,
        otp_salt=salt,
        otp_hash=otp_digest,
        status=challenge_status,
        attempt_count=0,
        max_attempts=settings.otp_max_attempts,
        expires_at=expires_at,
    )
    db.add(challenge)
    await db.flush()

    # Ensure journey transitions cleanly toward VERIFICATION_PENDING
    journey = (
        await db.execute(select(PatientJourney).where(PatientJourney.id == call.journey_id))
    ).scalar_one()
    if journey.current_state == JourneyState.CALL_STARTED.value:
        await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=call.id,
            target_state=JourneyState.INTENT_IDENTIFIED,
            actor_type=ActorType.SYSTEM,
            actor_id=actor_id,
            reason="Verification flow started",
        )
        await db.refresh(journey)
    if journey.current_state == JourneyState.INTENT_IDENTIFIED.value:
        await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=call.id,
            target_state=JourneyState.IDENTIFICATION_REQUIRED,
            actor_type=ActorType.SYSTEM,
            actor_id=actor_id,
            reason="Patient identification initiated",
        )
        await db.refresh(journey)
    if journey.current_state == JourneyState.IDENTIFICATION_REQUIRED.value:
        await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=call.id,
            target_state=JourneyState.VERIFICATION_PENDING,
            actor_type=ActorType.VOICE_AGENT,
            actor_id=actor_id,
            reason=f"Verification challenge initiated via {payload.method.value}",
        )

    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=call.id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="VERIFICATION_CHALLENGE_STARTED",
        resource_type="verification_challenge",
        resource_id=str(challenge.id),
        metadata={"method": payload.method.value, "patient_id": str(patient.id)},
    )

    if otp_code:
        provider: OtpProviderPort | None = otp_provider
        if provider is None:
            if settings.otp_provider_mode != "mock":
                raise AppError(
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                    "OTP_PROVIDER_UNCONFIGURED",
                    "Live OTP provider is not configured for production delivery.",
                )
            provider = MockOtpProvider()
        delivered, err = await provider.send_otp(
            method=payload.method.value,
            masked_destination=masked_dest,
            otp_code=otp_code,
            language=patient.preferred_language or "en",
        )
        if not delivered:
            raise AppError(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "OTP_DELIVERY_FAILED",
                err or "OTP provider failed to deliver verification challenge.",
            )

    if otp_sink is not None and otp_code:
        otp_sink.append({"verification_id": str(challenge.id), "otp_code": otp_code})

    resp = StartVerificationResponse(
        verification_id=challenge.id,
        method=payload.method,
        status=challenge_status,
        masked_destination=masked_dest,
        expires_at=expires_at,
        attempts_remaining=challenge.max_attempts,
    ).model_dump(mode="json")

    if idempotency_key:
        IdempotencyService.store(
            db,
            hospital_id=hospital_id,
            endpoint_key="POST:/patients/verification/start",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=status.HTTP_200_OK,
            response_body=resp,
        )
    await db.commit()
    return status.HTTP_200_OK, resp


async def verify_patient_challenge(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    payload: VerifyChallengeRequest,
    settings: Settings,
    actor_id: str,
) -> VerifyChallengeResponse:
    """Validate single-use OTP challenge, issue X-Verification-Token, and resume open journey if any."""
    challenge = (
        await db.execute(
            select(VerificationChallenge).where(
                VerificationChallenge.id == payload.verification_id,
                VerificationChallenge.hospital_id == hospital_id,
                VerificationChallenge.call_id == payload.call_id,
            )
        )
    ).scalar_one_or_none()
    if challenge is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Verification challenge not found.")

    if challenge.method == VerificationMethod.STAFF_ASSISTED.value:
        raise AppError(
            status.HTTP_400_BAD_REQUEST,
            "STAFF_ASSISTED_REQUIRES_ESCALATION",
            "Staff-assisted verification must be completed via human escalation.",
        )

    if challenge.consumed_at is not None:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "OTP_ALREADY_USED",
            "Verification challenge has already been consumed.",
        )

    now = utcnow()
    exp = challenge.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)
    if exp <= now:
        challenge.status = "EXPIRED"
        await db.commit()
        raise AppError(status.HTTP_403_FORBIDDEN, "OTP_EXPIRED", "Verification challenge has expired.")

    if challenge.attempt_count >= challenge.max_attempts:
        raise AppError(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "OTP_MAX_ATTEMPTS",
            "Maximum OTP verification attempts exceeded. Offer staff-assisted verification.",
        )

    if not verify_otp_hash(payload.otp_code, challenge.otp_salt, challenge.otp_hash):
        challenge.attempt_count += 1
        remaining = max(0, challenge.max_attempts - challenge.attempt_count)
        record_audit_log(
            db,
            hospital_id=hospital_id,
            call_id=payload.call_id,
            actor_type=ActorType.VOICE_AGENT,
            actor_id=actor_id,
            action="PATIENT_VERIFICATION_FAILED",
            resource_type="verification_challenge",
            resource_id=str(challenge.id),
            metadata={"attempts_remaining": remaining},
        )
        await db.commit()
        if remaining == 0:
            raise AppError(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "OTP_MAX_ATTEMPTS",
                "Maximum OTP verification attempts exceeded.",
                {"attempts_remaining": 0},
            )
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "INVALID_OTP",
            "Invalid verification code.",
            {"attempts_remaining": remaining},
        )

    # Mark challenge consumed (single-use)
    challenge.consumed_at = now
    challenge.status = "VERIFIED"

    call = (
        await db.execute(
            select(CallSession).where(
                CallSession.id == payload.call_id,
                CallSession.hospital_id == hospital_id,
            )
        )
    ).scalar_one()
    call.is_patient_verified = True
    call.verified_patient_id = challenge.patient_id

    # Cross-call recovery: look for an existing non-terminal journey for this verified patient
    prior_journey = (
        await db.execute(
            select(PatientJourney)
            .where(
                PatientJourney.hospital_id == hospital_id,
                PatientJourney.patient_id == challenge.patient_id,
                PatientJourney.id != call.journey_id,
                PatientJourney.current_state != JourneyState.COMPLETED.value,
            )
            .order_by(PatientJourney.updated_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    resumed_existing = False
    if prior_journey is not None:
        # Close temporary pre-verification call journey and attach call to persisted journey
        temp_journey = (
            await db.execute(select(PatientJourney).where(PatientJourney.id == call.journey_id))
        ).scalar_one()
        if temp_journey.current_state != JourneyState.COMPLETED.value:
            await apply_journey_transition(
                db,
                hospital_id=hospital_id,
                journey_id=temp_journey.id,
                call_id=call.id,
                target_state=JourneyState.COMPLETED,
                actor_type=ActorType.SYSTEM,
                actor_id=actor_id,
                reason=f"Merged into resumed patient journey {prior_journey.id}",
            )
        prior_journey.active_call_id = call.id
        call.journey_id = prior_journey.id
        active_journey = prior_journey
        resumed_existing = True
    else:
        active_journey = (
            await db.execute(select(PatientJourney).where(PatientJourney.id == call.journey_id))
        ).scalar_one()
        active_journey.patient_id = challenge.patient_id
        await db.flush()
        if active_journey.current_state == JourneyState.VERIFICATION_PENDING.value:
            active_journey = await apply_journey_transition(
                db,
                hospital_id=hospital_id,
                journey_id=active_journey.id,
                call_id=call.id,
                target_state=JourneyState.VERIFIED,
                actor_type=ActorType.SYSTEM,
                actor_id=actor_id,
                reason="Patient OTP challenge verified",
                internal_verified_grant=True,
            )

    token, jti, token_exp = create_verification_token(
        settings=settings,
        hospital_id=hospital_id,
        call_id=call.id,
        patient_id=challenge.patient_id,
    )
    db.add(
        VerificationSession(
            hospital_id=hospital_id,
            call_id=call.id,
            patient_id=challenge.patient_id,
            verification_challenge_id=challenge.id,
            token_jti=jti,
            method=challenge.method,
            verified_at=now,
            expires_at=token_exp,
        )
    )
    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=call.id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="PATIENT_VERIFIED",
        resource_type="patient",
        resource_id=str(challenge.patient_id),
        metadata={"method": challenge.method, "resumed_existing_journey": resumed_existing},
    )
    published_evt = await persist_realtime_event(
        db,
        hospital_id=hospital_id,
        branch_id=call.branch_id,
        event_type=RealtimeEventType.PATIENT_VERIFIED,
        payload={
            "call_id": str(call.id),
            "journey_id": str(active_journey.id),
            "journey_state": active_journey.current_state,
        },
    )
    await db.commit()
    default_event_broker.fan_out(published_evt)
    await db.refresh(active_journey)

    return VerifyChallengeResponse(
        verified=True,
        patient_id=challenge.patient_id,
        journey_id=active_journey.id,
        journey_state=JourneyState(active_journey.current_state),
        resumed_existing_journey=resumed_existing,
        verification_token=token,
        expires_at=token_exp,
    )


async def register_patient(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None,
    payload: RegisterPatientRequest,
    idempotency_key: str,
    settings: Settings,
    actor_id: str,
) -> tuple[int, dict]:
    """Idempotently register a new patient, bind to active call/journey, and record audit trail."""
    req_hash = compute_request_hash(payload.model_dump(mode="json"))
    existing = await IdempotencyService.get_existing(
        db,
        hospital_id=hospital_id,
        endpoint_key="POST:/patients",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )
    if existing:
        return existing

    if not payload.consent_recorded:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "CONSENT_REQUIRED",
            "Patient registration requires explicit consent_recorded: true.",
        )

    call = (
        await db.execute(
            select(CallSession).where(
                CallSession.id == payload.call_id,
                CallSession.hospital_id == hospital_id,
            )
        )
    ).scalar_one_or_none()
    if call is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Call session not found.")

    dup_phone = (
        await db.execute(
            select(Patient).where(
                Patient.hospital_id == hospital_id,
                Patient.phone_number == payload.phone_number.strip(),
            )
        )
    ).scalar_one_or_none()
    if dup_phone is not None:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "PATIENT_ALREADY_EXISTS",
            "A patient with this phone number already exists in this hospital.",
        )

    now = utcnow()
    mrn = f"MRN-{now.year}-{uuid4().hex[:6].upper()}"
    patient = Patient(
        hospital_id=hospital_id,
        home_branch_id=branch_id or call.branch_id,
        mrn=mrn,
        full_name=payload.full_name.strip(),
        date_of_birth=payload.date_of_birth,
        gender=payload.gender.value,
        phone_number=payload.phone_number.strip(),
        email=payload.email.strip().lower() if payload.email else None,
        preferred_language=payload.preferred_language,
        is_provisional=payload.is_provisional,
        consent_recorded=True,
        consent_recorded_at=now,
        consent_source=payload.consent_source.value,
        preferred_channel=payload.preferred_channel.value if payload.preferred_channel else None,
        sms_opt_in=payload.sms_opt_in,
        whatsapp_opt_in=payload.whatsapp_opt_in,
        email_opt_in=payload.email_opt_in,
    )
    db.add(patient)
    await db.flush()

    db.add(
        PatientIdentifier(
            hospital_id=hospital_id,
            patient_id=patient.id,
            identifier_type="PHONE",
            identifier_value=patient.phone_number,
            is_primary=True,
        )
    )
    db.add(
        PatientIdentifier(
            hospital_id=hospital_id,
            patient_id=patient.id,
            identifier_type="MRN",
            identifier_value=patient.mrn,
            is_primary=True,
        )
    )
    if patient.email:
        db.add(
            PatientIdentifier(
                hospital_id=hospital_id,
                patient_id=patient.id,
                identifier_type="EMAIL",
                identifier_value=patient.email,
                is_primary=False,
            )
        )

    call.is_patient_verified = True
    call.verified_patient_id = patient.id

    journey = (
        await db.execute(select(PatientJourney).where(PatientJourney.id == call.journey_id))
    ).scalar_one()
    journey.patient_id = patient.id
    await db.flush()

    if journey.current_state == JourneyState.CALL_STARTED.value:
        await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=call.id,
            target_state=JourneyState.INTENT_IDENTIFIED,
            actor_type=ActorType.SYSTEM,
            actor_id=actor_id,
            reason="New patient registration initiated",
        )
        await db.refresh(journey)
    if journey.current_state == JourneyState.INTENT_IDENTIFIED.value:
        await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=call.id,
            target_state=JourneyState.IDENTIFICATION_REQUIRED,
            actor_type=ActorType.SYSTEM,
            actor_id=actor_id,
            reason="Checking patient identity",
        )
        await db.refresh(journey)
    if journey.current_state == JourneyState.IDENTIFICATION_REQUIRED.value:
        await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=call.id,
            target_state=JourneyState.REGISTRATION_IN_PROGRESS,
            actor_type=ActorType.VOICE_AGENT,
            actor_id=actor_id,
            reason="Capturing new patient registration",
        )
        await db.refresh(journey)
    if journey.current_state == JourneyState.REGISTRATION_IN_PROGRESS.value:
        journey = await apply_journey_transition(
            db,
            hospital_id=hospital_id,
            journey_id=journey.id,
            call_id=call.id,
            target_state=JourneyState.VERIFIED,
            actor_type=ActorType.SYSTEM,
            actor_id=actor_id,
            reason="New patient registered with consent",
            internal_verified_grant=True,
        )

    token, jti, token_exp = create_verification_token(
        settings=settings,
        hospital_id=hospital_id,
        call_id=call.id,
        patient_id=patient.id,
    )
    db.add(
        VerificationSession(
            hospital_id=hospital_id,
            call_id=call.id,
            patient_id=patient.id,
            token_jti=jti,
            method="REGISTRATION",
            verified_at=now,
            expires_at=token_exp,
        )
    )
    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=call.id,
        actor_type=ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="PATIENT_REGISTERED",
        resource_type="patient",
        resource_id=str(patient.id),
        metadata={"is_provisional": payload.is_provisional, "mrn": patient.mrn},
    )

    resp_dict = RegisterPatientResponse(
        patient=_to_patient_profile(patient),
        journey_id=journey.id,
        journey_state=JourneyState(journey.current_state),
        verification_token=token,
    ).model_dump(mode="json")

    IdempotencyService.store(
        db,
        hospital_id=hospital_id,
        endpoint_key="POST:/patients",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=status.HTTP_201_CREATED,
        response_body=resp_dict,
    )
    published_evt = await persist_realtime_event(
        db,
        hospital_id=hospital_id,
        branch_id=call.branch_id,
        event_type=RealtimeEventType.PATIENT_VERIFIED,
        payload={
            "call_id": str(call.id),
            "journey_id": str(journey.id),
            "journey_state": journey.current_state,
        },
    )
    await db.commit()
    default_event_broker.fan_out(published_evt)
    return status.HTTP_201_CREATED, resp_dict


async def get_verified_patient_profile(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    patient_id: UUID,
    verified_ctx: VerifiedPatientContext,
) -> PatientProfile:
    """Return patient profile ONLY after verifying session matches patient_id or supervisor."""
    if not verified_ctx.is_supervisor and verified_ctx.patient_id != patient_id:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Verification token does not match the requested patient.",
        )

    patient = (
        await db.execute(
            select(Patient).where(Patient.id == patient_id, Patient.hospital_id == hospital_id)
        )
    ).scalar_one_or_none()
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient not found.")
    return _to_patient_profile(patient)


def _to_comm_prefs(patient: Patient) -> CommunicationPreferencesResponse:
    return CommunicationPreferencesResponse(
        patient_id=patient.id,
        hospital_id=patient.hospital_id,
        consent_recorded=patient.consent_recorded,
        consent_source=patient.consent_source,
        consent_recorded_at=patient.consent_recorded_at,
        preferred_channel=(
            NotificationChannel(patient.preferred_channel) if patient.preferred_channel else None
        ),
        sms_opt_in=patient.sms_opt_in,
        whatsapp_opt_in=patient.whatsapp_opt_in,
        email_opt_in=patient.email_opt_in,
        opted_out_at=patient.opted_out_at,
    )


async def get_communication_preferences(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    patient_id: UUID,
    verified_ctx: VerifiedPatientContext,
) -> CommunicationPreferencesResponse:
    """Return patient communication consent & opt-in preferences (verified patient or supervisor)."""
    if not verified_ctx.is_supervisor and verified_ctx.patient_id != patient_id:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Verification token does not match the requested patient.",
        )
    patient = (
        await db.execute(
            select(Patient).where(Patient.id == patient_id, Patient.hospital_id == hospital_id)
        )
    ).scalar_one_or_none()
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient not found.")
    return _to_comm_prefs(patient)


async def update_communication_preferences(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    patient_id: UUID,
    payload: UpdateCommunicationPreferencesRequest,
    verified_ctx: VerifiedPatientContext,
    actor_id: str,
) -> CommunicationPreferencesResponse:
    """Update patient communication consent, preferred channel, or channel opt-in/opt-out state."""
    if not verified_ctx.is_supervisor and verified_ctx.patient_id != patient_id:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Verification token does not match the requested patient.",
        )
    patient = (
        await db.execute(
            select(Patient).where(Patient.id == patient_id, Patient.hospital_id == hospital_id)
        )
    ).scalar_one_or_none()
    if patient is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Patient not found.")

    now = utcnow()
    if payload.opt_out_all:
        patient.sms_opt_in = False
        patient.whatsapp_opt_in = False
        patient.email_opt_in = False
        patient.opted_out_at = now
        patient.consent_source = CommunicationConsentSource.PATIENT_OPT_OUT.value
    else:
        if payload.preferred_channel is not None:
            patient.preferred_channel = payload.preferred_channel.value
        if payload.sms_opt_in is not None:
            patient.sms_opt_in = payload.sms_opt_in
        if payload.whatsapp_opt_in is not None:
            patient.whatsapp_opt_in = payload.whatsapp_opt_in
        if payload.email_opt_in is not None:
            patient.email_opt_in = payload.email_opt_in
        if payload.consent_recorded is not None:
            patient.consent_recorded = payload.consent_recorded
            if payload.consent_recorded:
                patient.consent_recorded_at = now
                patient.opted_out_at = None
        if any(
            x is True
            for x in (payload.sms_opt_in, payload.whatsapp_opt_in, payload.email_opt_in)
        ):
            patient.opted_out_at = None
        patient.consent_source = payload.consent_source.value

    record_audit_log(
        db,
        hospital_id=hospital_id,
        call_id=verified_ctx.call_id,
        actor_type=ActorType.SUPERVISOR if verified_ctx.is_supervisor else ActorType.VOICE_AGENT,
        actor_id=actor_id,
        action="PATIENT_COMMUNICATION_PREFERENCES_UPDATED",
        resource_type="patient",
        resource_id=str(patient.id),
        metadata={
            "opt_out_all": payload.opt_out_all,
            "sms_opt_in": patient.sms_opt_in,
            "whatsapp_opt_in": patient.whatsapp_opt_in,
            "email_opt_in": patient.email_opt_in,
            "preferred_channel": patient.preferred_channel,
        },
    )
    await db.commit()
    await db.refresh(patient)
    return _to_comm_prefs(patient)
