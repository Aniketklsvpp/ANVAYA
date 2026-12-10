"""Abstract provider interfaces for Speech-to-Text, Text-to-Speech, and LLM.

All live providers must read credentials from configuration/environment variables
and report `is_live_service = True`. Local mock providers must explicitly report
`is_live_service = False` so callers never mistake simulated speech/text for a
live external service.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field

LOW_CONFIDENCE_STT_PREFIX = "[anvaya-stt-low-confidence] "
LOW_CONFIDENCE_SAFETY_MARKERS = frozenset({"emergency", "human"})


@dataclass(frozen=True)
class STTTranscript:
    """Normalized transcription result from an STT provider."""

    text: str
    language_hint: str = "en"
    confidence: float | None = None
    is_final: bool = True
    is_mock: bool = False


@dataclass(frozen=True)
class TTSAudioChunk:
    """Normalized audio frame/chunk produced by a TTS provider."""

    audio_bytes: bytes
    sample_rate_hz: int = 24000
    text_spoken: str = ""
    language: str = "en"
    is_mock: bool = False


@dataclass(frozen=True)
class LLMMessage:
    """Single message in an LLM conversation history."""

    role: str  # "system" | "user" | "assistant" | "tool"
    content: str


@dataclass(frozen=True)
class LLMResponse:
    """Normalized response from an LLM provider."""

    text: str
    model: str
    finish_reason: str = "stop"
    tool_calls: tuple[dict, ...] = field(default_factory=tuple)
    is_mock: bool = False


class STTProvider(ABC):
    """Abstract Speech-to-Text provider."""

    provider_name: str = "base"
    is_live_service: bool = False

    async def aclose(self) -> None:
        """Release provider resources when a voice session closes."""

    @abstractmethod
    async def transcribe_audio(
        self, audio_bytes: bytes, *, language_hint: str | None = None
    ) -> STTTranscript:
        """Transcribe an audio buffer into text."""

    async def transcribe_text_input(
        self, text: str, *, language_hint: str | None = None
    ) -> STTTranscript:
        """Pass-through helper for text-mode local testing without audio hardware."""
        return STTTranscript(
            text=text.strip(),
            language_hint=language_hint or "auto",
            confidence=1.0,
            is_final=True,
            is_mock=not self.is_live_service,
        )


class TTSProvider(ABC):
    """Abstract Text-to-Speech provider."""

    provider_name: str = "base"
    is_live_service: bool = False

    async def aclose(self) -> None:
        """Release provider resources when a voice session closes."""

    @abstractmethod
    async def synthesize(
        self, text: str, *, language: str = "en"
    ) -> AsyncIterator[TTSAudioChunk]:
        """Yield synthesized audio chunks for the given text."""
        if False:  # pragma: no cover
            yield TTSAudioChunk(audio_bytes=b"")

    @abstractmethod
    async def cancel_active_synthesis(self) -> None:
        """Abort any in-flight synthesis (used on caller barge-in/interruption)."""


class LLMProvider(ABC):
    """Abstract LLM orchestration provider."""

    provider_name: str = "base"
    is_live_service: bool = False

    async def aclose(self) -> None:
        """Release provider resources when a voice session closes."""

    @abstractmethod
    async def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        system_instruction: str = "",
        temperature: float = 0.3,
    ) -> LLMResponse:
        """Generate the next assistant turn."""

