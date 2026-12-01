"""Voice session lifecycle, audio turn pipeline, and barge-in interruption handling."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from anvaya_voice.backend.interface import BackendClient
from anvaya_voice.conversation import ConversationContext, ConversationManager, TurnResult
from anvaya_voice.logging_utils import get_structured_logger, log_event
from anvaya_voice.providers.base import LLMProvider, STTProvider, TTSAudioChunk, TTSProvider

logger = get_structured_logger("anvaya_voice.session")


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

    async def process_audio_turn(
        self, audio_bytes: bytes, *, language_hint: str | None = None
    ) -> tuple[TurnResult, list[TTSAudioChunk]]:
        """Process one audio utterance through STT, conversation logic, backend, and TTS."""
        if self.state == SessionState.SPEAKING:
            await self.handle_barge_in()

        self.state = SessionState.LISTENING
        transcript = await self.stt.transcribe_audio(audio_bytes, language_hint=language_hint)
        return await self._process_transcript_text(transcript.text)

    async def process_text_turn(self, text: str) -> tuple[TurnResult, list[TTSAudioChunk]]:
        """Process one text utterance (for local CLI testing without microphone/LiveKit)."""
        if self.state == SessionState.SPEAKING:
            await self.handle_barge_in()

        self.state = SessionState.LISTENING
        transcript = await self.stt.transcribe_text_input(text)
        return await self._process_transcript_text(transcript.text)

    async def _process_transcript_text(
        self, text: str
    ) -> tuple[TurnResult, list[TTSAudioChunk]]:
        self.state = SessionState.THINKING
        turn_result = await self.conversation.handle_user_utterance(text)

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
        await self.tts.cancel_active_synthesis()
        self.state = SessionState.CLOSED
        log_event(logger, "session_closed", session_id=self.session_id)
