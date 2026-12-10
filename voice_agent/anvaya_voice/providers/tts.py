"""Text-to-Speech (TTS) provider adapters and local mock."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import os
import tempfile
import threading
import wave
from collections.abc import AsyncIterator
from pathlib import Path

from anvaya_voice.config import ConfigurationError
from anvaya_voice.providers.base import TTSAudioChunk, TTSProvider


class UnsupportedTTSLanguageError(RuntimeError):
    """Raised when no installed Windows voice supports the requested language."""


def _sapi_voice_languages(voice: object) -> tuple[str, ...]:
    raw_languages = getattr(voice, "languages", None) or []
    decoded = [
        item.decode("utf-8", errors="ignore").lower()
        if isinstance(item, bytes)
        else str(item).lower()
        for item in raw_languages
    ]
    name_id = (
        f"{getattr(voice, 'name', '')} {getattr(voice, 'id', '')}"
    ).lower()
    languages: list[str] = []
    if any(code.startswith("en") or "en-" in code or "en_" in code for code in decoded) or "english" in name_id:
        languages.append("en")
    if any(code.startswith("hi") or "hi-" in code or "hi_" in code for code in decoded) or "hindi" in name_id:
        languages.append("hi")
    if any(code.startswith("kn") or "kn-" in code or "kn_" in code for code in decoded) or "kannada" in name_id:
        languages.append("kn")
    return tuple(languages)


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


class WindowsSapiTTSProvider(TTSProvider):
    """Local Windows SAPI TTS; emits one finalized PCM WAV per utterance."""

    provider_name = "windows_sapi_local"
    is_live_service = False

    def __init__(
        self,
        *,
        default_language: str = "en",
        timeout_seconds: float = 45.0,
    ) -> None:
        if os.name != "nt":
            raise ConfigurationError("Windows SAPI TTS is available only on Windows.")
        if importlib.util.find_spec("pyttsx3") is None:
            raise ConfigurationError(
                "pyttsx3 is unavailable in this voice-agent environment. "
                "Install the existing optional local-voice dependencies before selecting "
                "ANVAYA_TTS_PROVIDER=windows_sapi."
            )
        if default_language not in {"en", "hi", "kn"}:
            raise ConfigurationError(
                "ANVAYA_LOCAL_TTS_LANGUAGE must be en, hi, or kn."
            )
        if not 0 < timeout_seconds <= 600:
            raise ConfigurationError("ANVAYA_LOCAL_TTS_TIMEOUT_SECONDS must be between 1 and 600.")
        self._default_language = default_language
        self._timeout_seconds = timeout_seconds
        self._active_cancellations: set[threading.Event] = set()

    @property
    def default_language(self) -> str:
        return self._default_language

    @property
    def timeout_seconds(self) -> float:
        return self._timeout_seconds

    @staticmethod
    def _select_voice(language: str) -> str:
        import pyttsx3

        engine = pyttsx3.init(driverName="sapi5")
        try:
            voices = engine.getProperty("voices") or []
            for voice in voices:
                if language in _sapi_voice_languages(voice):
                    return str(getattr(voice, "id", ""))
        finally:
            engine.stop()
        raise UnsupportedTTSLanguageError(
            f"No installed Windows SAPI voice supports the requested language {language!r}."
        )

    @classmethod
    def _synthesize_sync(cls, text: str, language: str) -> tuple[bytes, int]:
        import pyttsx3

        voice_id = cls._select_voice(language)
        with tempfile.TemporaryDirectory(prefix="anvaya-local-tts-") as directory:
            audio_path = Path(directory) / "response.wav"
            engine = pyttsx3.init(driverName="sapi5")
            try:
                engine.setProperty("voice", voice_id)
                engine.save_to_file(text, str(audio_path))
                engine.runAndWait()
            finally:
                engine.stop()
            if not audio_path.is_file() or audio_path.stat().st_size < 44:
                raise RuntimeError("Windows SAPI did not create an audio file.")
            audio_bytes = audio_path.read_bytes()

        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as audio:
                if (
                    audio.getcomptype() != "NONE"
                    or audio.getsampwidth() != 2
                    or audio.getnchannels() != 1
                    or not 8_000 <= audio.getframerate() <= 48_000
                    or audio.getnframes() <= 0
                ):
                    raise RuntimeError(
                        "Windows SAPI must return mono 16-bit PCM WAV between 8 and 48 kHz."
                    )
                sample_rate = audio.getframerate()
        except (EOFError, wave.Error) as exc:
            raise RuntimeError("Windows SAPI returned an invalid WAV file.") from exc
        return audio_bytes, sample_rate

    async def synthesize(
        self, text: str, *, language: str = "en"
    ) -> AsyncIterator[TTSAudioChunk]:
        normalized_language = language.strip().lower() or self._default_language
        normalized_language = {
            "hinglish": "hi",
            "kanglish": "kn",
        }.get(normalized_language, normalized_language)
        if normalized_language not in {"en", "hi", "kn"}:
            raise ValueError("Windows SAPI language must be en, hi, or kn.")
        if not text.strip() or len(text) > 4_000:
            raise ValueError("Windows SAPI text must contain 1 to 4000 characters.")

        cancellation = threading.Event()
        self._active_cancellations.add(cancellation)
        try:
            try:
                audio_bytes, sample_rate = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._synthesize_sync,
                        text.strip(),
                        normalized_language,
                    ),
                    timeout=self._timeout_seconds,
                )
            except TimeoutError as exc:
                raise TimeoutError(
                    "Windows SAPI synthesis timed out; its COM worker will clean up when "
                    "the native operation finishes."
                ) from exc
            except UnsupportedTTSLanguageError:
                raise
            except (OSError, RuntimeError) as exc:
                raise RuntimeError(
                    f"Windows SAPI synthesis failed ({type(exc).__name__})."
                ) from exc
            if cancellation.is_set():
                return
            yield TTSAudioChunk(
                audio_bytes=audio_bytes,
                sample_rate_hz=sample_rate,
                text_spoken=text.strip(),
                language=normalized_language,
                is_mock=False,
            )
        finally:
            self._active_cancellations.discard(cancellation)

    async def cancel_active_synthesis(self) -> None:
        for cancellation in tuple(self._active_cancellations):
            cancellation.set()

    async def aclose(self) -> None:
        await self.cancel_active_synthesis()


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

