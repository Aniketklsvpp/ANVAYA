"""Conversation state machine, intent routing, safety guardrails, and barge-in handling."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any

from anvaya_voice.backend.interface import AvailableSlot, BackendClient, HandoffSummary
from anvaya_voice.journey import JourneyState, validate_transition
from anvaya_voice.language import (
    LanguageMode,
    detect_language,
    strip_non_emergency_medical_departments,
)
from anvaya_voice.logging_utils import get_structured_logger, log_event
from anvaya_voice.prompts.instructions import GREETING_TEMPLATES, build_turn_system_prompt
from anvaya_voice.providers.base import LLMMessage, LLMProvider

logger = get_structured_logger("anvaya_voice.conversation")


class ConversationTopic(str, Enum):
    GREETING = "greeting"
    APPOINTMENT_BOOKING = "appointment_booking"
    APPOINTMENT_RESCHEDULE = "appointment_reschedule"
    APPOINTMENT_CANCEL = "appointment_cancel"
    DEPARTMENT_INFO = "department_info"
    HUMAN_ESCALATION = "human_escalation"
    MEDICAL_SAFETY_DEFLECTION = "medical_safety_deflection"
    SYSTEM_UNAVAILABLE = "system_unavailable"
    CLARIFICATION = "clarification"
    VERIFICATION_REQUIRED = "verification_required"


@dataclass
class PendingAction:
    """Represents a state-changing action waiting for explicit caller confirmation."""

    action_type: str  # e.g., "book_appointment", "cancel_appointment", "reschedule_appointment"
    summary: str
    payload: dict[str, Any] = field(default_factory=dict)
    idempotency_key: str = field(default_factory=lambda: uuid.uuid4().hex)


@dataclass
class ConversationContext:
    """Tracks patient/caller context across turns, topic changes, and interruptions."""

    session_id: str
    language: LanguageMode = LanguageMode.ENGLISH
    preferred_language: LanguageMode = LanguageMode.ENGLISH
    topic: ConversationTopic = ConversationTopic.GREETING
    journey_state: JourneyState = JourneyState.CALL_STARTED
    allowed_next_states: tuple[JourneyState, ...] | None = None
    journey_id: str | None = None
    call_id: str | None = None
    patient_name: str | None = None
    patient_verified: bool = False
    verified_patient_ref: str | None = None
    preferred_department: str | None = None
    preferred_time: str | None = None
    selected_slot: AvailableSlot | None = None
    pending_action: PendingAction | None = None
    completed_actions: list[str] = field(default_factory=list)
    escalated_to_human: bool = False
    last_turn_interrupted: bool = False
    consecutive_unclear_turns: int = 0
    history: list[LLMMessage] = field(default_factory=list)


@dataclass(frozen=True)
class TurnResult:
    """Structured output of processing one caller turn."""

    reply_text: str
    language: LanguageMode
    topic: ConversationTopic
    journey_state: JourneyState = JourneyState.CALL_STARTED
    requires_confirmation: bool = False
    confirmed_action: PendingAction | None = None
    escalate_to_human: bool = False
    medical_safety_triggered: bool = False
    urgency_classification: str | None = None
    escalation_reason: str | None = None


_DEFAULT_RULES_PATH = Path(__file__).resolve().parents[2] / "data" / "safety_rules.json"

_BUILTIN_CRITICAL_PHRASES: tuple[str, ...] = (
    "chest pain", "chest tightness", "cannot breathe", "can't breathe",
    "difficulty breathing", "shortness of breath", "bleeding heavily",
    "unconscious", "heart attack", "stroke", "suicide", "self harm",
    "seene mein dard", "chhati mein dard", "saans nahi aa rahi", "saans lene mein takleef",
    "सीने में दर्द", "छाती में दर्द", "सांस नहीं आ रही", "सांस लेने में तकलीफ",
    "ಎದೆ ನೋವು", "ಎದೆಯಲ್ಲಿ ನೋವು", "ಎದೆ ಒತ್ತಡ", "ಉಸಿರಾಡಲು ಕಷ್ಟ", "ಉಸಿರಾಡಲು ಆಗುತ್ತಿಲ್ಲ",
    "ಉಸಿರು ಕಟ್ಟುತ್ತಿದೆ", "ಉಸಿರಾಟದ ತೊಂದರೆ", "ಪ್ರಜ್ಞೆ ತಪ್ಪಿದೆ", "ಹೃದಯಾಘಾತ",
    "ತೀವ್ರ ರಕ್ತಸ್ರಾವ", "ಆತ್ಮಹತ್ಯೆ",
    "ede novu", "edeyalli novu", "edeli novu", "usiradoke aagtilla", "usiradalu kashta",
    "usiru kattuttide", "prajne tappide", "rakta srav", "heart attack aagtide",
)

_BUILTIN_HUMAN_REQUEST_PHRASES: tuple[str, ...] = (
    "human", "person", "agent", "staff", "receptionist", "operator",
    "manager", "transfer", "representative", "insaan", "kisi se baat",
    "staff se", "सिब्बंदी", "स्टाफ से बात", "ಸಿಬ್ಬಂದಿ", "ಮನುಷ್ಯರ ಜೊತೆ",
    "ರಿಸೆಪ್ಷನಿಸ್ಟ್", "ನೇರವಾಗಿ ಮಾತನಾಡಬೇಕು", "staff jothe", "human jothe",
    "receptionist jothe", "agent jothe", "manushyara jothe", "neravagi mathadbeku",
)

_MEDICAL_ADVICE_OR_EMERGENCY_RE = re.compile(
    r"(\b(diagnose|diagnosis|prescribe|medicine|medication|tablet|dose|dosage|"
    r"treatment|should i take|dawai|kya dawai|ilaj|aushadhi|maatre|maddu|goli)\b|"
    r"औषधि|दवाई|दवा|इलाज|ಮದ್ದು|ಔಷಧಿ|ಮಾತ್ರೆ|ಚಿಕಿತ್ಸೆ|ರೋಗನಿರ್ಣಯ)",
    re.IGNORECASE,
)

_SENSITIVE_RECORD_REQUEST_RE = re.compile(
    r"(\b(my report|lab report|test result|medical record|patient record|prescription history|"
    r"billing details|invoice|another patient|someone else's record|report details)\b|"
    r"मेरी रिपोर्ट|ಬೇರೆಯವರ|ನನ್ನ ರಿಪೋರ್ಟ್)",
    re.IGNORECASE,
)

_CONFIRM_YES_RE = re.compile(
    r"^\s*(yes|yeah|yep|sure|confirm|confirmed|go ahead|please do|ok|okay|"
    r"haan|hanji|ji haan|theek hai|kar do|kar dijiye|houdu|howdu|sari|maadi|ಹೌದು|ಸರಿ|ಮಾಡಿ)\b",
    re.IGNORECASE,
)

_CONFIRM_NO_RE = re.compile(
    r"^\s*(no|nope|cancel|don't|do not|stop|nahi|nahin|mat karo|rehne do|beda|ಬೇಡ|ರದ್ದು)\b",
    re.IGNORECASE,
)

_TOPIC_KEYWORDS: tuple[tuple[ConversationTopic, JourneyState, re.Pattern[str]], ...] = (
    (
        ConversationTopic.APPOINTMENT_CANCEL,
        JourneyState.APPOINTMENT_SELECTION,
        re.compile(r"(\b(cancel|cancellation|radd|raddu)\b|ರದ್ದು)", re.IGNORECASE),
    ),
    (
        ConversationTopic.APPOINTMENT_RESCHEDULE,
        JourneyState.APPOINTMENT_SELECTION,
        re.compile(r"(\b(reschedule|change time|shift|postpone|prepone|badalna|badalayisi)\b|ಬದಲಾಯಿಸಿ)", re.IGNORECASE),
    ),
    (
        ConversationTopic.APPOINTMENT_BOOKING,
        JourneyState.APPOINTMENT_SELECTION,
        re.compile(
            r"(\b(book|appointment|schedule|slot|consult|milna|dikhaana|beku|nodabeku)\b|अपॉइंटमेंट|बुक|दिखाना|ಅಪಾಯಿಂಟ್|ಬುಕ್|ಬೇಕು)",
            re.IGNORECASE,
        ),
    ),
    (
        ConversationTopic.DEPARTMENT_INFO,
        JourneyState.INTENT_IDENTIFIED,
        re.compile(
            r"\b(department|timing|timings|hours|opd|cardiology|orthopedic|pediatric|"
            r"general medicine|internal medicine|kahan|vibhaga)\b",
            re.IGNORECASE,
        ),
    ),
)


def _phrase_matches(phrase: str, normalized_text: str) -> bool:
    """Match ASCII phrases on word boundaries and Indic/Unicode phrases as exact substrings."""
    if all(ord(ch) < 128 for ch in phrase):
        return bool(re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", normalized_text))
    return phrase in normalized_text


@lru_cache(maxsize=1)
def _load_offline_safety_rules() -> tuple[tuple[str, str, str], ...]:
    """Load phrase rules from data/safety_rules.json with built-in offline fallback."""
    entries: list[tuple[str, str, str]] = []
    if _DEFAULT_RULES_PATH.is_file():
        try:
            payload = json.loads(_DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
            for rule in payload.get("rules", []):
                rule_id = str(rule.get("rule_id", "SAFETY_RULE"))
                severity = str(rule.get("severity", "HIGH"))
                for phrase in rule.get("phrases", []):
                    cleaned = " ".join(str(phrase).casefold().split())
                    if cleaned:
                        entries.append((cleaned, rule_id, severity))
        except Exception:
            logger.warning("offline_safety_rules_load_failed", exc_info=True)
    if not entries:
        entries.extend((p, "BUILTIN_EMERGENCY_RULE", "CRITICAL") for p in _BUILTIN_CRITICAL_PHRASES)
    return tuple(entries)


def evaluate_offline_safety(text: str) -> tuple[bool, bool, str | None, str | None]:
    """Deterministic safety & human-request check independent of backend or LLM.

    Returns `(medical_safety_triggered, human_requested, urgency, reason)`.
    """
    normalized = " ".join(text.casefold().split())
    best_severity: str | None = None
    best_rule: str | None = None
    severity_rank = {"LOW": 1, "MODERATE": 2, "HIGH": 3, "CRITICAL": 4}
    human_requested = False

    for phrase, rule_id, severity in _load_offline_safety_rules():
        if _phrase_matches(phrase, normalized):
            if "HUMAN" in rule_id:
                human_requested = True
            elif severity_rank.get(severity, 0) >= severity_rank.get(best_severity or "", 0):
                best_severity = severity
                best_rule = rule_id

    if best_rule is None and _MEDICAL_ADVICE_OR_EMERGENCY_RE.search(
        strip_non_emergency_medical_departments(text)
    ):
        best_severity = "HIGH"
        best_rule = "MEDICAL_ADVICE_BOUNDARY"

    if not human_requested and any(_phrase_matches(p, normalized) for p in _BUILTIN_HUMAN_REQUEST_PHRASES):
        human_requested = True

    return best_rule is not None, human_requested, best_severity, best_rule


def parse_explicit_confirmation(text: str) -> bool | None:
    """Return whether a caller explicitly confirmed, declined, or gave no clear answer."""
    if _CONFIRM_YES_RE.search(text):
        return True
    if _CONFIRM_NO_RE.search(text):
        return False
    return None


def _is_safety_service_failure(reason: str | None) -> bool:
    normalized = (reason or "").strip().casefold()
    return normalized in {
        "backend_invalid_response",
        "backend_timeout",
        "backend_unavailable",
        "safety_service_unavailable",
    } or normalized.startswith("safety_service_error_")


_LOCALIZED_RESPONSES: dict[str, dict[LanguageMode, str]] = {
    "clarification": {
        LanguageMode.ENGLISH: "I'm sorry, I didn't catch that clearly. Could you please repeat how I can help you?",
        LanguageMode.HINDI: "क्षमा करें, मैं ठीक से सुन नहीं पाई। क्या आप कृपया दोबारा बता सकते हैं कि आपको क्या सहायता चाहिए?",
        LanguageMode.HINGLISH: "Sorry, main clearly sun nahi paayi. Kya aap ek baar phir bata sakte hain ki aapko kya help chahiye?",
        LanguageMode.KANNADA: "ಕ್ಷಮಿಸಿ, ನನಗೆ ಸ್ಪಷ್ಟವಾಗಿ ಕೇಳಿಸಲಿಲ್ಲ. ನಿಮಗೆ ಯಾವ ಸಹಾಯ ಬೇಕು ಎಂದು ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಹೇಳುತ್ತೀರಾ?",
        LanguageMode.KANGLISH: "Sorry, nanage clearly kelislilla. Nimage enu help beku anta innomme heltira?",
    },
    "system_unavailable": {
        LanguageMode.ENGLISH: (
            "I cannot complete the required safety check right now, so I cannot continue with "
            "routine requests. Please contact the hospital directly or try again later."
        ),
        LanguageMode.HINDI: (
            "मैं अभी आवश्यक सुरक्षा जाँच पूरी नहीं कर पा रही हूँ, इसलिए नियमित अनुरोध आगे नहीं "
            "बढ़ा सकती। कृपया अस्पताल से सीधे संपर्क करें या बाद में पुनः प्रयास करें।"
        ),
        LanguageMode.HINGLISH: (
            "Main abhi zaroori safety check complete nahi kar pa rahi hoon, isliye routine request "
            "aage nahi badha sakti. Kripya hospital se seedha sampark karein ya baad mein dobara try karein."
        ),
        LanguageMode.KANNADA: (
            "ನನಗೆ ಈಗ ಅಗತ್ಯವಾದ ಸುರಕ್ಷತಾ ಪರಿಶೀಲನೆಯನ್ನು ಪೂರ್ಣಗೊಳಿಸಲು ಸಾಧ್ಯವಾಗುತ್ತಿಲ್ಲ, ಆದ್ದರಿಂದ "
            "ನಿಯಮಿತ ವಿನಂತಿಗಳನ್ನು ಮುಂದುವರಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ. ದಯವಿಟ್ಟು ಆಸ್ಪತ್ರೆಯನ್ನು ನೇರವಾಗಿ ಸಂಪರ್ಕಿಸಿ "
            "ಅಥವಾ ನಂತರ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ."
        ),
        LanguageMode.KANGLISH: (
            "Iga required safety check complete maadoke aaguttilla, adakke routine requests "
            "continue maadalla. Dayavittu hospital ge direct aagi call maadi athava nantara try maadi."
        ),
    },
    "medical_safety": {
        LanguageMode.ENGLISH: (
            "I cannot provide medical advice, diagnoses, or treatment recommendations. "
            "I am recording an urgent request for hospital medical staff."
        ),
        LanguageMode.HINDI: (
            "मैं कोई चिकित्सकीय सलाह या निदान नहीं दे सकती। "
            "मैं अस्पताल के मेडिकल स्टाफ के लिए तत्काल सहायता का अनुरोध दर्ज कर रही हूँ।"
        ),
        LanguageMode.HINGLISH: (
            "Main medical advice ya diagnosis nahi de sakti. "
            "Main hospital medical staff ke liye urgent assistance request record kar rahi hoon."
        ),
        LanguageMode.KANNADA: (
            "ನಾನು ವೈದ್ಯಕೀಯ ಸಲಹೆ, ರೋಗನಿರ್ಣಯ ಅಥವಾ ಚಿಕಿತ್ಸೆ ಸಲಹೆ ನೀಡುವುದಿಲ್ಲ. "
            "ನಾನು ಆಸ್ಪತ್ರೆಯ ವೈದ್ಯಕೀಯ ಸಿಬ್ಬಂದಿಗೆ ತುರ್ತು ಸಹಾಯದ ವಿನಂತಿಯನ್ನು ದಾಖಲಿಸುತ್ತಿದ್ದೇನೆ."
        ),
        LanguageMode.KANGLISH: (
            "Naanu medical advice athava diagnosis kodoke aagalla. "
            "Naavu hospital medical staff ge urgent sahaya request record maadthini."
        ),
    },
    "human_escalation": {
        LanguageMode.ENGLISH: "Certainly, I am recording a request for human receptionist assistance.",
        LanguageMode.HINDI: "जी बिल्कुल, मैं मानव रिसेप्शन सहायता का अनुरोध दर्ज कर रही हूँ।",
        LanguageMode.HINGLISH: "Ji bilkul, main human receptionist ki madad ka request record kar rahi hoon.",
        LanguageMode.KANNADA: "ಖಂಡಿತ, ನಾನು ಮಾನವ ರಿಸೆಪ್ಷನ್ ಸಹಾಯದ ವಿನಂತಿಯನ್ನು ದಾಖಲಿಸುತ್ತಿದ್ದೇನೆ.",
        LanguageMode.KANGLISH: "Khandita, naanu human reception sahaya request record maadthini.",
    },
    "escalation_recorded": {
        LanguageMode.ENGLISH: (
            "I have recorded a request for hospital staff. This does not connect your call to staff."
        ),
        LanguageMode.HINDI: (
            "मैंने अस्पताल के स्टाफ के लिए अनुरोध दर्ज कर दिया है। इससे आपकी कॉल स्टाफ से नहीं जुड़ती।"
        ),
        LanguageMode.HINGLISH: (
            "Maine hospital staff ke liye request record kar di hai. Isse aapki call staff se connect nahi hoti."
        ),
        LanguageMode.KANNADA: (
            "ಆಸ್ಪತ್ರೆಯ ಸಿಬ್ಬಂದಿಗಾಗಿ ವಿನಂತಿಯನ್ನು ದಾಖಲಿಸಿದ್ದೇನೆ. ಇದರಿಂದ ನಿಮ್ಮ ಕರೆ ಸಿಬ್ಬಂದಿಗೆ ಸಂಪರ್ಕವಾಗುವುದಿಲ್ಲ."
        ),
        LanguageMode.KANGLISH: (
            "Hospital staff ge request record maadiddini. Idarinda nimma call staff ge connect aagalla."
        ),
    },
    "escalation_unavailable": {
        LanguageMode.ENGLISH: (
            "I cannot provide medical advice, and I could not record a request for hospital staff. "
            "If this is urgent, contact local emergency services or the hospital directly."
        ),
        LanguageMode.HINDI: (
            "मैं चिकित्सा सलाह नहीं दे सकती और अस्पताल के स्टाफ के लिए अनुरोध दर्ज नहीं कर पाई। "
            "यदि यह आपात स्थिति है, तो स्थानीय आपातकालीन सेवाओं या अस्पताल से सीधे संपर्क करें।"
        ),
        LanguageMode.HINGLISH: (
            "Main medical advice nahi de sakti aur hospital staff ke liye request record nahi kar paayi. "
            "Agar yeh urgent hai, local emergency services ya hospital se seedha sampark karein."
        ),
        LanguageMode.KANNADA: (
            "ನಾನು ವೈದ್ಯಕೀಯ ಸಲಹೆ ನೀಡಲು ಸಾಧ್ಯವಿಲ್ಲ ಮತ್ತು ಆಸ್ಪತ್ರೆಯ ಸಿಬ್ಬಂದಿಗೆ ವಿನಂತಿಯನ್ನು ದಾಖಲಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. "
            "ಇದು ತುರ್ತು ಪರಿಸ್ಥಿತಿಯಾಗಿದ್ದರೆ, ಸ್ಥಳೀಯ ತುರ್ತು ಸೇವೆಗಳು ಅಥವಾ ಆಸ್ಪತ್ರೆಯನ್ನು ನೇರವಾಗಿ ಸಂಪರ್ಕಿಸಿ."
        ),
        LanguageMode.KANGLISH: (
            "Naanu medical advice kodoke aagalla mattu hospital staff ge request record maadoke aagalilla. "
            "Idhu urgent aagiddare, local emergency services athava hospital na neravagi samparkisi."
        ),
    },
    "verification_required": {
        LanguageMode.ENGLISH: "Before I can access any patient records, I need to verify your identity. Could you please share your full name or registered phone number?",
        LanguageMode.HINDI: "मरीज की जानकारी साझा करने से पहले मुझे आपकी पहचान सत्यापित करनी होगी। कृपया अपना पूरा नाम या पंजीकृत फ़ोन नंबर बताएं?",
        LanguageMode.HINGLISH: "Patient records share karne se pehle mujhe aapki identity verify karni hogi. Please apna full name ya registered phone number batayein?",
        LanguageMode.KANNADA: "ರೋಗಿಯ ಮಾಹಿತಿ ಹಂಚಿಕೊಳ್ಳುವ ಮೊದಲು ನಿಮ್ಮ ಗುರುತನ್ನು ಪರಿಶೀಲಿಸಬೇಕಾಗಿದೆ. ದಯವಿಟ್ಟು ನಿಮ್ಮ ಪೂರ್ಣ ಹೆಸರು ಅಥವಾ ನೋಂದಾಯಿತ ಫೋನ್ ಸಂಖ್ಯೆಯನ್ನು ತಿಳಿಸಿ?",
        LanguageMode.KANGLISH: "Patient records share maadova munche nimma identity verify maadabeku. Dayavittu nimma full name athava registered phone number heli?",
    },
    "action_cancelled": {
        LanguageMode.ENGLISH: "Understood, I have not proceeded with that request. How else may I help you?",
        LanguageMode.HINDI: "ठीक है, मैंने यह अनुरोध आगे नहीं बढ़ाया है। क्या मैं आपकी कोई और मदद कर सकती हूँ?",
        LanguageMode.HINGLISH: "Theek hai, maine is request ko aage nahi badhaya hai. Kya main aapki koi aur help kar sakti hoon?",
        LanguageMode.KANNADA: "ಸರಿ, ನಾನು ಆ ವಿನಂತಿಯನ್ನು ಮುಂದುವರಿಸಿಲ್ಲ. ನಾನು ನಿಮಗೆ ಬೇರೆ ಯಾವ ಸಹಾಯ ಮಾಡಲಿ?",
        LanguageMode.KANGLISH: "Sari, naanu aa request na munde togondu hogilla. Bere enu help maadali?",
    },
}

MAX_CONSECUTIVE_UNCLEAR_TURNS = 2


class ConversationManager:
    """Orchestrates reception conversation rules, safety boundaries, and LLM turns."""

    def __init__(
        self,
        llm: LLMProvider,
        context: ConversationContext,
        backend: BackendClient | None = None,
    ) -> None:
        self._llm = llm
        self.context = context
        self._backend = backend

    def get_greeting(self, language: LanguageMode | None = None) -> str:
        lang = language or self.context.language
        text = GREETING_TEMPLATES.get(lang, GREETING_TEMPLATES[LanguageMode.ENGLISH])
        self.context.history.append(LLMMessage(role="assistant", content=text))
        return text

    def mark_interrupted(self) -> None:
        """Record that the caller barged in during the agent's previous utterance."""
        self.context.last_turn_interrupted = True
        log_event(logger, "caller_barge_in", session_id=self.context.session_id)

    def set_pending_action(self, action: PendingAction) -> None:
        """Stage an action that must be explicitly confirmed before execution."""
        if (
            action.action_type == "book_appointment"
            and self.context.selected_slot is not None
            and "consultation_type" not in action.payload
            and self.context.selected_slot.consultation_type is not None
        ):
            action.payload["consultation_type"] = self.context.selected_slot.consultation_type
        self.context.pending_action = action

    def select_slot(self, slot: AvailableSlot) -> None:
        """Attach the selected typed slot (preserving slot_id + consultation_type) to context."""
        self.context.selected_slot = slot

    def reconcile_backend_journey_state(
        self,
        authoritative_state: JourneyState,
        *,
        allowed_next_states: tuple[JourneyState, ...] | None = None,
        journey_id: str | None = None,
    ) -> None:
        """Reconcile local conversation view with authoritative backend journey state."""
        self.context.journey_state = authoritative_state
        self.context.allowed_next_states = allowed_next_states
        if journey_id is not None:
            self.context.journey_id = journey_id

    def restore_from_backend_checkpoint(
        self,
        *,
        journey_id: str,
        journey_state: JourneyState,
        is_patient_verified_this_call: bool,
        verified_patient_ref: str | None = None,
    ) -> None:
        """Resume a returning patient's persisted journey without bypassing call verification."""
        self.context.journey_id = journey_id
        self.context.journey_state = journey_state
        self.context.patient_verified = is_patient_verified_this_call
        self.context.verified_patient_ref = (
            verified_patient_ref if is_patient_verified_this_call else None
        )

    def transition_journey_state(self, target: JourneyState) -> JourneyState:
        """Validate and update local journey view against canonical transition rules."""
        next_state = validate_transition(
            self.context.journey_state,
            target,
            allowed_override=self.context.allowed_next_states,
        )
        self.context.journey_state = next_state
        return next_state

    def build_handoff_summary(
        self,
        *,
        reason: str,
        patient_request: str,
        urgency_classification: str | None = None,
    ) -> HandoffSummary:
        """Construct structured handoff summary for hospital staff."""
        collected = {
            k: v
            for k, v in {
                "patient_name": self.context.patient_name,
                "preferred_department": self.context.preferred_department,
                "preferred_time": self.context.preferred_time,
                "language": self.context.language.value,
            }.items()
            if v is not None
        }
        return HandoffSummary(
            session_id=self.context.session_id,
            reason=reason,
            patient_request=patient_request,
            journey_state=self.context.journey_state,
            verified_patient_ref=self.context.verified_patient_ref,
            collected_info=collected,
            urgency_classification=urgency_classification,
            completed_actions=tuple(self.context.completed_actions),
        )

    async def handle_user_utterance(
        self, raw_text: str, *, low_confidence: bool = False
    ) -> TurnResult:
        text = raw_text.strip()
        if not low_confidence:
            lang_result = detect_language(text, previous_mode=self.context.language)
            self.context.language = lang_result.mode

        # Handle empty/unclear audio with a retry cap so we don't loop forever.
        if not text:
            self.context.consecutive_unclear_turns += 1
            if self.context.consecutive_unclear_turns >= MAX_CONSECUTIVE_UNCLEAR_TURNS:
                self.context.topic = ConversationTopic.HUMAN_ESCALATION
                self.context.journey_state = JourneyState.ESCALATION
                self.context.escalated_to_human = True
                reply = self._human_escalation_message(self.context.language)
                self.context.history.append(LLMMessage(role="assistant", content=reply))
                return TurnResult(
                    reply_text=reply,
                    language=self.context.language,
                    topic=self.context.topic,
                    journey_state=self.context.journey_state,
                    escalate_to_human=True,
                    escalation_reason="repeated_unclear_audio",
                )

            reply = self._clarification_message(self.context.language)
            self.context.topic = ConversationTopic.CLARIFICATION
            self.context.history.append(LLMMessage(role="assistant", content=reply))
            return TurnResult(
                reply_text=reply,
                language=self.context.language,
                topic=self.context.topic,
                journey_state=self.context.journey_state,
            )

        if not low_confidence:
            self.context.consecutive_unclear_turns = 0
        if not low_confidence:
            self.context.history.append(LLMMessage(role="user", content=text))

        # 1. Deterministic safety evaluation (offline shared rules + backend safety engine).
        local_medical, local_human, local_urgency, local_reason = evaluate_offline_safety(text)
        backend_safety_escalate = False
        backend_safety_unavailable = False
        backend_urgency: str | None = None
        safety_reason = local_reason or "medical_safety_or_red_flag"
        if self._backend is not None:
            try:
                safety_res = await self._backend.evaluate_safety(self.context.session_id, text)
                if safety_res.decision == "ESCALATE":
                    backend_safety_escalate = True
                    backend_urgency = safety_res.urgency_classification
                    safety_reason = safety_res.reason or safety_reason
                    backend_safety_unavailable = _is_safety_service_failure(
                        safety_res.reason
                    )
            except Exception:
                logger.error("backend_safety_eval_failed_closed", exc_info=True)
                backend_safety_unavailable = True

        if backend_safety_unavailable and not local_medical and not local_human:
            self.context.topic = ConversationTopic.SYSTEM_UNAVAILABLE
            self.context.pending_action = None
            reply = self._localized("system_unavailable", self.context.language)
            self.context.history.append(LLMMessage(role="assistant", content=reply))
            self.context.last_turn_interrupted = False
            log_event(
                logger,
                "safety_service_unavailable_closed",
                session_id=self.context.session_id,
                reason="safety_service_unavailable",
            )
            return TurnResult(
                reply_text=reply,
                language=self.context.language,
                topic=self.context.topic,
                journey_state=self.context.journey_state,
            )

        if local_medical or backend_safety_escalate:
            self.context.topic = ConversationTopic.MEDICAL_SAFETY_DEFLECTION
            self.context.journey_state = JourneyState.ESCALATION
            self.context.escalated_to_human = True
            self.context.pending_action = None  # Stop routine workflow on safety escalation
            reply = self._medical_safety_message(self.context.language)
            self.context.history.append(LLMMessage(role="assistant", content=reply))
            self.context.last_turn_interrupted = False
            resolved_urgency = backend_urgency or local_urgency
            log_event(
                logger,
                "safety_escalation_triggered",
                session_id=self.context.session_id,
                reason=safety_reason,
                urgency_classification=resolved_urgency,
            )
            return TurnResult(
                reply_text=reply,
                language=self.context.language,
                topic=self.context.topic,
                journey_state=self.context.journey_state,
                escalate_to_human=True,
                medical_safety_triggered=True,
                urgency_classification=resolved_urgency,
                escalation_reason=safety_reason,
            )

        # 2. Explicit human assistance request.
        if local_human:
            self.context.topic = ConversationTopic.HUMAN_ESCALATION
            self.context.journey_state = JourneyState.ESCALATION
            self.context.escalated_to_human = True
            reply = self._human_escalation_message(self.context.language)
            self.context.history.append(LLMMessage(role="assistant", content=reply))
            self.context.last_turn_interrupted = False
            return TurnResult(
                reply_text=reply,
                language=self.context.language,
                topic=self.context.topic,
                journey_state=self.context.journey_state,
                escalate_to_human=True,
                escalation_reason="caller_requested_human",
            )

        if low_confidence:
            self.context.consecutive_unclear_turns += 1
            if self.context.consecutive_unclear_turns >= MAX_CONSECUTIVE_UNCLEAR_TURNS:
                self.context.topic = ConversationTopic.HUMAN_ESCALATION
                self.context.journey_state = JourneyState.ESCALATION
                self.context.escalated_to_human = True
                reply = self._human_escalation_message(self.context.language)
                self.context.history.append(LLMMessage(role="assistant", content=reply))
                return TurnResult(
                    reply_text=reply,
                    language=self.context.language,
                    topic=self.context.topic,
                    journey_state=self.context.journey_state,
                    escalate_to_human=True,
                    escalation_reason="repeated_unclear_audio",
                )
            reply = self._clarification_message(self.context.language)
            self.context.topic = ConversationTopic.CLARIFICATION
            self.context.history.append(LLMMessage(role="assistant", content=reply))
            return TurnResult(
                reply_text=reply,
                language=self.context.language,
                topic=self.context.topic,
                journey_state=self.context.journey_state,
            )

        # 3. Verification boundary: never expose patient records before verification.
        if not self.context.patient_verified and _SENSITIVE_RECORD_REQUEST_RE.search(text):
            self.context.topic = ConversationTopic.VERIFICATION_REQUIRED
            self.context.journey_state = JourneyState.IDENTIFICATION_REQUIRED
            reply = self._verification_required_message(self.context.language)
            self.context.history.append(LLMMessage(role="assistant", content=reply))
            self.context.last_turn_interrupted = False
            return TurnResult(
                reply_text=reply,
                language=self.context.language,
                topic=self.context.topic,
                journey_state=self.context.journey_state,
            )

        # 4. Handle explicit confirmation for a staged action.
        if self.context.pending_action is not None:
            confirmation = parse_explicit_confirmation(text)
            if confirmation is True:
                confirmed = self.context.pending_action
                self.context.pending_action = None
                if confirmed.action_type in {
                    "book_appointment",
                    "reschedule_appointment",
                    "cancel_appointment",
                }:
                    self.context.journey_state = JourneyState.APPOINTMENT_CONFIRMED
                reply = self._action_confirmed_message(self.context.language, confirmed)
                self.context.history.append(LLMMessage(role="assistant", content=reply))
                self.context.last_turn_interrupted = False
                return TurnResult(
                    reply_text=reply,
                    language=self.context.language,
                    topic=self.context.topic,
                    journey_state=self.context.journey_state,
                    confirmed_action=confirmed,
                )
            if confirmation is False:
                self.context.pending_action = None
                reply = self._action_cancelled_message(self.context.language)
                self.context.history.append(LLMMessage(role="assistant", content=reply))
                self.context.last_turn_interrupted = False
                return TurnResult(
                    reply_text=reply,
                    language=self.context.language,
                    topic=self.context.topic,
                    journey_state=self.context.journey_state,
                )

        # 5. Topic detection (supports topic changes mid-conversation).
        for candidate_topic, candidate_state, pattern in _TOPIC_KEYWORDS:
            if pattern.search(text):
                self.context.topic = candidate_topic
                self.context.journey_state = candidate_state
                break

        # 5b. Fast-path deterministic static hospital FAQ / non-diagnostic specialty guidance cache.
        static_reply = self._static_faq_reply(text, self.context.language)
        if static_reply is not None:
            self.context.history.append(LLMMessage(role="assistant", content=static_reply))
            self.context.last_turn_interrupted = False
            return TurnResult(
                reply_text=static_reply,
                language=self.context.language,
                topic=self.context.topic,
                journey_state=self.context.journey_state,
                requires_confirmation=self.context.pending_action is not None,
            )

        # 6. Delegate response generation to LLM provider with a bounded history window.
        system_prompt = build_turn_system_prompt(
            self.context.language,
            has_pending_confirmation=self.context.pending_action is not None,
            interrupted_previous_turn=self.context.last_turn_interrupted,
        )
        llm_response = await self._llm.generate(
            self.context.history[-6:],
            system_instruction=system_prompt,
        )
        reply_text = self._enforce_one_question_guardrail(llm_response.text)
        self.context.history.append(LLMMessage(role="assistant", content=reply_text))
        self.context.last_turn_interrupted = False

        return TurnResult(
            reply_text=reply_text,
            language=self.context.language,
            topic=self.context.topic,
            journey_state=self.context.journey_state,
            requires_confirmation=self.context.pending_action is not None,
        )

    @staticmethod
    @lru_cache(maxsize=64)
    def _static_faq_reply(text: str, language: LanguageMode) -> str | None:
        """Return cached non-diagnostic replies for static hospital FAQs & department routing queries."""
        cleaned = " ".join(text.casefold().split())
        if re.fullmatch(r"(hello|hi|hey|good morning|good afternoon|good evening|namaste|namaskara)[.!]?", cleaned):
            return GREETING_TEMPLATES.get(language, GREETING_TEMPLATES[LanguageMode.ENGLISH])
        if re.search(r"\bwhich\s+(?:hospital\s+)?department\b", cleaned):
            if any(k in cleaned for k in ("knee", "joint", "bone", "spine", "fracture", "ortho")):
                return (
                    "For joint, knee, or bone concerns, our Orthopedics department handles consultations. "
                    "Would you like me to check available Orthopedics appointment slots?"
                )
            if any(k in cleaned for k in ("heart", "cardiac", "cardio", "bp", "blood pressure")):
                return (
                    "For heart and blood pressure checkups, our Cardiology department handles appointments. "
                    "Would you like me to check available Cardiology slots?"
                )
            if any(k in cleaned for k in ("fever", "cough", "cold", "general", "physician", "checkup")):
                return (
                    "Our General Medicine department handles routine adult consultations and general checkups. "
                    "Would you like me to check available General Medicine slots?"
                )
        if re.search(r"\b(opd timings|hospital hours|visiting hours|hospital address|location)\b", cleaned):
            return (
                "Anvaya Hospital outpatient consultations run Monday through Saturday, 9 AM to 7 PM, at Bannerghatta Road and Whitefield. "
                "Would you like to check doctor availability?"
            )
        return None

    @staticmethod
    def _enforce_one_question_guardrail(text: str) -> str:
        """Ensure at most one question mark appears in a single spoken turn."""
        if text.count("?") <= 1:
            return text
        first_q = text.find("?")
        return text[: first_q + 1].strip()

    @staticmethod
    def _localized(kind: str, language: LanguageMode) -> str:
        table = _LOCALIZED_RESPONSES[kind]
        return table.get(language, table[LanguageMode.ENGLISH])

    @staticmethod
    def _clarification_message(language: LanguageMode) -> str:
        return ConversationManager._localized("clarification", language)

    @staticmethod
    def _medical_safety_message(language: LanguageMode) -> str:
        return ConversationManager._localized("medical_safety", language)

    @staticmethod
    def _human_escalation_message(language: LanguageMode) -> str:
        return ConversationManager._localized("human_escalation", language)

    @staticmethod
    def _escalation_unavailable_message(language: LanguageMode) -> str:
        return ConversationManager._localized("escalation_unavailable", language)

    @staticmethod
    def _escalation_recorded_message(language: LanguageMode) -> str:
        return ConversationManager._localized("escalation_recorded", language)

    @staticmethod
    def _verification_required_message(language: LanguageMode) -> str:
        return ConversationManager._localized("verification_required", language)

    @staticmethod
    def _action_confirmed_message(language: LanguageMode, action: PendingAction) -> str:
        templates = {
            LanguageMode.ENGLISH: f"Thank you. I have noted your confirmation and am submitting: {action.summary}.",
            LanguageMode.HINDI: f"धन्यवाद। मैंने आपकी पुष्टि दर्ज कर ली है और अनुरोध आगे भेज रही हूँ: {action.summary}।",
            LanguageMode.HINGLISH: f"Thank you. Maine aapka confirmation note kar liya hai aur request submit kar rahi hoon: {action.summary}.",
            LanguageMode.KANNADA: f"ಧನ್ಯವಾದಗಳು. ನಿಮ್ಮ ದೃಢೀಕರಣವನ್ನು ನಾನು ದಾಖಲಿಸಿದ್ದೇನೆ ಮತ್ತು ವಿನಂತಿಯನ್ನು ಸಲ್ಲಿಸುತ್ತಿದ್ದೇನೆ: {action.summary}.",
            LanguageMode.KANGLISH: f"Dhanyavadagalu. Nimma confirmation note maadiddini mattu request submit maadthini: {action.summary}.",
        }
        return templates.get(language, templates[LanguageMode.ENGLISH])

    @staticmethod
    def _action_cancelled_message(language: LanguageMode) -> str:
        return ConversationManager._localized("action_cancelled", language)
