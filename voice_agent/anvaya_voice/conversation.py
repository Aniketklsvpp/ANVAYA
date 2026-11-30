"""Conversation state machine, intent routing, safety guardrails, and barge-in handling."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from anvaya_voice.backend.interface import AvailableSlot, BackendClient, HandoffSummary
from anvaya_voice.journey import JourneyState, validate_transition
from anvaya_voice.language import LanguageMode, detect_language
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


_HUMAN_REQUEST_RE = re.compile(
    r"\b(human|person|agent|staff|receptionist|operator|manager|transfer|representative|"
    r"insaan|kisi se baat|staff se)\b",
    re.IGNORECASE,
)

_MEDICAL_ADVICE_OR_EMERGENCY_RE = re.compile(
    r"\b(diagnose|diagnosis|prescribe|medicine|medication|tablet|dose|dosage|"
    r"treatment|should i take|chest pain|can't breathe|cannot breathe|bleeding heavily|"
    r"unconscious|heart attack|stroke|suicide|self harm|dawai|kya dawai|ilaj)\b",
    re.IGNORECASE,
)

_SENSITIVE_RECORD_REQUEST_RE = re.compile(
    r"\b(my report|lab report|test result|medical record|patient record|prescription history|"
    r"billing details|invoice|another patient|someone else's record)\b",
    re.IGNORECASE,
)

_CONFIRM_YES_RE = re.compile(
    r"^\s*(yes|yeah|yep|sure|confirm|confirmed|go ahead|please do|ok|okay|haan|hanji|ji haan|theek hai|kar do|kar dijiye)\b",
    re.IGNORECASE,
)

_CONFIRM_NO_RE = re.compile(
    r"^\s*(no|nope|cancel|don't|do not|stop|nahi|nahin|mat karo|rehne do)\b",
    re.IGNORECASE,
)

_TOPIC_KEYWORDS: tuple[tuple[ConversationTopic, JourneyState, re.Pattern[str]], ...] = (
    (
        ConversationTopic.APPOINTMENT_CANCEL,
        JourneyState.APPOINTMENT_SELECTION,
        re.compile(r"\b(cancel|cancellation|radd)\b", re.IGNORECASE),
    ),
    (
        ConversationTopic.APPOINTMENT_RESCHEDULE,
        JourneyState.APPOINTMENT_SELECTION,
        re.compile(r"\b(reschedule|change time|shift|postpone|prepone|badalna)\b", re.IGNORECASE),
    ),
    (
        ConversationTopic.APPOINTMENT_BOOKING,
        JourneyState.APPOINTMENT_SELECTION,
        re.compile(
            r"(\b(book|appointment|schedule|slot|consult|milna|dikhaana)\b|अपॉइंटमेंट|बुक|दिखाना)",
            re.IGNORECASE,
        ),
    ),
    (
        ConversationTopic.DEPARTMENT_INFO,
        JourneyState.INTENT_IDENTIFIED,
        re.compile(r"\b(department|timing|timings|hours|opd|cardiology|orthopedic|pediatric|kahan)\b", re.IGNORECASE),
    ),
)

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

    async def handle_user_utterance(self, raw_text: str) -> TurnResult:
        text = raw_text.strip()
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

        self.context.consecutive_unclear_turns = 0
        self.context.history.append(LLMMessage(role="user", content=text))

        # 1. Deterministic safety evaluation (backend safety engine if wired + local fallback).
        backend_safety_escalate = False
        backend_urgency: str | None = None
        safety_reason = "medical_safety_or_red_flag"
        if self._backend is not None:
            safety_res = await self._backend.evaluate_safety(self.context.session_id, text)
            if safety_res.decision == "ESCALATE":
                backend_safety_escalate = True
                backend_urgency = safety_res.urgency_classification
                safety_reason = safety_res.reason or safety_reason

        if backend_safety_escalate or _MEDICAL_ADVICE_OR_EMERGENCY_RE.search(text):
            self.context.topic = ConversationTopic.MEDICAL_SAFETY_DEFLECTION
            self.context.journey_state = JourneyState.ESCALATION
            self.context.escalated_to_human = True
            self.context.pending_action = None  # Stop routine workflow on safety escalation
            reply = self._medical_safety_message(self.context.language)
            self.context.history.append(LLMMessage(role="assistant", content=reply))
            self.context.last_turn_interrupted = False
            log_event(
                logger,
                "safety_escalation_triggered",
                session_id=self.context.session_id,
                reason=safety_reason,
                urgency_classification=backend_urgency,
            )
            return TurnResult(
                reply_text=reply,
                language=self.context.language,
                topic=self.context.topic,
                journey_state=self.context.journey_state,
                escalate_to_human=True,
                medical_safety_triggered=True,
                urgency_classification=backend_urgency,
                escalation_reason=safety_reason,
            )

        # 2. Explicit human assistance request.
        if _HUMAN_REQUEST_RE.search(text):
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
            if _CONFIRM_YES_RE.search(text):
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
            if _CONFIRM_NO_RE.search(text):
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

        # 6. Delegate response generation to LLM provider (Gemini or MockLLM).
        system_prompt = build_turn_system_prompt(
            self.context.language,
            has_pending_confirmation=self.context.pending_action is not None,
            interrupted_previous_turn=self.context.last_turn_interrupted,
        )
        llm_response = await self._llm.generate(
            self.context.history,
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
    def _enforce_one_question_guardrail(text: str) -> str:
        """Ensure at most one question mark appears in a single spoken turn."""
        if text.count("?") <= 1:
            return text
        first_q = text.find("?")
        return text[: first_q + 1].strip()

    @staticmethod
    def _clarification_message(language: LanguageMode) -> str:
        if language == LanguageMode.HINDI:
            return "क्षमा करें, मैं ठीक से सुन नहीं पाई। क्या आप कृपया दोबारा बता सकते हैं कि आपको क्या सहायता चाहिए?"
        if language == LanguageMode.HINGLISH:
            return "Sorry, main clearly sun nahi paayi. Kya aap ek baar phir bata sakte hain ki aapko kya help chahiye?"
        return "I'm sorry, I didn't catch that clearly. Could you please repeat how I can help you?"

    @staticmethod
    def _medical_safety_message(language: LanguageMode) -> str:
        if language == LanguageMode.HINDI:
            return (
                "मैं कोई चिकित्सकीय सलाह या निदान नहीं दे सकती। "
                "कृपया लाइन पर बने रहें, मैं आपको हमारे मेडिकल स्टाफ से जोड़ने का अनुरोध कर रही हूँ।"
            )
        if language == LanguageMode.HINGLISH:
            return (
                "Main medical advice ya diagnosis nahi de sakti. "
                "Please line par rahiye, main aapko hamare medical staff se connect karne ki request bhej rahi hoon."
            )
        return (
            "I cannot provide medical advice, diagnoses, or treatment recommendations. "
            "Please stay on the line while I initiate a transfer to our medical staff."
        )

    @staticmethod
    def _human_escalation_message(language: LanguageMode) -> str:
        if language == LanguageMode.HINDI:
            return "जी बिल्कुल, मैं आपको हमारे रिसेप्शन स्टाफ से जोड़ने का अनुरोध भेज रही हूँ। कृपया प्रतीक्षा करें।"
        if language == LanguageMode.HINGLISH:
            return "Ji bilkul, main aapko hamare human receptionist se connect karne ki request bhej rahi hoon. Please hold kijiye."
        return "Certainly, I am initiating a transfer to a human receptionist for you. Please hold."

    @staticmethod
    def _verification_required_message(language: LanguageMode) -> str:
        if language == LanguageMode.HINDI:
            return "मरीज की जानकारी साझा करने से पहले मुझे आपकी पहचान सत्यापित करनी होगी। कृपया अपना पूरा नाम या पंजीकृत फ़ोन नंबर बताएं।"
        if language == LanguageMode.HINGLISH:
            return "Patient records share karne se pehle mujhe aapki identity verify karni hogi. Please apna full name ya registered phone number batayein."
        return "Before I can access any patient records, I need to verify your identity. Could you please share your full name or registered phone number?"

    @staticmethod
    def _action_confirmed_message(language: LanguageMode, action: PendingAction) -> str:
        if language == LanguageMode.HINDI:
            return f"धन्यवाद। मैंने आपकी पुष्टि दर्ज कर ली है और अनुरोध आगे भेज रही हूँ: {action.summary}।"
        if language == LanguageMode.HINGLISH:
            return f"Thank you. Maine aapka confirmation note kar liya hai aur request submit kar rahi hoon: {action.summary}."
        return f"Thank you. I have noted your confirmation and am submitting: {action.summary}."

    @staticmethod
    def _action_cancelled_message(language: LanguageMode) -> str:
        if language == LanguageMode.HINDI:
            return "ठीक है, मैंने यह अनुरोध आगे नहीं बढ़ाया है। क्या मैं आपकी कोई और मदद कर सकती हूँ?"
        if language == LanguageMode.HINGLISH:
            return "Theek hai, maine is request ko aage nahi badhaya hai. Kya main aapki koi aur help kar sakti hoon?"
        return "Understood, I have not proceeded with that request. How else may I help you?"
