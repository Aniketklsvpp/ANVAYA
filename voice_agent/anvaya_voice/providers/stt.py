"""Speech-to-Text (STT) provider adapters and local mock."""

from __future__ import annotations

from anvaya_voice.config import ConfigurationError
from anvaya_voice.providers.base import STTProvider, STTTranscript


class MockSTTProvider(STTProvider):
    """Local development STT mock.

    Explicitly marked `is_live_service = False`. Does NOT call any external STT API.
    """

    provider_name = "mock_stt"
    is_live_service = False

    async def transcribe_audio(
        self, audio_bytes: bytes, *, language_hint: str | None = None
    ) -> STTTranscript:
        decoded = ""
        try:
            decoded = audio_bytes.decode("utf-8", errors="ignore").strip()
        except Exception:
            decoded = ""
        text = decoded if decoded else "[mock-stt: empty audio buffer]"
        return STTTranscript(
            text=text,
            language_hint=language_hint or "auto",
            confidence=0.95 if decoded else 0.0,
            is_final=True,
            is_mock=True,
        )


class DeepgramSTTProvider(STTProvider):
    """Deepgram STT adapter (supports multilingual/Hindi-English streaming in LiveKit)."""

    provider_name = "deepgram"
    is_live_service = True

    def __init__(self, api_key: str, model: str = "nova-3") -> None:
        if not api_key:
            raise ConfigurationError(
                "DEEPGRAM_API_KEY is required for DeepgramSTTProvider. "
                "Set ANVAYA_STT_PROVIDER=mock for offline testing."
            )
        self._api_key = api_key
        self._model = model

    async def transcribe_audio(
        self, audio_bytes: bytes, *, language_hint: str | None = None
    ) -> STTTranscript:
        raise NotImplementedError(
            "Direct buffer transcription is handled via LiveKit Deepgram plugin in livekit mode. "
            "Install livekit-plugins-deepgram and run with ANVAYA_MODE=livekit."
        )


class GoogleSTTProvider(STTProvider):
    """Google Cloud STT adapter."""

    provider_name = "google_stt"
    is_live_service = True

    def __init__(self, credentials_path: str) -> None:
        if not credentials_path:
            raise ConfigurationError(
                "GOOGLE_APPLICATION_CREDENTIALS is required for GoogleSTTProvider. "
                "Set ANVAYA_STT_PROVIDER=mock for offline testing."
            )
        self._credentials_path = credentials_path

    async def transcribe_audio(
        self, audio_bytes: bytes, *, language_hint: str | None = None
    ) -> STTTranscript:
        raise NotImplementedError(
            "Direct buffer transcription is handled via LiveKit Google plugin in livekit mode. "
            "Install livekit-plugins-google and run with ANVAYA_MODE=livekit."
        )

