"""Text-to-Speech (TTS) provider adapters and local mock."""

from __future__ import annotations

from typing import AsyncIterator

from anvaya_voice.config import ConfigurationError
from anvaya_voice.providers.base import TTSAudioChunk, TTSProvider


class MockTTSProvider(TTSProvider):
    """Local development TTS mock.

    Explicitly marked `is_live_service = False`. Emits metadata-only chunks
    for local testing and barge-in verification without calling external TTS APIs.
    """

    provider_name = "mock_tts"
    is_live_service = False

    def __init__(self) -> None:
        self._cancelled = False
        self.cancelled_count = 0

    async def synthesize(
        self, text: str, *, language: str = "en"
    ) -> AsyncIterator[TTSAudioChunk]:
        self._cancelled = False
        words = text.split()
        chunk_size = 6
        for idx in range(0, max(1, len(words)), chunk_size):
            if self._cancelled:
                return
            phrase = " ".join(words[idx : idx + chunk_size])
            yield TTSAudioChunk(
                audio_bytes=phrase.encode("utf-8"),
                sample_rate_hz=24000,
                text_spoken=phrase,
                language=language,
                is_mock=True,
            )

    async def cancel_active_synthesis(self) -> None:
        self._cancelled = True
        self.cancelled_count += 1


class CartesiaTTSProvider(TTSProvider):
    """Cartesia Sonic TTS adapter for low-latency multilingual voice output."""

    provider_name = "cartesia"
    is_live_service = True

    def __init__(self, api_key: str, voice_id: str = "") -> None:
        if not api_key:
            raise ConfigurationError(
                "CARTESIA_API_KEY is required for CartesiaTTSProvider. "
                "Set ANVAYA_TTS_PROVIDER=mock for offline testing."
            )
        self._api_key = api_key
        self._voice_id = voice_id

    async def synthesize(
        self, text: str, *, language: str = "en"
    ) -> AsyncIterator[TTSAudioChunk]:
        raise NotImplementedError(
            "Cartesia streaming synthesis runs through LiveKit TTS plugin in livekit mode."
        )
        yield  # pragma: no cover

    async def cancel_active_synthesis(self) -> None:
        return None


class ElevenLabsTTSProvider(TTSProvider):
    """ElevenLabs TTS adapter."""

    provider_name = "elevenlabs"
    is_live_service = True

    def __init__(self, api_key: str, voice_id: str = "") -> None:
        if not api_key:
            raise ConfigurationError(
                "ELEVENLABS_API_KEY is required for ElevenLabsTTSProvider. "
                "Set ANVAYA_TTS_PROVIDER=mock for offline testing."
            )
        self._api_key = api_key
        self._voice_id = voice_id

    async def synthesize(
        self, text: str, *, language: str = "en"
    ) -> AsyncIterator[TTSAudioChunk]:
        raise NotImplementedError(
            "ElevenLabs streaming synthesis runs through LiveKit TTS plugin in livekit mode."
        )
        yield  # pragma: no cover

    async def cancel_active_synthesis(self) -> None:
        return None


class GoogleTTSProvider(TTSProvider):
    """Google Cloud TTS adapter."""

    provider_name = "google_tts"
    is_live_service = True

    def __init__(self, credentials_path: str) -> None:
        if not credentials_path:
            raise ConfigurationError(
                "GOOGLE_APPLICATION_CREDENTIALS is required for GoogleTTSProvider. "
                "Set ANVAYA_TTS_PROVIDER=mock for offline testing."
            )
        self._credentials_path = credentials_path

    async def synthesize(
        self, text: str, *, language: str = "en"
    ) -> AsyncIterator[TTSAudioChunk]:
        raise NotImplementedError(
            "Google TTS runs through LiveKit Google plugin in livekit mode."
        )
        yield  # pragma: no cover

    async def cancel_active_synthesis(self) -> None:
        return None

