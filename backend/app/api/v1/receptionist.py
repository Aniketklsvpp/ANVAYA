"""Loopback-only patient-facing receptionist APIs."""

import importlib.util
import logging
import re
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.appointments import service as appointment_service
from app.calls import service as call_service
from app.common.enums import (
    ActorType,
    CallChannel,
    EndCallReason,
    EscalationReasonCode,
    JourneyState,
    NotificationChannel,
    NotificationTemplateCode,
    SafetyRiskLevel,
    VerificationMethod,
)
from app.core.config import Settings, get_settings
from app.core.dependencies import VerifiedPatientContext, _validate_verification_header
from app.core.exceptions import AppError
from app.database.session import get_db_session
from app.escalations import service as escalation_service
from app.journey.service import apply_journey_transition
from app.models.journey import PatientJourney
from app.models.tenant import Branch
from app.notifications import service as notification_service
from app.patients import service as patient_service
from app.receptionist.intent import (
    PatientType,
    ReceptionIntent,
    _ensure_loopback_url,
    classify_intent,
)
from app.receptionist.language import (
    normalize_base_language,
    normalize_call_language,
    resolve_turn_language,
)
from app.receptionist.session import (
    PendingReceptionAppointmentAction,
    ReceptionAppointmentRecord,
    ReceptionSession,
    is_loopback_request,
    new_session,
    require_reception_session,
    require_routine_access,
)
from app.receptionist.speech import (
    UnsupportedTTSLanguageError,
    get_tts_capabilities_async,
    normalize_stt_language_hint,
    synthesize_local_speech,
    synthesize_speech_async,
    transcribe_local_audio,
    validate_audio_extension,
)
from app.safety import service as safety_service
from app.schemas.appointments import (
    AppointmentListResponse,
    AppointmentResponse,
    AvailabilityResponse,
    BookAppointmentRequest,
    DepartmentListResponse,
    DoctorListResponse,
    SlotSummary,
)
from app.schemas.appointments import (
    CancelAppointmentRequest as BackendCancelAppointmentRequest,
)
from app.schemas.appointments import (
    RescheduleAppointmentRequest as BackendRescheduleAppointmentRequest,
)
from app.schemas.calls import EndCallRequest, StartCallRequest
from app.schemas.escalations import CreateEscalationRequest
from app.schemas.notifications import NotificationRequest
from app.schemas.patients import (
    PatientLookupRequest as BackendPatientLookupRequest,
)
from app.schemas.patients import (
    RegisterPatientRequest as BackendRegisterPatientRequest,
)
from app.schemas.patients import (
    StartVerificationRequest as BackendStartVerificationRequest,
)
from app.schemas.patients import (
    VerifyChallengeRequest,
)
from app.schemas.receptionist import (
    BookReceptionAppointmentRequest,
    BookReceptionAppointmentResponse,
    DemoVerificationCodeResponse,
    HumanAssistanceResponse,
    LocalNotificationStatus,
    PatientLookupRequest,
    PatientLookupResult,
    PatientVerifiedResponse,
    ReceptionLanguageUpdateRequest,
    ReceptionLanguageUpdateResponse,
    ReceptionProviderStatus,
    ReceptionSessionStartRequest,
    ReceptionSessionStartResponse,
    ReceptionTurnRequest,
    ReceptionTurnResponse,
    RegisterNewPatientRequest,
    RegisterNewPatientResponse,
    SpeechSynthesisRequest,
    SpeechTranscriptionResponse,
    StartVerificationRequest,
    StartVerificationResponse,
    VerifiedPatientAppointmentSummary,
    VerifyPatientRequest,
)
from app.schemas.safety import SafetyEvaluateRequest, SafetySignals

logger = logging.getLogger("anvaya.receptionist")
router = APIRouter(prefix="/receptionist", tags=["Local Patient Receptionist"])

_MAX_AUDIO_BYTES = 12 * 1024 * 1024
_HUMAN_REQUEST_PHRASES = (
    "talk to a person",
    "speak to a person",
    "talk to a human",
    "speak to a human",
    "human help",
    "human assistance",
    "hospital staff",
    "talk to someone",
    "speak to someone",
    "representative",
    "real person",
    "insaan se baat",
    "staff se baat",
    "kisi insaan se baat",
    "receptionist se baat",
    "इंसान से बात",
    "किसी व्यक्ति से बात",
    "स्टाफ से बात",
    "staff jothe mathadbeku",
    "manushyara jothe maathadbeku",
    "ಸಿಬ್ಬಂದಿ ಜೊತೆ",
    "ಸ್ಟಾಫ್ ಜೊತೆ",
    "ಮನುಷ್ಯರ ಜೊತೆ ಮಾತನಾಡಿ",
    "ಮಾನವ ಸಹಾಯ",
)

_GREETING_BY_LANG = {
    "en": (
        "Hello, I’m ANVAYA’s local hospital receptionist. I can help with appointments and "
        "hospital information. I cannot diagnose or recommend treatment. You can ask for staff at any time."
    ),
    "hi": (
        "नमस्ते, मैं अन्वया अस्पताल की रिसेप्शनिस्ट हूँ। मैं अपॉइंटमेंट और अस्पताल की जानकारी में मदद कर सकती हूँ। "
        "मैं बीमारी की जांच या दवाई की सलाह नहीं दे सकती। आप कभी भी स्टाफ से बात करने के लिए कह सकते हैं।"
    ),
    "kn": (
        "ನಮಸ್ಕಾರ, ನಾನು ಅನ್ವಯ ಆಸ್ಪತ್ರೆಯ ಸ್ವಾಗತಕಾರಿಣಿ. ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಮತ್ತು ಆಸ್ಪತ್ರೆಯ ಮಾಹಿತಿಗೆ ಸಹಾಯ ಮಾಡಬಲ್ಲೆ. "
        "ನಾನು ರೋಗನಿರ್ಣಯ ಅಥವಾ ಚಿಕಿತ್ಸೆ ಶಿಫಾರಸು ಮಾಡುವುದಿಲ್ಲ. ನೀವು ಯಾವಾಗ ಬೇಕಾದರೂ ಸಿಬ್ಬಂದಿಯ ಸಹಾಯ ಕೇಳಬಹುದು."
    ),
}

_ESCALATION_REPLY_BY_LANG = {
    "en": (
        "A request for staff assistance has been recorded. This does not connect your call to staff. "
        "If this may be an emergency, call 108 immediately. I can’t diagnose or advise treatment."
    ),
    "hi": (
        "अस्पताल के स्टाफ की सहायता के लिए अनुरोध दर्ज किया गया है। इससे आपका कॉल स्टाफ से नहीं जुड़ता। "
        "यदि यह आपात स्थिति हो सकती है, तो तुरंत 108 पर कॉल करें। मैं निदान या उपचार की सलाह नहीं दे सकती।"
    ),
    "kn": (
        "ಆಸ್ಪತ್ರೆಯ ಸಿಬ್ಬಂದಿಯ ಸಹಾಯಕ್ಕಾಗಿ ವಿನಂತಿಯನ್ನು ದಾಖಲಿಸಲಾಗಿದೆ. ಇದರಿಂದ ನಿಮ್ಮ ಕರೆ ಸಿಬ್ಬಂದಿಗೆ ಸಂಪರ್ಕವಾಗುವುದಿಲ್ಲ. "
        "ಇದು ತುರ್ತು ಪರಿಸ್ಥಿತಿಯಾಗಿರಬಹುದು ಎಂದು ಭಾವಿಸಿದರೆ, ತಕ್ಷಣ 108ಕ್ಕೆ ಕರೆ ಮಾಡಿ. ನಾನು ರೋಗನಿರ್ಣಯ ಅಥವಾ ಚಿಕಿತ್ಸೆಯ "
        "ಸಲಹೆ ನೀಡಲಾರೆ."
    ),
}


class _NoExternalDeliveryProvider:
    provider_name = "not_configured"

    async def deliver(self, **_: object) -> tuple[bool, str]:
        return False, "No external messaging provider is configured; no message was sent."


def _session_registry(request: Request) -> dict[UUID, ReceptionSession]:
    registry = getattr(request.app.state, "receptionist_sessions", None)
    if registry is None:
        registry = {}
        request.app.state.receptionist_sessions = registry
    return registry


def _require_verified(session: ReceptionSession) -> None:
    require_routine_access(session)
    if session.patient_id is None or session.verification_token is None:
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PATIENT_NOT_VERIFIED",
            "Complete patient verification or registration before accessing patient information.",
        )


async def _verified_context(
    session: ReceptionSession,
    settings: Settings,
    db: AsyncSession,
) -> VerifiedPatientContext:
    _require_verified(session)
    assert session.verification_token is not None
    return await _validate_verification_header(
        session.verification_token,
        session.hospital_id,
        db,
        settings,
    )


async def _record_safety_evaluation(
    *,
    session: ReceptionSession,
    text: str,
    settings: Settings,
    db: AsyncSession,
    request: Request,
    signals: SafetySignals | None = None,
):
    result = await safety_service.evaluate_safety(
        db,
        hospital_id=session.hospital_id,
        payload=SafetyEvaluateRequest(
            call_id=session.call_id,
            journey_id=session.journey_id,
            utterance_text=text,
            language=session.language,
            signals=signals,
        ),
        settings=settings,
        actor_id="local-receptionist",
        broker=getattr(request.app.state, "event_broker", None),
    )
    session.last_safety_evaluation_id = result.evaluation_id
    return result


def _escalation_reason(
    *,
    result,
    verification_failure: bool = False,
) -> EscalationReasonCode:
    if verification_failure:
        return EscalationReasonCode.VERIFICATION_FAILED
    categories = {rule.category.value for rule in result.triggered_rules}
    if "EXPLICIT_HUMAN_REQUEST" in categories:
        return EscalationReasonCode.EXPLICIT_HUMAN_REQUEST
    if "VERIFICATION_LOCKOUT" in categories:
        return EscalationReasonCode.VERIFICATION_FAILED
    if "CARDIAC" in categories or "NEUROLOGICAL" in categories or categories:
        return EscalationReasonCode.CLINICAL_RED_FLAG
    return EscalationReasonCode.CALLER_DISTRESS


async def _create_escalation(
    *,
    session: ReceptionSession,
    result,
    settings: Settings,
    request: Request,
    db: AsyncSession,
    verification_failure: bool = False,
) -> UUID:
    if session.escalation_id is not None:
        return session.escalation_id

    reason = _escalation_reason(result=result, verification_failure=verification_failure)
    summary = (
        "Patient verification could not be completed; staff assistance is required."
        if verification_failure
        else "Deterministic safety rules requested immediate human follow-up."
    )
    _, body = await escalation_service.create_escalation(
        db,
        hospital_id=session.hospital_id,
        branch_id=session.branch_id,
        payload=CreateEscalationRequest(
            call_id=session.call_id,
            journey_id=session.journey_id,
            patient_id=session.patient_id,
            is_patient_verified=session.patient_id is not None,
            reason_code=reason,
            severity=result.risk_level,
            safety_evaluation_id=result.evaluation_id,
            summary=summary,
            recommended_next_action=(
                "A supervisor should contact the patient promptly. Do not provide diagnosis or treatment advice."
            ),
            language=session.language,
        ),
        idempotency_key=f"web-escalation-{session.session_id.hex}",
        actor_id="local-receptionist",
        broker=getattr(request.app.state, "event_broker", None),
    )
    session.escalation_id = UUID(body["escalation_id"])
    session.safety_escalated = True
    return session.escalation_id


@router.post("/sessions", response_model=ReceptionSessionStartResponse, status_code=201)
async def start_reception_session(
    payload: ReceptionSessionStartRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> ReceptionSessionStartResponse:
    if not is_loopback_request(request):
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "LOCAL_ONLY",
            "The patient receptionist is available only from this computer.",
        )
    try:
        call_language = normalize_call_language(payload.language)
        base_language = normalize_base_language(payload.language)
    except ValueError as exc:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", str(exc)) from exc

    branch = (
        await db.execute(
            select(Branch).where(
                Branch.id == payload.branch_id,
                Branch.hospital_id == payload.hospital_id,
                Branch.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if branch is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Active hospital branch not found.")

    session_id = uuid4()
    _, call_body = await call_service.start_call_session(
        db,
        hospital_id=payload.hospital_id,
        branch_id=payload.branch_id,
        payload=StartCallRequest(
            external_call_sid=f"WEB-{session_id.hex}",
            channel=CallChannel.WEBRTC,
            language=call_language,
        ),
        actor_id="local-receptionist",
        idempotency_key=f"web-call-{session_id.hex}",
    )
    session, token = new_session(
        hospital_id=payload.hospital_id,
        branch_id=payload.branch_id,
        call_id=UUID(call_body["call_id"]),
        journey_id=UUID(call_body["journey_id"]),
        language=base_language,
        call_language=call_language,
        ttl_seconds=settings.receptionist_session_ttl_seconds,
        settings=settings,
    )
    _session_registry(request)[session.session_id] = session
    return ReceptionSessionStartResponse(
        session_id=session.session_id,
        session_token=token,
        call_id=session.call_id,
        journey_id=session.journey_id,
        expires_at=session.expires_at,
        greeting=_GREETING_BY_LANG.get(base_language, _GREETING_BY_LANG["en"]),
        language=base_language,
    )


async def _persist_active_call_language(
    db: AsyncSession,
    *,
    session: ReceptionSession,
    base_language: str,
    call_language: str,
) -> None:
    """Sync in-memory receptionist language state and persist CallSession.language for active calls."""
    session.language = base_language
    if call_language != session.call_language:
        updated = await call_service.update_call_language(
            db,
            hospital_id=session.hospital_id,
            call_id=session.call_id,
            language=call_language,
            actor_id="local-receptionist",
            journey_id=session.journey_id,
        )
        if updated:
            session.call_language = call_language


async def _apply_patient_language_preference(
    db: AsyncSession,
    *,
    session: ReceptionSession,
    preferred_language: str,
) -> None:
    """Apply a saved preference to this call only; never write it back to the patient."""
    try:
        call_language = normalize_call_language(preferred_language)
        base_language = normalize_base_language(preferred_language)
    except ValueError:
        logger.warning("receptionist_saved_language_unsupported")
        return
    session.preferred_language = call_language
    await _persist_active_call_language(
        db,
        session=session,
        base_language=base_language,
        call_language=call_language,
    )


@router.patch("/sessions/language", response_model=ReceptionLanguageUpdateResponse)
async def update_session_language(
    payload: ReceptionLanguageUpdateRequest,
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> ReceptionLanguageUpdateResponse:
    """Switch active session language and persist CallSession.language without resetting context."""
    require_routine_access(session)
    call_lang = normalize_call_language(payload.language)
    base_lang = normalize_base_language(payload.language)
    await _persist_active_call_language(
        db,
        session=session,
        base_language=base_lang,
        call_language=call_lang,
    )
    tts_map, _ = await get_tts_capabilities_async(settings=settings)
    tts_ok = bool(tts_map.get(base_lang, False))
    msg = (
        f"Language switched to '{call_lang}'. Existing session context is preserved."
        if tts_ok
        else (
            f"Language switched to '{call_lang}'. Existing session context is preserved, "
            f"but no Windows SAPI voice is installed for '{base_lang}'; written responses remain active."
        )
    )
    return ReceptionLanguageUpdateResponse(
        session_language=base_lang,
        call_language=call_lang,
        text_to_speech="available" if tts_ok else "unavailable",
        tts_available=tts_ok,
        message=msg,
    )


@router.get("/providers", response_model=ReceptionProviderStatus)
async def get_provider_status(
    language: str | None = Query(default=None),
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
) -> ReceptionProviderStatus:
    try:
        base_lang = normalize_base_language(language or session.language)
    except ValueError as exc:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", str(exc)) from exc

    try:
        base_url = _ensure_loopback_url(settings.local_llm_base_url)
        async with httpx.AsyncClient(timeout=1.5) as client:
            response = await client.get(f"{base_url}/api/tags")
            response.raise_for_status()
            tags = response.json().get("models", [])
        ollama_available = any(
            isinstance(model, dict)
            and model.get("name", "").split(":")[0] == settings.local_llm_model.split(":")[0]
            and model.get("name") == settings.local_llm_model
            for model in tags
        )
    except (httpx.HTTPError, ValueError, TypeError):
        ollama_available = False

    tts_avail, tts_provider_label = await get_tts_capabilities_async(settings=settings)
    tts_languages: dict[str, Literal["available", "unavailable"]] = {
        lang: ("available" if is_ok else "unavailable")
        for lang, is_ok in tts_avail.items()
    }
    active_tts_ok = bool(tts_avail.get(base_lang, False))

    return ReceptionProviderStatus(
        ollama="available" if ollama_available else "unavailable",
        llm_model=settings.local_llm_model,
        speech_to_text=(
            "available" if importlib.util.find_spec("faster_whisper") is not None else "unavailable"
        ),
        speech_to_text_model=settings.local_stt_model,
        text_to_speech="available" if active_tts_ok else "unavailable",
        text_to_speech_provider=tts_provider_label,
        active_language=base_lang,
        tts_languages=tts_languages,
        fallback="Typed conversation and deterministic intent rules remain available.",
    )


def _filter_future_slots(slots, now_utc: datetime | None = None):
    """Filter slot list to timestamps strictly in the future, normalizing naive/aware UTC."""
    ref = now_utc or datetime.now(UTC)
    return [
        slot
        for slot in slots
        if (slot.start_time.replace(tzinfo=UTC) if slot.start_time.tzinfo is None else slot.start_time.astimezone(UTC))
        > ref
    ]


def _localized_reply(lang: str, key: str, **fmt: str) -> str:
    """Return concise, non-diagnostic receptionist text in en, hi, or kn."""
    templates: dict[str, dict[str, str]] = {
        "en": {
            "escalated_wait": (
                "A request for staff assistance has been recorded. This does not connect your call to staff. "
                "If this may be an emergency, call 108 immediately."
            ),
            "clarify_language": (
                "I want to be sure I understand you properly. Which language do you prefer: "
                "English, Hindi, or Kannada?"
            ),
            "need_verify": (
                "I can check real appointment availability and book after you confirm a slot. "
                "First, complete returning-patient verification or consented new-patient registration."
            ),
            "ask_dept": "Which hospital department would you like to visit?",
            "ask_date": "What date would you prefer? Please choose a date within the next 30 days.",
            "bad_date": "Please choose an appointment date from today through the next 30 days.",
            "bad_dept": "I could not match that department. Please choose one from the hospital departments.",
            "slots_found": "Available appointments are: {offered}. Select a slot and confirm it before I book.",
            "no_slots": "There are no available {dept} appointments in that date range. Try another date or ask hospital staff for help.",
            "verify_for_appts": "Please verify your identity first; I can’t show appointment details before verification.",
            "no_appts": "There are no appointments available to show for your verified profile.",
            "appts_list": "Your appointment records are: {summary}.",
            "welcome_back": "Welcome back. I can see an appointment record in {department}.",
            "no_active_appointments": "I couldn't find an active appointment to {action}.",
            "select_appointment": (
                "I found several active appointments: {options}. Which one would you like to {action}?"
            ),
            "ask_reschedule_date": "What date would you prefer for {reference}? Please choose within 30 days.",
            "no_reschedule_slots": "I couldn't find an available time on {date}. What other date works?",
            "available_reschedule_slots": "Available alternatives are: {options}. Which one would you prefer?",
            "confirm_reschedule": (
                "Please confirm: move {reference} with {doctor} ({department}) to {date} at {time}? Say yes or no."
            ),
            "confirm_cancel": (
                "Please confirm cancellation of {reference} with {doctor} ({department}) on {date}? Say yes or no."
            ),
            "appointment_change_cancelled": "Understood; no appointment changes were made.",
            "appointment_rescheduled": (
                "Your appointment {reference} was rescheduled with {doctor} ({department}) to {date} at {time}."
            ),
            "appointment_cancelled": "Your appointment {reference} with {doctor} has been cancelled.",
            "reschedule_slot_unavailable": (
                "That time is no longer available. Current options are: {options}. Which would you like?"
            ),
            "appointment_change_escalated": (
                "I couldn't complete that appointment change. A request for staff review has been recorded; "
                "this does not connect your call to staff."
            ),
            "confirm_yes_no": "Please answer yes or no to confirm this appointment change.",
            "human_help": "You can request human assistance at any time. I’m ready to help with hospital administration.",
            "greeting": "Hello. I can help with hospital appointments and general hospital information.",
            "general": (
                "I can help with appointments or hospital information. I can’t diagnose symptoms or "
                "recommend medicines or treatment."
            ),
            "switched": "I’ve switched our conversation to English. How can I help you?",
        },
        "hi": {
            "escalated_wait": (
                "अस्पताल के स्टाफ की सहायता के लिए अनुरोध दर्ज किया गया है। इससे आपका कॉल स्टाफ से नहीं जुड़ता। "
                "यदि यह आपात स्थिति हो सकती है, तो तुरंत 108 पर कॉल करें।"
            ),
            "clarify_language": (
                "कृपया बताएं कि आप किस भाषा में बात करना पसंद करेंगे: English, हिंदी (Hindi), या ಕನ್ನಡ (Kannada)?"
            ),
            "need_verify": (
                "स्लॉट की उपलब्धता देखने और अपॉइंटमेंट बुक करने से पहले, कृपया रिटर्निंग पेशेंट वेरिफिकेशन "
                "या सहमति के साथ नया पंजीकरण पूरा करें।"
            ),
            "ask_dept": "आप किस अस्पताल विभाग (department) में डॉक्टर से मिलना चाहेंगे?",
            "ask_date": "आप किस तारीख का अपॉइंटमेंट चाहेंगे? कृपया अगले 30 दिनों के भीतर की तारीख चुनें।",
            "bad_date": "कृपया आज से अगले 30 दिनों के भीतर की अपॉइंटमेंट तारीख चुनें।",
            "bad_dept": "वह विभाग नहीं मिल सका। कृपया अस्पताल के उपलब्ध विभागों में से चुनें।",
            "slots_found": "उपलब्ध अपॉइंटमेंट समय हैं: {offered}। बुक करने से पहले कृपया एक स्लॉट चुनें और पुष्टि करें।",
            "no_slots": "{dept} के लिए इस तारीख में कोई उपलब्ध स्लॉट नहीं है। कृपया दूसरी तारीख चुनें या स्टाफ की सहायता लें।",
            "verify_for_appts": "कृपया पहले अपनी पहचान सत्यापित करें; सत्यापन के बिना अपॉइंटमेंट विवरण नहीं दिखाए जा सकते।",
            "no_appts": "आपके सत्यापित प्रोफाइल के लिए कोई अपॉइंटमेंट रिकॉर्ड नहीं मिला।",
            "appts_list": "आपके अपॉइंटमेंट रिकॉर्ड हैं: {summary}।",
            "welcome_back": "वापस स्वागत है। मुझे {department} विभाग में आपका एक अपॉइंटमेंट रिकॉर्ड दिख रहा है।",
            "no_active_appointments": "मुझे {action} के लिए कोई सक्रिय अपॉइंटमेंट नहीं मिला।",
            "select_appointment": "कई सक्रिय अपॉइंटमेंट मिले: {options}। आप किसे {action} करना चाहते हैं?",
            "ask_reschedule_date": "{reference} के लिए आप कौन-सी तारीख चाहते हैं? कृपया 30 दिनों के भीतर की तारीख चुनें।",
            "no_reschedule_slots": "{date} को कोई समय उपलब्ध नहीं है। आपके लिए कौन-सी दूसरी तारीख ठीक रहेगी?",
            "available_reschedule_slots": "उपलब्ध विकल्प हैं: {options}। आप कौन-सा समय चुनेंगे?",
            "confirm_reschedule": (
                "पुष्टि करें: क्या {reference} को {doctor} ({department}) के साथ {date} को {time} पर बदल दूँ? हाँ या नहीं कहें।"
            ),
            "confirm_cancel": (
                "पुष्टि करें: क्या {reference} का {doctor} ({department}) के साथ {date} वाला अपॉइंटमेंट रद्द कर दूँ? हाँ या नहीं कहें।"
            ),
            "appointment_change_cancelled": "ठीक है, अपॉइंटमेंट में कोई बदलाव नहीं किया गया।",
            "appointment_rescheduled": (
                "आपका अपॉइंटमेंट {reference}, {doctor} ({department}) के साथ {date} को {time} पर बदल दिया गया है।"
            ),
            "appointment_cancelled": "आपका अपॉइंटमेंट {reference}, {doctor} के साथ रद्द कर दिया गया है।",
            "reschedule_slot_unavailable": "वह समय अब उपलब्ध नहीं है। नए विकल्प: {options}। आप कौन-सा चुनेंगे?",
            "appointment_change_escalated": (
                "मैं यह बदलाव पूरा नहीं कर सकी। स्टाफ समीक्षा के लिए अनुरोध दर्ज किया गया है; इससे आपका कॉल स्टाफ से नहीं जुड़ता।"
            ),
            "confirm_yes_no": "कृपया इस बदलाव की पुष्टि के लिए हाँ या नहीं कहें।",
            "human_help": "आप कभी भी स्टाफ से सहायता मांग सकते हैं। मैं अस्पताल प्रबंधन कार्यों में मदद के लिए तैयार हूँ।",
            "greeting": "नमस्ते। मैं अस्पताल अपॉइंटमेंट और सामान्य जानकारी में मदद कर सकती हूँ।",
            "general": (
                "मैं अपॉइंटमेंट और अस्पताल जानकारी में मदद कर सकती हूँ। मैं बीमारी का निदान या दवाई की सलाह नहीं दे सकती।"
            ),
            "switched": "ठीक है, अब हम हिंदी में बात करेंगे। बताइए मैं आपकी क्या सहायता कर सकती हूँ?",
        },
        "kn": {
            "escalated_wait": (
                "ಆಸ್ಪತ್ರೆಯ ಸಿಬ್ಬಂದಿಯ ಸಹಾಯಕ್ಕಾಗಿ ವಿನಂತಿಯನ್ನು ದಾಖಲಿಸಲಾಗಿದೆ. ಇದರಿಂದ ನಿಮ್ಮ ಕರೆ ಸಿಬ್ಬಂದಿಗೆ "
                "ಸಂಪರ್ಕವಾಗುವುದಿಲ್ಲ. ಇದು ತುರ್ತು ಪರಿಸ್ಥಿತಿಯಾಗಿರಬಹುದು ಎಂದು ಭಾವಿಸಿದರೆ, ತಕ್ಷಣ 108ಕ್ಕೆ ಕರೆ ಮಾಡಿ."
            ),
            "clarify_language": (
                "ನೀವು ಯಾವ ಭಾಷೆಯಲ್ಲಿ ಮಾತನಾಡಲು ಬಯಸುತ್ತೀರಿ: English, हिंदी (Hindi), ಅಥವಾ ಕನ್ನಡ (Kannada)?"
            ),
            "need_verify": (
                "ಲಭ್ಯವಿರುವ ಸಮಯ ನೋಡಲು ಮತ್ತು ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಮಾಡಲು, ದಯವಿಟ್ಟು ಮೊದಲು ರೋಗಿ ಗುರುತು ಪರಿಶೀಲನೆ "
                "ಅಥವಾ ಸಮ್ಮತಿಯೊಂದಿಗೆ ಹೊಸ ನೋಂದಣಿ ಪೂರ್ಣಗೊಳಿಸಿ."
            ),
            "ask_dept": "ನೀವು ಆಸ್ಪತ್ರೆಯ ಯಾವ ವಿಭಾಗದಲ್ಲಿ (department) ವೈದ್ಯರನ್ನು ಭೇಟಿಯಾಗಲು ಬಯಸುತ್ತೀರಿ?",
            "ask_date": "ನಿಮಗೆ ಯಾವ ದಿನಾಂಕದಂದು ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬೇಕು? ದಯವಿಟ್ಟು ಮುಂದಿನ 30 ದಿನಗಳಲ್ಲಿ ಒಂದು ದಿನಾಂಕ ತಿಳಿಸಿ.",
            "bad_date": "ದಯವಿಟ್ಟು ಇಂದಿನಿಂದ ಮುಂದಿನ 30 ದಿನಗಳ ಒಳಗಿನ ದಿನಾಂಕವನ್ನು ಆಯ್ಕೆಮಾಡಿ.",
            "bad_dept": "ಆ ವಿಭಾಗ ಕಂಡುಬಂದಿಲ್ಲ. ದಯವಿಟ್ಟು ಆಸ್ಪತ್ರೆಯ ಲಭ್ಯವಿರುವ ವಿಭಾಗಗಳಲ್ಲಿ ಒಂದನ್ನು ಆಯ್ಕೆಮಾಡಿ.",
            "slots_found": "ಲಭ್ಯವಿರುವ ಸಮಯಗಳು: {offered}. ಬುಕ್ ಮಾಡುವ ಮೊದಲು ದಯವಿಟ್ಟು ಸಮಯವನ್ನು ಆಯ್ಕೆಮಾಡಿ ದೃಢೀಕರಿಸಿ.",
            "no_slots": "ಆ ದಿನಾಂಕದಲ್ಲಿ {dept} ವಿಭಾಗಕ್ಕೆ ಲಭ್ಯವಿರುವ ಸ್ಲಾಟ್‌ಗಳಿಲ್ಲ. ಬೇರೆ ದಿನಾಂಕ ಪ್ರಯತ್ನಿಸಿ ಅಥವಾ ಸಿಬ್ಬಂದಿ ಸಹಾಯ ಪಡೆಯಿರಿ.",
            "verify_for_appts": "ದಯವಿಟ್ಟು ಮೊದಲು ನಿಮ್ಮ ಗುರುತನ್ನು ಪರಿಶೀಲಿಸಿ; ಪರಿಶೀಲನೆಯಿಲ್ಲದೆ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ವಿವರ ತೋರಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ.",
            "no_appts": "ನಿಮ್ಮ ಪರಿಶೀಲಿತ ಪ್ರೊಫೈಲ್‌ನಲ್ಲಿ ಯಾವುದೇ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳಿಲ್ಲ.",
            "appts_list": "ನಿಮ್ಮ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ವಿವರಗಳು: {summary}.",
            "welcome_back": "ಮತ್ತೆ ಸ್ವಾಗತ. {department} ವಿಭಾಗದಲ್ಲಿ ನಿಮ್ಮ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ದಾಖಲೆ ಕಾಣುತ್ತಿದೆ.",
            "no_active_appointments": "{action} ಮಾಡಲು ಸಕ್ರಿಯ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಕಂಡುಬಂದಿಲ್ಲ.",
            "select_appointment": "ಹಲವು ಸಕ್ರಿಯ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳಿವೆ: {options}. ಯಾವುದನ್ನು {action} ಮಾಡಲು ಬಯಸುತ್ತೀರಿ?",
            "ask_reschedule_date": "{reference}ಗೆ ಯಾವ ದಿನಾಂಕ ಬೇಕು? ದಯವಿಟ್ಟು ಮುಂದಿನ 30 ದಿನಗಳೊಳಗಿನ ದಿನಾಂಕ ತಿಳಿಸಿ.",
            "no_reschedule_slots": "{date}ರಂದು ಸಮಯ ಲಭ್ಯವಿಲ್ಲ. ಬೇರೆ ಯಾವ ದಿನಾಂಕ ನಿಮಗೆ ಅನುಕೂಲ?",
            "available_reschedule_slots": "ಲಭ್ಯವಿರುವ ಪರ್ಯಾಯಗಳು: {options}. ಯಾವ ಸಮಯವನ್ನು ಆಯ್ಕೆಮಾಡುತ್ತೀರಿ?",
            "confirm_reschedule": (
                "ದೃಢೀಕರಿಸಿ: {reference} ಅನ್ನು {doctor} ({department}) ಜೊತೆ {date}ರಂದು {time}ಗೆ ಬದಲಾಯಿಸಲೇ? ಹೌದು ಅಥವಾ ಬೇಡ ಎಂದು ಹೇಳಿ."
            ),
            "confirm_cancel": (
                "ದೃಢೀಕರಿಸಿ: {reference}ರ {doctor} ({department}) ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಅನ್ನು {date}ರಂದು ರದ್ದುಗೊಳಿಸಲೇ? ಹೌದು ಅಥವಾ ಬೇಡ ಎಂದು ಹೇಳಿ."
            ),
            "appointment_change_cancelled": "ಸರಿ, ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ನಲ್ಲಿ ಯಾವುದೇ ಬದಲಾವಣೆ ಮಾಡಿಲ್ಲ.",
            "appointment_rescheduled": (
                "ನಿಮ್ಮ {reference} ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಅನ್ನು {doctor} ({department}) ಜೊತೆ {date}ರಂದು {time}ಗೆ ಬದಲಾಯಿಸಲಾಗಿದೆ."
            ),
            "appointment_cancelled": "ನಿಮ್ಮ {reference} ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಅನ್ನು {doctor} ಜೊತೆ ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ.",
            "reschedule_slot_unavailable": "ಆ ಸಮಯ ಈಗ ಲಭ್ಯವಿಲ್ಲ. ಹೊಸ ಆಯ್ಕೆಗಳು: {options}. ಯಾವುದನ್ನು ಆಯ್ಕೆಮಾಡುತ್ತೀರಿ?",
            "appointment_change_escalated": (
                "ಈ ಬದಲಾವಣೆಯನ್ನು ಪೂರ್ಣಗೊಳಿಸಲಾಗಲಿಲ್ಲ. ಸಿಬ್ಬಂದಿ ಪರಿಶೀಲನೆಗಾಗಿ ವಿನಂತಿ ದಾಖಲಿಸಲಾಗಿದೆ; ಇದರಿಂದ ಕರೆ ಸಿಬ್ಬಂದಿಗೆ ಸಂಪರ್ಕವಾಗುವುದಿಲ್ಲ."
            ),
            "confirm_yes_no": "ಈ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬದಲಾವಣೆಯನ್ನು ದೃಢೀಕರಿಸಲು ಹೌದು ಅಥವಾ ಬೇಡ ಎಂದು ಹೇಳಿ.",
            "human_help": "ನೀವು ಯಾವಾಗ ಬೇಕಾದರೂ ಸಿಬ್ಬಂದಿ ಸಹಾಯ ಕೇಳಬಹುದು. ಆಸ್ಪತ್ರೆಯ ಆಡಳಿತ ಸೇವೆಗಳಿಗೆ ನಾನು ಸಹಾಯ ಮಾಡಬಲ್ಲೆ.",
            "greeting": "ನಮಸ್ಕಾರ. ಆಸ್ಪತ್ರೆ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಮತ್ತು ಸಾಮಾನ್ಯ ಮಾಹಿತಿಗೆ ನಾನು ಸಹಾಯ ಮಾಡಬಲ್ಲೆ.",
            "general": (
                "ನಾನು ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಮತ್ತು ಆಸ್ಪತ್ರೆಯ ಮಾಹಿತಿಗೆ ಸಹಾಯ ಮಾಡಬಲ್ಲೆ. ನಾನು ರೋಗನಿರ್ಣಯ ಅಥವಾ ಔಷಧಿ ಸಲಹೆ ನೀಡುವುದಿಲ್ಲ."
            ),
            "switched": "ಸರಿ, ಇನ್ನು ಮುಂದೆ ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡೋಣ. ನಾನು ಹೇಗೆ ಸಹಾಯ ಮಾಡಲಿ?",
        },
    }
    bucket = templates.get(lang, templates["en"])
    return bucket[key].format(**fmt)


def _cache_patient_appointments(
    session: ReceptionSession,
    appointments: list[AppointmentResponse],
) -> None:
    session.appointment_records = [
        ReceptionAppointmentRecord(
            appointment_id=appointment.appointment_id,
            booking_reference=appointment.booking_reference,
            doctor_name=appointment.doctor_name,
            department_name=appointment.department_name,
            doctor_id=appointment.doctor_id,
            branch_id=appointment.branch_id,
            start_time=appointment.start_time,
            status=appointment.status,
            consultation_type=appointment.consultation_type,
        )
        for appointment in appointments[:5]
    ]
    session.appointment_summaries = [
        VerifiedPatientAppointmentSummary(
            booking_reference=appointment.booking_reference,
            doctor_name=appointment.doctor_name,
            department_name=appointment.department_name,
            start_time=appointment.start_time,
            status=appointment.status,
        )
        for appointment in appointments[:5]
    ]


async def _load_patient_appointments(
    session: ReceptionSession,
    settings: Settings,
    db: AsyncSession,
    *,
    refresh: bool = False,
) -> list[ReceptionAppointmentRecord]:
    if session.appointment_records is None or refresh:
        verified_ctx = await _verified_context(session, settings, db)
        assert session.patient_id is not None
        history = await appointment_service.list_patient_appointments(
            db,
            hospital_id=session.hospital_id,
            branch_id=session.branch_id,
            patient_id=session.patient_id,
            status_filter=None,
            verified_ctx=verified_ctx,
        )
        _cache_patient_appointments(session, history.appointments)
    return session.appointment_records or []


def _active_reception_appointments(
    appointments: list[ReceptionAppointmentRecord],
) -> list[ReceptionAppointmentRecord]:
    return [
        appointment
        for appointment in appointments
        if appointment.status.value in appointment_service._ACTIVE_APPOINTMENT_STATUSES
    ]


def _spoken_choice_index(text: str, option_count: int) -> int | None:
    normalized = re.sub(r"[^\w:]+", " ", text.casefold()).strip()
    ordinal_words = (
        ("first", "1st", "one"),
        ("second", "2nd", "two"),
        ("third", "3rd", "three"),
        ("fourth", "4th", "four"),
        ("fifth", "5th", "five"),
    )
    for index in range(min(option_count, len(ordinal_words))):
        number = index + 1
        words = "|".join(re.escape(word) for word in ordinal_words[index])
        if (
            re.search(rf"\b(?:option|appointment|slot|number)\s*{number}\b", normalized)
            or re.search(rf"\b(?:the\s+)?(?:{words})(?:\s+one)?\b", normalized)
            or normalized == str(number)
        ):
            return index
    return None


def _select_appointment(
    text: str,
    appointments: list[ReceptionAppointmentRecord],
) -> ReceptionAppointmentRecord | None:
    normalized = text.casefold()
    matches = [
        appointment
        for appointment in appointments
        if appointment.booking_reference.casefold() in normalized
    ]
    if len(matches) == 1:
        return matches[0]
    index = _spoken_choice_index(text, len(appointments))
    return appointments[index] if index is not None else None


def _select_slot(text: str, slots: list[SlotSummary]) -> SlotSummary | None:
    normalized = text.casefold()
    exact_matches = [
        slot
        for slot in slots
        if slot.local_start_time.casefold() in normalized
        or str(slot.slot_id).casefold() in normalized
    ]
    if len(exact_matches) == 1:
        return exact_matches[0]
    index = _spoken_choice_index(text, len(slots))
    return slots[index] if index is not None else None


def _explicit_appointment_confirmation(text: str) -> bool | None:
    normalized = re.sub(r"[^\w]+", " ", text.casefold()).strip()
    yes_phrases = {
        "yes",
        "yes please",
        "yeah",
        "yep",
        "sure",
        "confirm",
        "confirmed",
        "go ahead",
        "please do",
        "okay",
        "ok",
        "haan",
        "hanji",
        "ji haan",
        "theek hai",
        "kar do",
        "houdu",
        "howdu",
        "sari",
        "maadi",
        "ಹೌದು",
        "ಸರಿ",
        "ಮಾಡಿ",
    }
    no_phrases = {
        "no",
        "nope",
        "no please",
        "cancel",
        "stop",
        "do not",
        "dont",
        "nahi",
        "nahin",
        "नहीं",
        "नही",
        "mat karo",
        "rehne do",
        "beda",
        "ಬೇಡ",
        "ರದ್ದು",
    }
    if normalized in yes_phrases:
        return True
    if normalized in no_phrases:
        return False
    return None


def _format_appointment_choices(
    appointments: list[ReceptionAppointmentRecord],
    settings: Settings,
) -> str:
    timezone = ZoneInfo(settings.hospital_default_timezone)

    def local_start_time(appointment: ReceptionAppointmentRecord) -> datetime:
        start_time = appointment.start_time
        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=UTC)
        return start_time.astimezone(timezone)

    return "; ".join(
        f"{index}. {appointment.booking_reference} with {appointment.doctor_name} "
        f"({appointment.department_name}) at {local_start_time(appointment):%Y-%m-%d %H:%M}"
        for index, appointment in enumerate(appointments, start=1)
    )


def _format_slot_choices(slots: list[SlotSummary]) -> str:
    return "; ".join(
        f"{index}. {slot.doctor_name} on {slot.local_date.isoformat()} at {slot.local_start_time}"
        for index, slot in enumerate(slots, start=1)
    )


def _appointment_action_response(
    session: ReceptionSession,
    *,
    intent: ReceptionIntent,
    reply: str,
    patient_type: PatientType = "UNKNOWN",
    availability_slots: list[SlotSummary] | None = None,
    escalated: bool = False,
    escalation_id: UUID | None = None,
) -> ReceptionTurnResponse:
    return ReceptionTurnResponse(
        intent=intent,
        patient_type=patient_type,
        assistant_reply=reply,
        llm_mode="RULE_BASED_FALLBACK",
        availability_slots=availability_slots or [],
        escalated=escalated,
        escalation_id=escalation_id,
        session_language=session.language,
        detected_language=session.call_language,
    )


async def _create_appointment_workflow_escalation(
    session: ReceptionSession,
    request: Request,
    db: AsyncSession,
) -> UUID:
    if session.escalation_id is not None:
        return session.escalation_id
    _, body = await escalation_service.create_escalation(
        db,
        hospital_id=session.hospital_id,
        branch_id=session.branch_id,
        payload=CreateEscalationRequest(
            call_id=session.call_id,
            journey_id=session.journey_id,
            patient_id=session.patient_id,
            is_patient_verified=session.patient_id is not None,
            reason_code=EscalationReasonCode.SYSTEM_UNAVAILABLE,
            severity=SafetyRiskLevel.MODERATE,
            summary="The receptionist could not complete an appointment change because the appointment service failed.",
            recommended_next_action="Hospital staff should review the appointment change request.",
            language=session.language,
        ),
        idempotency_key=f"web-appointment-change-escalation-{session.session_id.hex}",
        actor_id="local-receptionist",
        broker=getattr(request.app.state, "event_broker", None),
    )
    session.escalation_id = UUID(body["escalation_id"])
    session.safety_escalated = True
    return session.escalation_id


async def _available_reschedule_slots(
    session: ReceptionSession,
    pending: PendingReceptionAppointmentAction,
    appointment: ReceptionAppointmentRecord,
    db: AsyncSession,
) -> list[SlotSummary]:
    assert pending.requested_date is not None
    availability = await appointment_service.get_availability(
        db,
        hospital_id=session.hospital_id,
        branch_id=session.branch_id,
        date_from=pending.requested_date,
        date_to=pending.requested_date,
        doctor_id=appointment.doctor_id,
        consultation_type=appointment.consultation_type,
    )
    pending.available_slots = _filter_future_slots(availability.slots)[:5]
    pending.new_slot_id = None
    return pending.available_slots


async def _continue_appointment_action(
    session: ReceptionSession,
    *,
    text: str,
    preferred_date: date | None,
    patient_type: PatientType,
    request: Request,
    settings: Settings,
    db: AsyncSession,
) -> ReceptionTurnResponse:
    pending = session.pending_appointment_action
    assert pending is not None
    action_label = (
        "reschedule"
        if pending.action_type == "RESCHEDULE_APPOINTMENT"
        else "cancel"
    )
    if session.patient_id is None:
        return _appointment_action_response(
            session,
            intent=pending.action_type,
            patient_type=patient_type,
            reply=_localized_reply(session.language, "verify_for_appts"),
        )

    appointments = await _load_patient_appointments(session, settings, db)
    if pending.awaiting_confirmation:
        confirmation = _explicit_appointment_confirmation(text)
        if confirmation is False:
            session.pending_appointment_action = None
            return _appointment_action_response(
                session,
                intent=pending.action_type,
                patient_type=patient_type,
                reply=_localized_reply(session.language, "appointment_change_cancelled"),
            )
        if confirmation is None:
            return _appointment_action_response(
                session,
                intent=pending.action_type,
                patient_type=patient_type,
                reply=_localized_reply(session.language, "confirm_yes_no"),
            )

        appointments = await _load_patient_appointments(
            session,
            settings,
            db,
            refresh=True,
        )
        record = next(
            (
                appointment
                for appointment in appointments
                if appointment.appointment_id == pending.appointment_id
            ),
            None,
        )
        if (
            record is None
            or record.status.value not in appointment_service._ACTIVE_APPOINTMENT_STATUSES
        ):
            session.pending_appointment_action = None
            return _appointment_action_response(
                session,
                intent=pending.action_type,
                patient_type=patient_type,
                reply=_localized_reply(
                    session.language,
                    "no_active_appointments",
                    action=action_label,
                ),
            )

        verified_ctx = await _verified_context(session, settings, db)
        try:
            if pending.action_type == "RESCHEDULE_APPOINTMENT":
                if pending.new_slot_id is None:
                    session.pending_appointment_action = None
                    return _appointment_action_response(
                        session,
                        intent=pending.action_type,
                        patient_type=patient_type,
                        reply=_localized_reply(session.language, "confirm_yes_no"),
                    )
                _, result_body = await appointment_service.reschedule_appointment(
                    db,
                    hospital_id=session.hospital_id,
                    appointment_id=record.appointment_id,
                    payload=BackendRescheduleAppointmentRequest(
                        call_id=session.call_id,
                        journey_id=session.journey_id,
                        new_slot_id=pending.new_slot_id,
                        reason="Patient requested a reschedule.",
                        explicit_confirmation=True,
                    ),
                    idempotency_key=pending.idempotency_key,
                    verified_ctx=verified_ctx,
                    actor_id="local-receptionist",
                )
            else:
                _, result_body = await appointment_service.cancel_appointment(
                    db,
                    hospital_id=session.hospital_id,
                    appointment_id=record.appointment_id,
                    payload=BackendCancelAppointmentRequest(
                        call_id=session.call_id,
                        journey_id=session.journey_id,
                        explicit_confirmation=True,
                        reason="Caller requested cancellation.",
                    ),
                    idempotency_key=pending.idempotency_key,
                    verified_ctx=verified_ctx,
                    actor_id="local-receptionist",
                )
        except AppError as exc:
            await db.rollback()
            logger.warning(
                "receptionist_appointment_change_failed",
                extra={"code": exc.code, "action": action_label},
            )
            if (
                pending.action_type == "RESCHEDULE_APPOINTMENT"
                and exc.code in {"SLOT_UNAVAILABLE", "SLOT_TYPE_MISMATCH"}
            ):
                pending.awaiting_confirmation = False
                pending.idempotency_key = uuid4().hex
                date_text = (
                    pending.requested_date.isoformat()
                    if pending.requested_date is not None
                    else "that date"
                )
                if pending.requested_date is not None:
                    slots = await _available_reschedule_slots(
                        session,
                        pending,
                        record,
                        db,
                    )
                    if slots:
                        return _appointment_action_response(
                            session,
                            intent=pending.action_type,
                            patient_type=patient_type,
                            reply=_localized_reply(
                                session.language,
                                "reschedule_slot_unavailable",
                                options=_format_slot_choices(slots),
                            ),
                            availability_slots=slots,
                        )
                pending.requested_date = None
                pending.available_slots = []
                return _appointment_action_response(
                    session,
                    intent=pending.action_type,
                    patient_type=patient_type,
                    reply=_localized_reply(
                        session.language,
                        "no_reschedule_slots",
                        date=date_text,
                    ),
                )
            session.pending_appointment_action = None
            escalation_id = await _create_appointment_workflow_escalation(
                session,
                request,
                db,
            )
            return _appointment_action_response(
                session,
                intent="HUMAN_HELP",
                patient_type=patient_type,
                reply=_localized_reply(session.language, "appointment_change_escalated"),
                escalated=True,
                escalation_id=escalation_id,
            )
        except SQLAlchemyError:
            await db.rollback()
            logger.exception(
                "receptionist_appointment_change_database_failure",
                extra={"action": action_label},
            )
            session.pending_appointment_action = None
            escalation_id = await _create_appointment_workflow_escalation(
                session,
                request,
                db,
            )
            return _appointment_action_response(
                session,
                intent="HUMAN_HELP",
                patient_type=patient_type,
                reply=_localized_reply(session.language, "appointment_change_escalated"),
                escalated=True,
                escalation_id=escalation_id,
            )

        session.pending_appointment_action = None
        session.appointment_records = None
        session.appointment_summaries = None
        await _load_patient_appointments(session, settings, db, refresh=True)
        if pending.action_type == "RESCHEDULE_APPOINTMENT":
            rescheduled_start = datetime.fromisoformat(result_body["start_time"])
            if rescheduled_start.tzinfo is None:
                rescheduled_start = rescheduled_start.replace(tzinfo=UTC)
            rescheduled_start = rescheduled_start.astimezone(
                ZoneInfo(settings.hospital_default_timezone)
            )
            return _appointment_action_response(
                session,
                intent=pending.action_type,
                patient_type=patient_type,
                reply=_localized_reply(
                    session.language,
                    "appointment_rescheduled",
                    reference=result_body["booking_reference"],
                    doctor=result_body["doctor_name"],
                    department=result_body["department_name"],
                    date=rescheduled_start.strftime("%Y-%m-%d"),
                    time=rescheduled_start.strftime("%H:%M"),
                ),
            )
        return _appointment_action_response(
            session,
            intent=pending.action_type,
            patient_type=patient_type,
            reply=_localized_reply(
                session.language,
                "appointment_cancelled",
                reference=result_body["booking_reference"],
                doctor=result_body["doctor_name"],
            ),
        )

    if not pending.appointment_id:
        active_appointments = _active_reception_appointments(appointments)
        if pending.appointment_options:
            selected = _select_appointment(text, pending.appointment_options)
            if selected is None:
                options = _format_appointment_choices(
                    pending.appointment_options,
                    settings,
                )
                return _appointment_action_response(
                    session,
                    intent=pending.action_type,
                    patient_type=patient_type,
                    reply=_localized_reply(
                        session.language,
                        "select_appointment",
                        options=options,
                        action=action_label,
                    ),
                )
            pending.appointment_id = selected.appointment_id
            pending.appointment_options = []
        elif len(active_appointments) > 1:
            pending.appointment_options = active_appointments
            return _appointment_action_response(
                session,
                intent=pending.action_type,
                patient_type=patient_type,
                reply=_localized_reply(
                    session.language,
                    "select_appointment",
                    options=_format_appointment_choices(active_appointments, settings),
                    action=action_label,
                ),
            )
        elif len(active_appointments) == 1:
            pending.appointment_id = active_appointments[0].appointment_id
        else:
            session.pending_appointment_action = None
            return _appointment_action_response(
                session,
                intent=pending.action_type,
                patient_type=patient_type,
                reply=_localized_reply(
                    session.language,
                    "no_active_appointments",
                    action=action_label,
                ),
            )

    record = next(
        (
            appointment
            for appointment in appointments
            if appointment.appointment_id == pending.appointment_id
        ),
        None,
    )
    if record is None:
        session.pending_appointment_action = None
        return _appointment_action_response(
            session,
            intent=pending.action_type,
            patient_type=patient_type,
            reply=_localized_reply(
                session.language,
                "no_active_appointments",
                action=action_label,
            ),
        )

    if pending.action_type == "CANCEL_APPOINTMENT":
        pending.awaiting_confirmation = True
        appointment_start = record.start_time
        if appointment_start.tzinfo is None:
            appointment_start = appointment_start.replace(tzinfo=UTC)
        appointment_date = appointment_start.astimezone(
            ZoneInfo(settings.hospital_default_timezone)
        ).strftime("%Y-%m-%d")
        return _appointment_action_response(
            session,
            intent=pending.action_type,
            patient_type=patient_type,
            reply=_localized_reply(
                session.language,
                "confirm_cancel",
                reference=record.booking_reference,
                doctor=record.doctor_name,
                department=record.department_name,
                date=appointment_date,
            ),
        )

    if pending.available_slots:
        slot = _select_slot(text, pending.available_slots)
        if slot is not None:
            pending.new_slot_id = slot.slot_id
            pending.idempotency_key = uuid4().hex
            pending.awaiting_confirmation = True
            return _appointment_action_response(
                session,
                intent=pending.action_type,
                patient_type=patient_type,
                reply=_localized_reply(
                    session.language,
                    "confirm_reschedule",
                    reference=record.booking_reference,
                    doctor=slot.doctor_name,
                    department=record.department_name,
                    date=slot.local_date.isoformat(),
                    time=slot.local_start_time,
                ),
            )
        if preferred_date is None or preferred_date == pending.requested_date:
            return _appointment_action_response(
                session,
                intent=pending.action_type,
                patient_type=patient_type,
                reply=_localized_reply(
                    session.language,
                    "available_reschedule_slots",
                    options=_format_slot_choices(pending.available_slots),
                ),
                availability_slots=pending.available_slots,
            )
        pending.available_slots = []

    if preferred_date is not None:
        pending.requested_date = preferred_date
    if pending.requested_date is None:
        return _appointment_action_response(
            session,
            intent=pending.action_type,
            patient_type=patient_type,
            reply=_localized_reply(
                session.language,
                "ask_reschedule_date",
                reference=record.booking_reference,
            ),
        )

    today = datetime.now(ZoneInfo(settings.hospital_default_timezone)).date()
    if not today <= pending.requested_date <= today + timedelta(days=30):
        pending.requested_date = None
        return _appointment_action_response(
            session,
            intent=pending.action_type,
            patient_type=patient_type,
            reply=_localized_reply(session.language, "bad_date"),
        )
    slots = await _available_reschedule_slots(
        session,
        pending,
        record,
        db,
    )
    if not slots:
        date_text = pending.requested_date.isoformat()
        pending.requested_date = None
        return _appointment_action_response(
            session,
            intent=pending.action_type,
            patient_type=patient_type,
            reply=_localized_reply(
                session.language,
                "no_reschedule_slots",
                date=date_text,
            ),
        )
    return _appointment_action_response(
        session,
        intent=pending.action_type,
        patient_type=patient_type,
        reply=_localized_reply(
            session.language,
            "available_reschedule_slots",
            options=_format_slot_choices(slots),
        ),
        availability_slots=slots,
    )


@router.post("/turns", response_model=ReceptionTurnResponse)
async def handle_reception_turn(
    payload: ReceptionTurnRequest,
    request: Request,
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> ReceptionTurnResponse:
    if payload.language is not None:
        try:
            normalize_base_language(payload.language)
        except ValueError as exc:
            raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", str(exc)) from exc

    if session.safety_escalated:
        return ReceptionTurnResponse(
            intent="HUMAN_HELP",
            patient_type="UNKNOWN",
            assistant_reply=_localized_reply(session.language, "escalated_wait"),
            llm_mode="RULE_BASED_FALLBACK",
            escalated=True,
            escalation_id=session.escalation_id,
            session_language=session.language,
            detected_language=session.language,
        )

    # 1. Deterministic safety check runs FIRST — independent of language detection & LLM
    human_requested = any(phrase in payload.text.casefold() for phrase in _HUMAN_REQUEST_PHRASES)
    safety_result = await _record_safety_evaluation(
        session=session,
        text=payload.text,
        settings=settings,
        db=db,
        request=request,
        signals=SafetySignals(
            caller_requested_human=human_requested,
            failed_verification_attempts=session.failed_verification_attempts,
        ),
    )
    if safety_result.requires_escalation:
        # Resolve language ONLY for choosing response wording; never alters safety decision
        lang_hint = resolve_turn_language(
            payload.text,
            current_language=session.language,  # type: ignore[arg-type]
            requested_language=payload.language if session.patient_id is None else None,
        )
        esc_call_lang = (
            normalize_call_language(payload.language)
            if (
                payload.language is not None
                and session.patient_id is None
                and normalize_base_language(payload.language) != session.language
            )
            else (
                lang_hint.detected_language
                if (lang_hint.explicit_switch or lang_hint.detected_language != session.call_language)
                else (session.call_language or lang_hint.session_language)
            )
        )
        await _persist_active_call_language(
            db,
            session=session,
            base_language=lang_hint.session_language,
            call_language=esc_call_lang,
        )
        escalation_id = await _create_escalation(
            session=session,
            result=safety_result,
            settings=settings,
            request=request,
            db=db,
        )
        return ReceptionTurnResponse(
            intent="HUMAN_HELP",
            patient_type="UNKNOWN",
            assistant_reply=_ESCALATION_REPLY_BY_LANG.get(
                session.language, _ESCALATION_REPLY_BY_LANG["en"]
            ),
            llm_mode="RULE_BASED_FALLBACK",
            escalated=True,
            escalation_id=escalation_id,
            session_language=session.language,
            detected_language=lang_hint.detected_language,
        )

    # 2. Update session language state smoothly while keeping verification/booking context intact
    lang_res = resolve_turn_language(
        payload.text,
        current_language=session.language,  # type: ignore[arg-type]
        requested_language=payload.language if session.patient_id is None else None,
    )
    requested_base = (
        normalize_base_language(payload.language)
        if payload.language is not None and session.patient_id is None
        else session.language
    )
    if requested_base != session.language and payload.language is not None:
        turn_call_lang: str = normalize_call_language(payload.language)
    elif lang_res.explicit_switch or (
        lang_res.confidence >= 0.8
        and (
            lang_res.session_language != session.language
            or lang_res.detected_language != session.call_language
        )
    ):
        turn_call_lang = lang_res.detected_language
    else:
        turn_call_lang = session.call_language or lang_res.session_language
    await _persist_active_call_language(
        db,
        session=session,
        base_language=lang_res.session_language,
        call_language=turn_call_lang,
    )

    if lang_res.explicit_switch and any(
        cue in payload.text.casefold()
        for cue in (
            "speak in",
            "switch to",
            "please",
            "hindi mein",
            "kannadadalli",
            "ಕನ್ನಡದಲ್ಲಿ",
            "हिंदी में",
        )
    ) and len(payload.text.split()) <= 5:
        return ReceptionTurnResponse(
            intent="GENERAL",
            patient_type="UNKNOWN",
            assistant_reply=_localized_reply(session.language, "switched"),
            llm_mode="RULE_BASED_FALLBACK",
            session_language=session.language,
            detected_language=lang_res.detected_language,
        )

    if lang_res.needs_clarification and session.pending_appointment_action is None:
        return ReceptionTurnResponse(
            intent="GENERAL",
            patient_type="UNKNOWN",
            assistant_reply=_localized_reply(session.language, "clarify_language"),
            llm_mode="RULE_BASED_FALLBACK",
            session_language=session.language,
            detected_language=lang_res.detected_language,
        )

    departments = await appointment_service.list_departments(
        db,
        hospital_id=session.hospital_id,
        branch_id=session.branch_id,
    )
    names = [department.name for department in departments.departments]
    classification, llm_mode = await classify_intent(
        payload.text,
        departments=names,
        settings=settings,
    )
    booking_requested = classification.intent == "BOOK_APPOINTMENT" or (
        session.intent == "BOOK_APPOINTMENT" and classification.intent == "GENERAL"
    )
    if classification.intent != "GENERAL" or session.intent is None:
        session.intent = classification.intent
    if classification.department is not None:
        session.department = classification.department
    if classification.preferred_date is not None:
        session.preferred_date = classification.preferred_date
    response_intent = "BOOK_APPOINTMENT" if booking_requested else classification.intent
    if session.pending_appointment_action is None:
        if classification.intent == "RESCHEDULE_APPOINTMENT":
            session.pending_appointment_action = PendingReceptionAppointmentAction(
                action_type="RESCHEDULE_APPOINTMENT",
                requested_date=classification.preferred_date,
            )
        elif classification.intent == "CANCEL_APPOINTMENT":
            session.pending_appointment_action = PendingReceptionAppointmentAction(
                action_type="CANCEL_APPOINTMENT",
                requested_date=classification.preferred_date,
            )
    if session.pending_appointment_action is not None:
        return await _continue_appointment_action(
            session,
            text=payload.text,
            preferred_date=classification.preferred_date,
            patient_type=classification.patient_type,
            request=request,
            settings=settings,
            db=db,
        )

    journey = (
        await db.execute(
            select(PatientJourney).where(
                PatientJourney.id == session.journey_id,
                PatientJourney.hospital_id == session.hospital_id,
            )
        )
    ).scalar_one()
    if journey.current_state == JourneyState.CALL_STARTED.value:
        await apply_journey_transition(
            db,
            hospital_id=session.hospital_id,
            journey_id=session.journey_id,
            call_id=session.call_id,
            target_state=JourneyState.INTENT_IDENTIFIED,
            actor_type=ActorType.VOICE_AGENT,
            actor_id="local-receptionist",
            reason="Patient intent classified by the local receptionist",
        )
        await db.commit()

    availability_slots = []
    if booking_requested:
        if session.patient_id is None:
            reply = _localized_reply(session.language, "need_verify")
        elif session.department is None:
            reply = _localized_reply(session.language, "ask_dept")
        elif session.preferred_date is None:
            reply = _localized_reply(session.language, "ask_date")
        else:
            now_utc = datetime.now(UTC)
            today = datetime.now(ZoneInfo(settings.hospital_default_timezone)).date()
            if not today <= session.preferred_date <= today + timedelta(days=30):
                reply = _localized_reply(session.language, "bad_date")
            else:
                department = next(
                    (
                        item
                        for item in departments.departments
                        if item.name.casefold() == session.department.casefold()
                    ),
                    None,
                )
                if department is None:
                    reply = _localized_reply(session.language, "bad_dept")
                else:
                    availability = await appointment_service.get_availability(
                        db,
                        hospital_id=session.hospital_id,
                        branch_id=session.branch_id,
                        date_from=session.preferred_date,
                        date_to=session.preferred_date,
                        department_id=department.department_id,
                    )
                    availability_slots = _filter_future_slots(availability.slots, now_utc)
                    if not availability_slots:
                        alternatives_end = min(session.preferred_date + timedelta(days=6), today + timedelta(days=30))
                        if alternatives_end > session.preferred_date:
                            alternatives = await appointment_service.get_availability(
                                db,
                                hospital_id=session.hospital_id,
                                branch_id=session.branch_id,
                                date_from=session.preferred_date + timedelta(days=1),
                                date_to=alternatives_end,
                                department_id=department.department_id,
                            )
                            availability_slots = _filter_future_slots(alternatives.slots, now_utc)[:5]
                    if availability_slots:
                        offered = "; ".join(
                            f"{slot.doctor_name} on {slot.local_date.isoformat()} at {slot.local_start_time}"
                            for slot in availability_slots[:5]
                        )
                        reply = _localized_reply(session.language, "slots_found", offered=offered)
                    else:
                        reply = _localized_reply(session.language, "no_slots", dept=department.name)
    elif classification.intent == "LIST_APPOINTMENTS":
        if session.patient_id is None:
            reply = _localized_reply(session.language, "verify_for_appts")
        else:
            if session.appointment_records is None:
                await _load_patient_appointments(session, settings, db)
            if not session.appointment_summaries:
                reply = _localized_reply(session.language, "no_appts")
            else:
                summary = "; ".join(
                    f"{item.booking_reference} with {item.doctor_name} ({item.department_name}) "
                    f"at {item.start_time.isoformat()} ({item.status.value})"
                    for item in session.appointment_summaries
                )
                reply = _localized_reply(session.language, "appts_list", summary=summary)
    elif classification.intent == "HUMAN_HELP":
        reply = _localized_reply(session.language, "human_help")
    elif classification.intent == "GREETING":
        reply = _localized_reply(session.language, "greeting")
    else:
        reply = _localized_reply(session.language, "general")

    if (
        session.appointment_summaries
        and not session.returning_patient_acknowledged
        and (booking_requested or classification.intent == "LIST_APPOINTMENTS")
    ):
        reply = (
            _localized_reply(
                session.language,
                "welcome_back",
                department=session.appointment_summaries[0].department_name,
            )
            + " "
            + reply
        )
        session.returning_patient_acknowledged = True

    return ReceptionTurnResponse(
        intent=response_intent,
        patient_type=classification.patient_type,
        department=classification.department,
        preferred_date=classification.preferred_date,
        assistant_reply=reply,
        llm_mode=llm_mode,
        availability_slots=availability_slots,
        session_language=session.language,
        detected_language=lang_res.detected_language,
    )


@router.post("/patients/lookup", response_model=PatientLookupResult)
async def lookup_patient(
    payload: PatientLookupRequest,
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> PatientLookupResult:
    require_routine_access(session)
    if session.patient_id is not None:
        raise AppError(status.HTTP_409_CONFLICT, "PATIENT_ALREADY_VERIFIED", "This session is already verified.")
    if session.lookup_attempts >= 5:
        raise AppError(status.HTTP_429_TOO_MANY_REQUESTS, "LOOKUP_LIMIT", "Start a new session or contact staff.")
    session.lookup_attempts += 1
    result = await patient_service.lookup_patient_candidate(
        db,
        hospital_id=session.hospital_id,
        payload=BackendPatientLookupRequest(
            call_id=session.call_id,
            phone_number=payload.phone_number,
            mrn=payload.mrn,
            email=payload.email,
        ),
        settings=settings,
    )
    session.candidate_ref = result.candidate_ref if result.match_found else None
    session.verification_id = None
    session.pending_otp_ids.clear()
    return PatientLookupResult(
        match_found=result.match_found,
        masked_contact_hint=result.masked_contact_hint,
        available_methods=[method.value for method in result.available_methods],
    )


@router.post("/patients/verification/start", response_model=StartVerificationResponse)
async def start_patient_verification(
    payload: StartVerificationRequest,
    request: Request,
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> StartVerificationResponse:
    require_routine_access(session)
    if session.candidate_ref is None:
        raise AppError(status.HTTP_409_CONFLICT, "LOOKUP_REQUIRED", "Find a patient record before verification.")
    if not settings.receptionist_demo_otp_enabled or settings.app_env.lower() == "production":
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "VERIFICATION_UNAVAILABLE",
            "No real OTP delivery provider is configured. Please contact hospital staff for verification.",
        )

    otp_sink = getattr(request.app.state, "otp_sink", None)
    if otp_sink is None:
        otp_sink = []
        request.app.state.otp_sink = otp_sink
    _, body = await patient_service.start_verification(
        db,
        hospital_id=session.hospital_id,
        payload=BackendStartVerificationRequest(
            call_id=session.call_id,
            candidate_ref=session.candidate_ref,
            method=VerificationMethod(payload.method),
        ),
        settings=settings,
        actor_id="local-receptionist",
        otp_sink=otp_sink,
        idempotency_key=f"web-verify-{session.session_id.hex}-{session.lookup_attempts}",
    )
    session.verification_id = UUID(body["verification_id"])
    session.pending_otp_ids.add(session.verification_id)
    return StartVerificationResponse(
        verification_id=session.verification_id,
        masked_destination=body.get("masked_destination"),
        expires_at=body["expires_at"],
        delivery_mode="LOCAL_DEMO_INBOX",
        message=(
            "Demo mode only: no SMS, WhatsApp, or email was sent. The one-time code is available "
            "in this browser's local demo inbox."
        ),
    )


@router.get(
    "/patients/verification/{verification_id}/demo-code",
    response_model=DemoVerificationCodeResponse,
)
async def get_demo_verification_code(
    verification_id: UUID,
    request: Request,
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
) -> DemoVerificationCodeResponse:
    require_routine_access(session)
    if (
        not settings.receptionist_demo_otp_enabled
        or settings.app_env.lower() == "production"
        or verification_id not in session.pending_otp_ids
    ):
        raise AppError(status.HTTP_404_NOT_FOUND, "RESOURCE_NOT_FOUND", "Demo verification code not found.")
    otp_sink = getattr(request.app.state, "otp_sink", [])
    for item in otp_sink:
        if item.get("verification_id") == str(verification_id):
            return DemoVerificationCodeResponse(
                code=item["otp_code"],
                delivery_mode="LOCAL_DEMO_INBOX",
                warning="For local demo verification only. This code was not sent to any phone or email.",
            )
    raise AppError(
        status.HTTP_404_NOT_FOUND,
        "RESOURCE_NOT_FOUND",
        "Code expired or already used. Request a new local demo code.",
    )


@router.post("/patients/verification/verify", response_model=PatientVerifiedResponse)
async def verify_patient(
    payload: VerifyPatientRequest,
    request: Request,
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> PatientVerifiedResponse:
    require_routine_access(session)
    if session.verification_id is None or session.verification_token is not None:
        raise AppError(status.HTTP_409_CONFLICT, "VERIFICATION_NOT_STARTED", "Start verification first.")
    try:
        result = await patient_service.verify_patient_challenge(
            db,
            hospital_id=session.hospital_id,
            payload=VerifyChallengeRequest(
                call_id=session.call_id,
                verification_id=session.verification_id,
                otp_code=payload.otp_code,
            ),
            settings=settings,
            actor_id="local-receptionist",
        )
    except AppError as exc:
        if exc.code in {"INVALID_OTP", "OTP_MAX_ATTEMPTS"}:
            session.failed_verification_attempts += 1
            if session.failed_verification_attempts >= 3:
                safety_result = await _record_safety_evaluation(
                    session=session,
                    text="Patient verification failed repeatedly.",
                    settings=settings,
                    db=db,
                    request=request,
                    signals=SafetySignals(
                        failed_verification_attempts=session.failed_verification_attempts
                    ),
                )
                await _create_escalation(
                    session=session,
                    result=safety_result,
                    settings=settings,
                    request=request,
                    db=db,
                    verification_failure=True,
                )
        raise

    session.patient_id = result.patient_id
    session.verification_token = result.verification_token
    session.journey_id = result.journey_id
    session.pending_otp_ids.discard(session.verification_id)
    verified_ctx = VerifiedPatientContext(
        hospital_id=session.hospital_id,
        patient_id=result.patient_id,
        call_id=session.call_id,
    )
    profile = await patient_service.get_verified_patient_profile(
        db,
        hospital_id=session.hospital_id,
        patient_id=result.patient_id,
        verified_ctx=verified_ctx,
    )
    await _apply_patient_language_preference(
        db,
        session=session,
        preferred_language=profile.preferred_language,
    )
    appointment_history = await appointment_service.list_patient_appointments(
        db,
        hospital_id=session.hospital_id,
        branch_id=session.branch_id,
        patient_id=result.patient_id,
        status_filter=None,
        verified_ctx=verified_ctx,
    )
    _cache_patient_appointments(session, appointment_history.appointments)
    return PatientVerifiedResponse(
        verified=True,
        display_name=profile.full_name,
        message="Your identity is verified. Patient information is now available for this session.",
        appointments=session.appointment_summaries or [],
    )


@router.post("/patients/register", response_model=RegisterNewPatientResponse, status_code=201)
async def register_new_patient(
    payload: RegisterNewPatientRequest,
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> RegisterNewPatientResponse:
    require_routine_access(session)
    if session.patient_id is not None:
        raise AppError(status.HTTP_409_CONFLICT, "PATIENT_ALREADY_VERIFIED", "This session is already verified.")
    if not payload.explicit_confirmation or not payload.consent_recorded:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "CONSENT_REQUIRED",
            "New patient registration requires explicit confirmation and consent.",
        )
    try:
        normalize_base_language(payload.preferred_language)
    except ValueError as exc:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", str(exc)) from exc
    _, body = await patient_service.register_patient(
        db,
        hospital_id=session.hospital_id,
        branch_id=session.branch_id,
        payload=BackendRegisterPatientRequest(
            call_id=session.call_id,
            full_name=payload.full_name,
            date_of_birth=payload.date_of_birth,
            gender=payload.gender,
            phone_number=payload.phone_number,
            email=payload.email,
            preferred_language=payload.preferred_language,
            consent_recorded=True,
        ),
        idempotency_key=f"web-register-{session.session_id.hex}",
        settings=settings,
        actor_id="local-receptionist",
    )
    patient = body["patient"]
    session.patient_id = UUID(patient["patient_id"])
    session.verification_token = body["verification_token"]
    session.journey_id = UUID(body["journey_id"])
    await _apply_patient_language_preference(
        db,
        session=session,
        preferred_language=payload.preferred_language,
    )
    return RegisterNewPatientResponse(
        registered=True,
        display_name=patient["full_name"],
        message="Registration is complete and consent was recorded. Your identity is verified for this session.",
    )


@router.get("/departments", response_model=DepartmentListResponse)
async def list_reception_departments(
    session: ReceptionSession = Depends(require_reception_session),
    db: AsyncSession = Depends(get_db_session),
) -> DepartmentListResponse:
    require_routine_access(session)
    return await appointment_service.list_departments(
        db,
        hospital_id=session.hospital_id,
        branch_id=session.branch_id,
    )


@router.get("/doctors", response_model=DoctorListResponse)
async def list_reception_doctors(
    department_id: UUID | None = Query(default=None),
    session: ReceptionSession = Depends(require_reception_session),
    db: AsyncSession = Depends(get_db_session),
) -> DoctorListResponse:
    require_routine_access(session)
    return await appointment_service.list_doctors(
        db,
        hospital_id=session.hospital_id,
        branch_id=session.branch_id,
        department_id=department_id,
        accepting_new_patients=True,
    )


@router.get("/availability", response_model=AvailabilityResponse)
async def get_reception_availability(
    date_from: date = Query(...),
    date_to: date = Query(...),
    department_id: UUID | None = Query(default=None),
    doctor_id: UUID | None = Query(default=None),
    session: ReceptionSession = Depends(require_reception_session),
    db: AsyncSession = Depends(get_db_session),
) -> AvailabilityResponse:
    require_routine_access(session)
    if date_to < date_from or date_to - date_from > timedelta(days=30):
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "VALIDATION_ERROR",
            "Select a valid availability window of 31 days or less.",
        )
    availability = await appointment_service.get_availability(
        db,
        hospital_id=session.hospital_id,
        branch_id=session.branch_id,
        date_from=date_from,
        date_to=date_to,
        department_id=department_id,
        doctor_id=doctor_id,
    )
    return availability.model_copy(update={"slots": _filter_future_slots(availability.slots)})


@router.get("/patients/appointments", response_model=AppointmentListResponse)
async def list_reception_patient_appointments(
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> AppointmentListResponse:
    verified_ctx = await _verified_context(session, settings, db)
    assert session.patient_id is not None
    return await appointment_service.list_patient_appointments(
        db,
        hospital_id=session.hospital_id,
        branch_id=session.branch_id,
        patient_id=session.patient_id,
        status_filter=None,
        verified_ctx=verified_ctx,
    )


@router.post("/appointments", response_model=BookReceptionAppointmentResponse, status_code=201)
async def book_reception_appointment(
    payload: BookReceptionAppointmentRequest,
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> BookReceptionAppointmentResponse:
    verified_ctx = await _verified_context(session, settings, db)
    assert session.patient_id is not None
    _, body = await appointment_service.book_appointment(
        db,
        hospital_id=session.hospital_id,
        branch_id=session.branch_id,
        payload=BookAppointmentRequest(
            call_id=session.call_id,
            journey_id=session.journey_id,
            patient_id=session.patient_id,
            slot_id=payload.slot_id,
            consultation_type=payload.consultation_type,
            visit_reason=payload.visit_reason,
            explicit_confirmation=payload.explicit_confirmation,
        ),
        idempotency_key=f"web-book-{session.session_id.hex}-{payload.slot_id.hex}",
        verified_ctx=verified_ctx,
        actor_id="local-receptionist",
        notification_settings=settings.model_copy(
            update={"notification_event_triggers_enabled": False}
        ),
    )
    session.appointment_summaries = None
    session.appointment_records = None

    notifications: list[LocalNotificationStatus] = []
    for template in [NotificationTemplateCode.APPOINTMENT_CONFIRMED] + (
        [NotificationTemplateCode.PREP_REMINDER] if body["preparation_required"] else []
    ):
        notification_message = "No external SMS was sent; a provider is not configured."
        try:
            _, notification_body = await notification_service.send_notification(
                db,
                hospital_id=session.hospital_id,
                payload=NotificationRequest(
                    patient_id=session.patient_id,
                    call_id=session.call_id,
                    journey_id=session.journey_id,
                    appointment_id=UUID(body["appointment_id"]),
                    trigger_event="APPOINTMENT_BOOKED",
                    channel=NotificationChannel.SMS,
                    template_code=template,
                    template_variables={
                        "booking_reference": body["booking_reference"],
                        "doctor_name": body["doctor_name"],
                        "start_time": body["start_time"],
                    },
                    language=session.language,
                ),
                idempotency_key=(
                    f"web-notify-{session.session_id.hex}-{payload.slot_id.hex}-{template.value}"
                ),
                actor_id="local-receptionist",
                settings=settings.model_copy(
                    update={"notification_max_retries": 0, "notification_event_triggers_enabled": False}
                ),
                provider=_NoExternalDeliveryProvider(),
            )
            notification_status = notification_body["status"]
        except AppError as exc:
            if exc.code not in {
                "CHANNEL_OPTED_OUT",
                "CONSENT_REQUIRED",
                "DESTINATION_UNAVAILABLE",
                "PATIENT_OPTED_OUT",
            }:
                raise
            notification_status = "FAILED"
            notification_message = exc.message
        notifications.append(
            LocalNotificationStatus(
                template_code=template.value,
                status=notification_status,
                channel="SMS",
                message=notification_message if notification_status == "FAILED" else "Message sent.",
            )
        )

    return BookReceptionAppointmentResponse(
        appointment_id=UUID(body["appointment_id"]),
        booking_reference=body["booking_reference"],
        doctor_name=body["doctor_name"],
        department_name=body["department_name"],
        start_time=body["start_time"],
        status=body["status"],
        preparation_instructions=body["preparation_instructions"],
        notifications=notifications,
    )


@router.post("/assistance", response_model=HumanAssistanceResponse, status_code=201)
async def request_human_assistance(
    request: Request,
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db_session),
) -> HumanAssistanceResponse:
    if session.escalation_id is not None:
        return HumanAssistanceResponse(
            escalated=True,
            escalation_id=session.escalation_id,
            status="OPEN",
            message="An escalation request is already recorded. This does not connect your call to staff.",
        )
    result = await _record_safety_evaluation(
        session=session,
        text="Patient requested hospital staff.",
        settings=settings,
        db=db,
        request=request,
        signals=SafetySignals(caller_requested_human=True),
    )
    escalation_id = await _create_escalation(
        session=session,
        result=result,
        settings=settings,
        request=request,
        db=db,
    )
    return HumanAssistanceResponse(
        escalated=True,
        escalation_id=escalation_id,
        status="OPEN",
        message="Your request has been recorded for staff review. This does not connect your call to staff.",
    )


@router.post("/speech/transcribe", response_model=SpeechTranscriptionResponse)
async def transcribe_speech(
    audio: UploadFile = File(...),
    language: str | None = Query(default=None),
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
) -> SpeechTranscriptionResponse:
    try:
        file_extension = validate_audio_extension(audio.content_type)
    except ValueError as exc:
        raise AppError(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "UNSUPPORTED_AUDIO", str(exc)) from exc

    hint = language if language is not None else session.language
    try:
        validated_hint = normalize_stt_language_hint(hint)
    except ValueError as exc:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", str(exc)) from exc

    audio_bytes = await audio.read(_MAX_AUDIO_BYTES + 1)
    if not audio_bytes or len(audio_bytes) > _MAX_AUDIO_BYTES:
        raise AppError(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "AUDIO_SIZE_INVALID",
            "Audio must be non-empty and no larger than 12 MB.",
        )
    try:
        text, detected_language = await run_in_threadpool(
            transcribe_local_audio,
            audio_bytes,
            language=validated_hint,
            settings=settings,
            file_extension=file_extension,
        )
    except ValueError as exc:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", str(exc)) from exc
    except (ImportError, OSError, RuntimeError) as exc:
        logger.info("local_stt_unavailable", extra={"extra_fields": {"reason": type(exc).__name__}})
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "STT_UNAVAILABLE",
            "Local speech recognition is unavailable. You can continue by typing.",
        ) from exc
    return SpeechTranscriptionResponse(text=text, language=detected_language, provider="faster-whisper")


@router.post("/speech/synthesize")
async def synthesize_speech(
    payload: SpeechSynthesisRequest,
    session: ReceptionSession = Depends(require_reception_session),
    settings: Settings = Depends(get_settings),
) -> Response:
    try:
        call_lang = normalize_call_language(payload.language or session.call_language)
    except ValueError as exc:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "VALIDATION_ERROR", str(exc)) from exc

    try:
        audio_bytes, _voice_used = await synthesize_speech_async(
            payload.text,
            language=call_lang,
            settings=settings,
            local_synthesizer=synthesize_local_speech,
        )
    except UnsupportedTTSLanguageError as exc:
        logger.info(
            "tts_language_unavailable",
            extra={"extra_fields": {"language": call_lang, "reason": type(exc).__name__}},
        )
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "TTS_LANGUAGE_UNAVAILABLE",
            str(exc),
        ) from exc
    except (ImportError, OSError, RuntimeError) as exc:
        logger.info("local_tts_unavailable", extra={"extra_fields": {"reason": type(exc).__name__}})
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "TTS_UNAVAILABLE",
            "Speech output is unavailable. The written response is still available.",
        ) from exc
    return Response(content=audio_bytes, media_type="audio/wav")


@router.post("/sessions/end")
async def end_reception_session(
    request: Request,
    session: ReceptionSession = Depends(require_reception_session),
    db: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    await call_service.end_call_session(
        db,
        hospital_id=session.hospital_id,
        call_id=session.call_id,
        payload=EndCallRequest(
            end_reason=EndCallReason.COMPLETED,
            summary_note=(
                f"Local browser receptionist session ended; escalation {session.escalation_id} is open."
                if session.safety_escalated
                else "Local browser receptionist session ended."
            ),
        ),
        actor_id="local-receptionist",
    )
    session.ended_at = datetime.now(UTC)
    _session_registry(request).pop(session.session_id, None)
    return {"status": "ended"}
