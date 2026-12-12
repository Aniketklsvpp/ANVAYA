"""Voice session lifecycle, audio turn pipeline, and barge-in interruption handling."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from enum import Enum

from anvaya_voice.backend.interface import BackendClient
from anvaya_voice.conversation import (
    ConversationContext,
    ConversationManager,
    ConversationTopic,
    TurnResult,
    evaluate_offline_safety,
)
from anvaya_voice.journey import JourneyState
from anvaya_voice.language import LanguageMode
from anvaya_voice.logging_utils import get_structured_logger, log_event
from anvaya_voice.providers.base import LLMProvider, STTProvider, TTSAudioChunk, TTSProvider

logger = get_structured_logger("anvaya_voice.session")


class CallInitializationError(RuntimeError):
    """Raised when a configured live backend cannot establish a call session."""


class SessionState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    INTERRUPTED = "interrupted"
    ESCALATED = "escalated"
    CLOSED = "closed"


@dataclass
class VoiceSession:
    """Manages one caller voice session across STT -> ConversationManager -> TTS."""

    session_id: str
    stt: STTProvider
    tts: TTSProvider
    llm: LLMProvider
    backend: BackendClient
    state: SessionState = SessionState.IDLE
    silence_timeouts: int = 0
    max_silence_timeouts: int = 2
    call_started_at: float | None = None
    context: ConversationContext = field(init=False)
    conversation: ConversationManager = field(init=False)

    def __post_init__(self) -> None:
        self.context = ConversationContext(session_id=self.session_id)
        self.conversation = ConversationManager(
            llm=self.llm,
            context=self.context,
            backend=self.backend,
        )

    async def start(self) -> list[TTSAudioChunk]:
        """Begin session with a natural greeting and synthesize initial audio."""
        if not self.backend.is_mock_client and getattr(self.backend, "call_id", None) is None:
            try:
                if getattr(self.backend, "hospital_id", None) is None:
                    resolve_fn = getattr(self.backend, "resolve_hospital_context", None)
                    if not callable(resolve_fn):
                        raise CallInitializationError("Live backend cannot resolve hospital routing.")
                    dialed_number = getattr(self.backend, "dialed_number", None) or getattr(
                        self.backend, "fallback_did_number", None
                    )
                    if not dialed_number:
                        raise CallInitializationError("Live call initialization requires a configured DID.")
                    resolution = await resolve_fn(did_number=dialed_number)
                    if not resolution.accepted:
                        raise CallInitializationError(
                            f"Hospital routing failed ({resolution.status_label})."
                        )
                start_fn = getattr(self.backend, "start_call", None)
                if not callable(start_fn):
                    raise CallInitializationError("Live backend does not support call-session creation.")
                dialed_number = getattr(self.backend, "dialed_number", None) or getattr(
                    self.backend, "fallback_did_number", None
                )
                if not dialed_number:
                    raise CallInitializationError("Live call initialization requires a configured DID.")
                result = await start_fn(
                    external_call_sid=self.session_id,
                    dialed_number=dialed_number,
                )
                if not result.accepted:
                    raise CallInitializationError(
                        f"Backend call-session creation failed ({result.status_label})."
                    )
                if getattr(self.backend, "call_id", None) is None:
                    raise CallInitializationError(
                        "Backend accepted call-session creation without returning a call ID."
                    )
                self.call_started_at = time.monotonic()
            except CallInitializationError as exc:
                self.state = SessionState.CLOSED
                log_event(
                    logger,
                    "live_call_init_failed",
                    session_id=self.session_id,
                    error=type(exc).__name__,
                    reason=str(exc),
                )
                raise
            except Exception as exc:
                self.state = SessionState.CLOSED
                log_event(
                    logger,
                    "live_call_init_failed",
                    session_id=self.session_id,
                    error=type(exc).__name__,
                )
                raise CallInitializationError(
                    f"Live backend call initialization failed ({type(exc).__name__})."
                ) from exc
        log_event(logger, "session_started", session_id=self.session_id)
        greeting = self.conversation.get_greeting()
        return await self._speak(greeting)

    async def handle_barge_in(self) -> None:
        """Handle caller interruption: cancel active TTS and mark turn interrupted.

        Note: Barge-in only interrupts ongoing speech/generation; already committed
        backend transactions remain intact via idempotency keys.
        """
        if self.state == SessionState.SPEAKING:
            await self.tts.cancel_active_synthesis()
            self.conversation.mark_interrupted()
            self.state = SessionState.INTERRUPTED

    async def handle_silence_timeout(self) -> tuple[bool, list[TTSAudioChunk]]:
        """Handle caller silence timeout; escalate to human after max_silence_timeouts."""
        self.silence_timeouts += 1
        log_event(
            logger,
            "silence_timeout",
            session_id=self.session_id,
            count=self.silence_timeouts,
        )
        if self.silence_timeouts >= self.max_silence_timeouts:
            self.context.journey_state = JourneyState.ESCALATION
            self.context.escalated_to_human = True
            summary = self.conversation.build_handoff_summary(
                reason="caller_silence_timeout",
                patient_request="No response from caller after silence prompts",
            )
            await self.backend.request_human_handoff(summary, reason="caller_silence_timeout")
            msg = self._silence_escalation_message(self.context.language)
            chunks = await self._speak(msg)
            self.state = SessionState.ESCALATED
            return True, chunks

        prompt = self._silence_prompt_message(self.context.language)
        chunks = await self._speak(prompt)
        return False, chunks

    @staticmethod
    def _silence_prompt_message(language: LanguageMode) -> str:
        if language == LanguageMode.HINDI:
            return "क्या आप अभी लाइन पर हैं? कृपया बताएं कि मैं आपकी क्या मदद कर सकती हूँ।"
        if language == LanguageMode.HINGLISH:
            return "Kya aap abhi line par hain? Please batayein main aapki kya help kar sakti hoon."
        return "Are you still there? Please let me know how I can help you."

    @staticmethod
    def _silence_escalation_message(language: LanguageMode) -> str:
        if language == LanguageMode.HINDI:
            return "कोई उत्तर न मिलने के कारण मैं आपकी सहायता को रिसेप्शन स्टाफ के पास दर्ज कर रही हूँ।"
        if language == LanguageMode.HINGLISH:
            return "Response na milne ke kaaran main aapki madad reception staff ke paas request kar rahi hoon."
        return "Since I haven't heard back from you, I am recording your request for reception staff."

    async def process_audio_turn(
        self, audio_bytes: bytes, *, language_hint: str | None = None
    ) -> tuple[TurnResult, list[TTSAudioChunk]]:
        """Process one audio utterance through STT, conversation logic, backend, and TTS."""
        if self.state == SessionState.SPEAKING:
            await self.handle_barge_in()

        self.state = SessionState.LISTENING
        transcript = await self.stt.transcribe_audio(audio_bytes, language_hint=language_hint)
        normalized_hint = (language_hint or "").strip().lower()
        is_kannada_audio = transcript.language_hint == "kn" or normalized_hint in {"kn", "kanglish"}
        if self.stt.provider_name == "faster_whisper_local" and is_kannada_audio:
            has_kannada_script = bool(re.search(r"[\u0C80-\u0CFF]", transcript.text))
            med_flag, human_flag, _, _ = evaluate_offline_safety(transcript.text)
            if not has_kannada_script and not med_flag and not human_flag:
                self.context.language = LanguageMode.KANNADA
                self.context.topic = ConversationTopic.HUMAN_ESCALATION
                self.context.journey_state = JourneyState.ESCALATION
                self.context.escalated_to_human = True
                fallback_msg = (
                    "ಕ್ಷಮಿಸಿ, ಸ್ಥಳೀಯ ಕನ್ನಡ ಧ್ವನಿ ಗುರುತಿಸುವಿಕೆ ಈಗ ವಿಶ್ವಾಸಾರ್ಹವಾಗಿಲ್ಲ. "
                    "ನಾನು ಮಾನವ ರಿಸೆಪ್ಷನ್ ಸಿಬ್ಬಂದಿಯ ಸಹಾಯದ ವಿನಂತಿಯನ್ನು ದಾಖಲಿಸಿದ್ದೇನೆ. "
                    "ಇದು ತುರ್ತು ಪರಿಸ್ಥಿತಿಯಾದರೆ ದಯವಿಟ್ಟು ತಕ್ಷಣ 108ಕ್ಕೆ ಕರೆ ಮಾಡಿ."
                )
                summary = self.conversation.build_handoff_summary(
                    reason="kannada_stt_unreliable_human_fallback",
                    patient_request="[unreliable local Kannada audio transcript redacted]",
                )
                await self.backend.request_human_handoff(
                    summary,
                    reason="kannada_stt_unreliable_human_fallback",
                )
                chunks = await self._speak(fallback_msg)
                self.state = SessionState.ESCALATED
                return (
                    TurnResult(
                        reply_text=fallback_msg,
                        language=LanguageMode.KANNADA,
                        topic=ConversationTopic.HUMAN_ESCALATION,
                        journey_state=JourneyState.ESCALATION,
                        escalate_to_human=True,
                        escalation_reason="kannada_stt_unreliable_human_fallback",
                    ),
                    chunks,
                )
        return await self._process_transcript_text(
            transcript.text,
            confidence=transcript.confidence,
        )

    async def process_text_turn(self, text: str) -> tuple[TurnResult, list[TTSAudioChunk]]:
        """Process one text utterance (for local CLI testing without microphone/LiveKit)."""
        if self.state == SessionState.SPEAKING:
            await self.handle_barge_in()

        self.state = SessionState.LISTENING
        transcript = await self.stt.transcribe_text_input(text)
        return await self._process_transcript_text(
            transcript.text,
            confidence=transcript.confidence,
        )

    async def _process_transcript_text(
        self, text: str, *, confidence: float | None = None
    ) -> tuple[TurnResult, list[TTSAudioChunk]]:
        self.state = SessionState.THINKING
        turn_result = await self.conversation.handle_user_utterance(
            text,
            low_confidence=confidence is not None and confidence < 0.35,
        )

        if turn_result.confirmed_action is not None:
            op_res = await self.backend.submit_confirmed_action(
                turn_result.confirmed_action.action_type,
                turn_result.confirmed_action.payload,
                idempotency_key=turn_result.confirmed_action.idempotency_key,
            )
            if op_res.accepted:
                self.context.completed_actions.append(turn_result.confirmed_action.action_type)
            log_event(
                logger,
                "backend_action_submitted",
                session_id=self.session_id,
                action_type=turn_result.confirmed_action.action_type,
                accepted=op_res.accepted,
                is_mock=op_res.is_mock,
            )

        if turn_result.escalate_to_human:
            reason = turn_result.escalation_reason or (
                "medical_safety_deflection"
                if turn_result.medical_safety_triggered
                else "caller_requested_human"
            )
            summary = self.conversation.build_handoff_summary(
                reason=reason,
                patient_request=text,
                urgency_classification=turn_result.urgency_classification,
            )
            await self.backend.request_human_handoff(summary, reason=reason)
            chunks = await self._speak(turn_result.reply_text)
            self.state = SessionState.ESCALATED
            return turn_result, chunks

        chunks = await self._speak(turn_result.reply_text)
        return turn_result, chunks

    async def _speak(self, text: str) -> list[TTSAudioChunk]:
        self.state = SessionState.SPEAKING
        chunks: list[TTSAudioChunk] = []
        async for chunk in self.tts.synthesize(text, language=self.context.language.value):
            chunks.append(chunk)
        if self.state == SessionState.SPEAKING:
            self.state = SessionState.LISTENING
        return chunks

    async def close(self) -> None:
        try:
            await self.tts.cancel_active_synthesis()
        except Exception as exc:
            log_event(
                logger,
                "tts_cleanup_failed",
                session_id=self.session_id,
                error=type(exc).__name__,
            )
        try:
            if not self.backend.is_mock_client and getattr(self.backend, "call_id", None) is not None:
                end_fn = getattr(self.backend, "end_call", None)
                if callable(end_fn):
                    duration_seconds = (
                        max(0, int(time.monotonic() - self.call_started_at))
                        if self.call_started_at is not None
                        else 0
                    )
                    result = await end_fn(
                        end_reason="CALLER_HANGUP",
                        duration_seconds=duration_seconds,
                    )
                    if not result.accepted:
                        log_event(
                            logger,
                            "live_call_end_rejected",
                            session_id=self.session_id,
                            status=result.status_label,
                        )
        except Exception as exc:
            log_event(
                logger,
                "live_call_end_failed",
                session_id=self.session_id,
                error=type(exc).__name__,
            )
        finally:
            for provider_name, provider in (
                ("stt", self.stt),
                ("tts", self.tts),
                ("llm", self.llm),
            ):
                try:
                    await provider.aclose()
                except Exception as exc:
                    log_event(
                        logger,
                        "provider_cleanup_failed",
                        session_id=self.session_id,
                        provider=provider_name,
                        error=type(exc).__name__,
                    )
            self.state = SessionState.CLOSED
            log_event(logger, "session_closed", session_id=self.session_id)
