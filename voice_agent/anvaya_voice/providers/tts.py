"""Text-to-Speech (TTS) provider adapters and local mock."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import os
import sys
import tempfile
import threading
import wave
from collections.abc import AsyncIterator, Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import TypeVar

from anvaya_voice.config import ConfigurationError
from anvaya_voice.language import base_language_code
from anvaya_voice.providers.base import TTSAudioChunk, TTSProvider
from anvaya_voice.speech_text import prepare_text_for_speech, segment_speech_sentences


class UnsupportedTTSLanguageError(RuntimeError):
    """Raised when no installed or supported voice handles the requested language."""


EDGE_TTS_VOICES: dict[str, str] = {
    "en": "en-IN-NeerjaExpressiveNeural",
    "hi": "hi-IN-SwaraNeural",
    "kn": "kn-IN-SapnaNeural",
    "hinglish": "en-US-AvaMultilingualNeural",
}
_EDGE_RATE_BY_LANG: dict[str, str] = {
    "en": "+0%",
    "hi": "+0%",
    "kn": "+0%",
    "hinglish": "+0%",
    "kanglish": "+0%",
}

_T = TypeVar("_T")
_SAPI_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="anvaya-voice-sapi-sta")
_SAPI_STA_THREAD_IDS: set[int] = set()


def _run_on_sapi_sta(fn: Callable[[], _T]) -> _T:
    """Run Windows SAPI5 COM calls on a single dedicated STA thread with CoInitialize."""
    def _runner() -> _T:
        tid = threading.get_ident()
        if tid not in _SAPI_STA_THREAD_IDS:
            try:
                import comtypes  # type: ignore[import-not-found]
            except ImportError:
                comtypes = None
            if comtypes is not None and hasattr(comtypes, "CoInitialize"):
                comtypes.CoInitialize()
            _SAPI_STA_THREAD_IDS.add(tid)
        return fn()

    return _SAPI_EXECUTOR.submit(_runner).result()


@contextmanager
def _sapi_engine():
    """Create and stop a fresh pyttsx3 sapi5 engine cleanly on the SAPI STA thread."""
    import gc

    import pyttsx3

    active_engines = getattr(pyttsx3, "_activeEngines", None)
    if isinstance(active_engines, dict):
        active_engines.pop("sapi5", None)
    engine = pyttsx3.init(driverName="sapi5")
    try:
        yield engine
    finally:
        try:
            engine.stop()
            driver = getattr(getattr(engine, "proxy", None), "_driver", None)
            if driver is not None:
                advise = getattr(driver, "_advise", None)
                if advise is not None and hasattr(advise, "disconnect"):
                    try:
                        advise.disconnect()
                    except (OSError, RuntimeError, AttributeError):
                        pass
                    driver._advise = None
                if hasattr(driver, "destroy"):
                    driver.destroy()
                for attr in ("_event_sink", "_tts"):
                    if hasattr(driver, attr):
                        setattr(driver, attr, None)
        finally:
            active_engines = getattr(pyttsx3, "_activeEngines", None)
            if isinstance(active_engines, dict):
                active_engines.pop("sapi5", None)
            del engine
            gc.collect()
            try:
                import pythoncom  # type: ignore[import-not-found]

                pythoncom.PumpWaitingMessages()
            except (ImportError, OSError, RuntimeError):
                pass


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
    def inspect_installed_languages() -> tuple[str, ...]:
        """Return deduplicated supported base language codes on installed SAPI voices."""
        def _inspect() -> tuple[str, ...]:
            with _sapi_engine() as engine:
                voices = engine.getProperty("voices") or []
                seen: list[str] = []
                for voice in voices:
                    for code in _sapi_voice_languages(voice):
                        if code not in seen:
                            seen.append(code)
                return tuple(seen)

        return _run_on_sapi_sta(_inspect)

    @staticmethod
    def _select_voice(language: str) -> str:
        def _select() -> str:
            with _sapi_engine() as engine:
                voices = engine.getProperty("voices") or []
                for voice in voices:
                    if language in _sapi_voice_languages(voice):
                        return str(getattr(voice, "id", ""))
            raise UnsupportedTTSLanguageError(
                f"No installed Windows SAPI voice supports the requested language {language!r}."
            )

        return _run_on_sapi_sta(_select)

    @classmethod
    def _synthesize_sync(cls, text: str, language: str) -> tuple[bytes, int]:
        def _synth() -> bytes | None:
            with _sapi_engine() as engine:
                voices = engine.getProperty("voices") or []
                voice_id = next(
                    (str(getattr(v, "id", "")) for v in voices if language in _sapi_voice_languages(v)),
                    None,
                )
                if not voice_id:
                    return None
                with tempfile.TemporaryDirectory(prefix="anvaya-local-tts-") as directory:
                    audio_path = Path(directory) / "response.wav"
                    engine.setProperty("voice", voice_id)
                    engine.save_to_file(text, str(audio_path))
                    engine.runAndWait()
                    if not audio_path.is_file() or audio_path.stat().st_size < 44:
                        raise RuntimeError("Windows SAPI did not create an audio file.")
                    return audio_path.read_bytes()

        audio_bytes = _run_on_sapi_sta(_synth)
        if audio_bytes is None:
            raise UnsupportedTTSLanguageError(
                f"No installed Windows SAPI voice supports the requested language {language!r}."
            )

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

        spoken_text = prepare_text_for_speech(text.strip(), language=normalized_language) or text.strip()
        cancellation = threading.Event()
        self._active_cancellations.add(cancellation)
        try:
            try:
                audio_bytes, sample_rate = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._synthesize_sync,
                        spoken_text,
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


class AzureSpeechTTSProvider(TTSProvider):
    """Azure AI Speech neural TTS adapter (commercial SLA upgrade path; requires credentials)."""

    provider_name = "azure_speech"
    is_live_service = True

    def __init__(self, speech_key: str, speech_region: str) -> None:
        if not speech_key or not speech_region:
            raise ConfigurationError(
                "AZURE_SPEECH_KEY and AZURE_SPEECH_REGION are required for AzureSpeechTTSProvider. "
                "Set ANVAYA_TTS_PROVIDER=mock or edge_tts when Azure credentials are absent."
            )
        self._speech_key = speech_key
        self._speech_region = speech_region

    async def synthesize(
        self, text: str, *, language: str = "en"
    ) -> AsyncIterator[TTSAudioChunk]:
        raise NotImplementedError(
            "Azure AI Speech streaming synthesis requires configuring Azure Speech SDK credentials."
        )
        yield  # pragma: no cover

    async def cancel_active_synthesis(self) -> None:
        return None


def _mp3_bytes_to_wav(mp3_bytes: bytes) -> tuple[bytes, int]:
    """Decode Edge TTS MP3 bytes in memory to uncolored 24 kHz mono 16-bit PCM WAV."""
    if not mp3_bytes:
        raise RuntimeError("Edge TTS returned empty audio.")
    try:
        import av
    except ImportError as exc:
        raise ConfigurationError("PyAV ('av') is required for Edge TTS audio decoding.") from exc

    container = av.open(io.BytesIO(mp3_bytes), format="mp3")
    pcm = bytearray()
    try:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=24_000)
        for frame in container.decode(audio=0):
            for resampled in resampler.resample(frame):
                pcm.extend(bytes(resampled.planes[0]))
        for flushed in resampler.resample(None):
            pcm.extend(bytes(flushed.planes[0]))
    finally:
        container.close()

    if not pcm:
        raise RuntimeError("Edge TTS produced zero decoded PCM frames.")

    wav_out = io.BytesIO()
    with wave.open(wav_out, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(24_000)
        audio.writeframes(bytes(pcm))
    wav_bytes = wav_out.getvalue()
    if len(wav_bytes) <= 44:
        raise RuntimeError("Edge TTS WAV encoding produced an empty file.")
    return wav_bytes, 24_000


class EdgeTTSProvider(TTSProvider):
    """Optional free online Microsoft Edge Neural TTS supporting EN/HI/KN (non-offline)."""

    provider_name = "edge_tts"
    is_live_service = True

    def __init__(
        self,
        *,
        default_language: str = "en",
        timeout_seconds: float = 12.0,
        voice_overrides: dict[str, str] | None = None,
    ) -> None:
        if "edge_tts" not in sys.modules and importlib.util.find_spec("edge_tts") is None:
            raise ConfigurationError(
                "edge-tts is unavailable in this voice-agent environment. "
                "Install optional local-voice dependencies before selecting ANVAYA_TTS_PROVIDER=edge_tts."
            )
        if "av" not in sys.modules and importlib.util.find_spec("av") is None:
            raise ConfigurationError(
                "PyAV ('av') is unavailable in this voice-agent environment."
            )
        if not 0 < timeout_seconds <= 120:
            raise ConfigurationError("ANVAYA_LOCAL_TTS_TIMEOUT_SECONDS must be between 1 and 120.")
        self._default_language = base_language_code(default_language)
        self._timeout_seconds = timeout_seconds
        self._voices = {**EDGE_TTS_VOICES, **(voice_overrides or {})}
        self._active_cancellations: set[threading.Event] = set()

    @property
    def default_language(self) -> str:
        return self._default_language

    @property
    def timeout_seconds(self) -> float:
        return self._timeout_seconds

    async def synthesize(
        self, text: str, *, language: str = "en"
    ) -> AsyncIterator[TTSAudioChunk]:
        raw_lang = (language or self._default_language).strip().lower()
        base_lang = base_language_code(raw_lang)
        voice_name = self._voices.get(raw_lang) or self._voices.get(base_lang)
        if not voice_name:
            raise UnsupportedTTSLanguageError(
                f"No Edge neural voice configured for language {language!r}."
            )
        cleaned = text.strip()
        if not cleaned or len(cleaned) > 4_000:
            raise ValueError("Edge TTS text must contain 1 to 4000 characters.")

        normalized_text = prepare_text_for_speech(
            cleaned,
            language=raw_lang,
            transliterate_hinglish=("Multilingual" not in voice_name),
        ) or cleaned
        segments = segment_speech_sentences(normalized_text)
        rate = _EDGE_RATE_BY_LANG.get(raw_lang, _EDGE_RATE_BY_LANG.get(base_lang, "+0%"))

        import edge_tts

        cancellation = threading.Event()
        self._active_cancellations.add(cancellation)
        try:
            for segment in segments:
                if cancellation.is_set():
                    return

                async def _collect_mp3(phrase: str = segment) -> bytes:
                    communicator = edge_tts.Communicate(
                        phrase,
                        voice=voice_name,
                        rate=rate,
                        connect_timeout=max(2, min(10, int(self._timeout_seconds))),
                        receive_timeout=max(3, min(30, int(self._timeout_seconds))),
                    )
                    chunks = bytearray()
                    async for item in communicator.stream():
                        if cancellation.is_set():
                            return b""
                        if item.get("type") == "audio":
                            data = item.get("data")
                            if isinstance(data, (bytes, bytearray)):
                                chunks.extend(data)
                    return bytes(chunks)

                try:
                    mp3_bytes = await asyncio.wait_for(_collect_mp3(), timeout=self._timeout_seconds)
                except TimeoutError as exc:
                    raise TimeoutError("Edge neural TTS request timed out.") from exc
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    raise RuntimeError(
                        f"Edge neural TTS failed ({type(exc).__name__})."
                    ) from exc

                if cancellation.is_set():
                    return
                wav_bytes, sample_rate = await asyncio.to_thread(_mp3_bytes_to_wav, mp3_bytes)
                if cancellation.is_set():
                    return
                yield TTSAudioChunk(
                    audio_bytes=wav_bytes,
                    sample_rate_hz=sample_rate,
                    text_spoken=segment,
                    language=base_lang,
                    is_mock=False,
                )
        finally:
            self._active_cancellations.discard(cancellation)

    async def cancel_active_synthesis(self) -> None:
        for cancellation in tuple(self._active_cancellations):
            cancellation.set()

    async def aclose(self) -> None:
        await self.cancel_active_synthesis()

