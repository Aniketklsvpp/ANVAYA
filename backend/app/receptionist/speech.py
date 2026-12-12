"""Speech adapters (Windows SAPI offline fallback + configurable neural TTS with audio leveling)."""

import asyncio
import io
import tempfile
import threading
import time
import wave
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, TypeVar

from app.core.config import Settings
from app.receptionist.language import (
    SUPPORTED_STT_HINTS,
    normalize_base_language,
    normalize_call_language,
)
from app.receptionist.speech_text import prepare_text_for_speech

_MIME_TO_EXTENSION: dict[str, str] = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/mp4": ".mp4",
}


class UnsupportedTTSLanguageError(RuntimeError):
    """Raised when local Windows SAPI has no installed voice for the requested language."""


@dataclass(frozen=True)
class InstalledVoice:
    voice_id: str
    name: str
    language_codes: tuple[str, ...]


def validate_audio_extension(content_type: str | None) -> str:
    """Validate uploaded audio MIME type and return a fixed safe file extension."""
    cleaned = (content_type or "").split(";", maxsplit=1)[0].strip().lower()
    ext = _MIME_TO_EXTENSION.get(cleaned)
    if ext is None:
        raise ValueError("Unsupported audio format.")
    return ext


def normalize_stt_language_hint(language: str | None) -> str | None:
    """Validate STT language hint cleanly, keeping en/hi/kn explicit and auto -> None."""
    if language is None:
        return None
    cleaned = language.strip().lower()
    if cleaned in {"", "auto"}:
        return None
    if cleaned == "hinglish":
        return "hi"
    if cleaned == "kanglish":
        return "kn"
    if cleaned not in SUPPORTED_STT_HINTS:
        raise ValueError(
            f"Unsupported speech recognition language '{language}'. Supported: en, hi, kn, auto."
        )
    return cleaned


@lru_cache(maxsize=2)
def _whisper_model(model_name: str, compute_type: str):
    from faster_whisper import WhisperModel

    return WhisperModel(
        model_name,
        device="cpu",
        compute_type=compute_type,
        cpu_threads=4,
        num_workers=1,
    )


def transcribe_local_audio(
    audio_bytes: bytes,
    *,
    language: str | None,
    settings: Settings,
    file_extension: str = ".webm",
) -> tuple[str, str | None]:
    """Transcribe local audio buffer with validated Whisper hint (en/hi/kn or auto)."""
    if settings.local_stt_model.strip().lower().endswith(".en"):
        raise ValueError(
            "English-only faster-whisper models cannot recognize Hindi or Kannada; "
            "select a multilingual model such as 'tiny' or 'base'."
        )
    whisper_language = normalize_stt_language_hint(language)
    safe_suffix = file_extension if file_extension in set(_MIME_TO_EXTENSION.values()) else ".webm"
    model = _whisper_model(settings.local_stt_model, settings.local_stt_compute_type)
    with tempfile.TemporaryDirectory(prefix="anvaya-stt-") as directory:
        audio_path = Path(directory) / f"recording{safe_suffix}"
        audio_path.write_bytes(audio_bytes)
        try:
            initial_prompts = {
                "en": "Anvaya Hospital reception. Cardiology, General Medicine, Orthopedics, appointment.",
                "hi": "नमस्ते, अन्वया अस्पताल। डॉक्टर से मिलना है, कार्डियोलॉजी, सीने में दर्द, सांस लेने में तकलीफ।",
            }
            transcribe_kwargs: dict[str, Any] = {
                "language": whisper_language,
                "beam_size": 1,
                "vad_filter": True,
                "condition_on_previous_text": False,
            }
            if whisper_language in initial_prompts:
                transcribe_kwargs["initial_prompt"] = initial_prompts[whisper_language]
            segments, info = model.transcribe(
                str(audio_path),
                **transcribe_kwargs,
            )
            text = " ".join(segment.text.strip() for segment in segments).strip()
        except ValueError:
            raise
        except Exception as exc:
            if type(exc).__module__.startswith("av"):
                raise ValueError(
                    "The uploaded audio recording could not be decoded. Please record again or type your message."
                ) from exc
            raise RuntimeError("Local speech transcription failed.") from exc
    return text, getattr(info, "language", None)


def _match_voice_languages(voice: Any) -> tuple[str, ...]:
    """Map pyttsx3 voice metadata strictly to base languages (en, hi, kn)."""
    raw_langs = getattr(voice, "languages", None) or []
    decoded: list[str] = []
    for item in raw_langs:
        if isinstance(item, bytes):
            decoded.append(item.decode("utf-8", errors="ignore").lower())
        else:
            decoded.append(str(item).lower())
    name_id = f"{getattr(voice, 'name', '')} {getattr(voice, 'id', '')}".lower()

    matched: list[str] = []
    if any(code.startswith("en") or "en-" in code or "en_" in code for code in decoded) or "english" in name_id:
        matched.append("en")
    if any(code.startswith("hi") or "hi-" in code or "hi_" in code for code in decoded) or "hindi" in name_id:
        matched.append("hi")
    if any(code.startswith("kn") or "kn-" in code or "kn_" in code for code in decoded) or "kannada" in name_id:
        matched.append("kn")
    return tuple(matched)


_T = TypeVar("_T")
_SAPI_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="anvaya-sapi-sta")
_SAPI_STA_THREAD_IDS: set[int] = set()


def _run_on_sapi_sta(fn: Callable[[], _T]) -> _T:
    """Execute Windows SAPI5 COM operations on one dedicated STA worker thread."""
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
def _sapi_engine() -> Iterator[Any]:
    """Create and dispose a clean pyttsx3 sapi5 engine on the active SAPI STA thread."""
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


def _inspect_voices_sync() -> list[InstalledVoice]:
    with _sapi_engine() as engine:
        voices = engine.getProperty("voices") or []
        return [
            InstalledVoice(
                voice_id=str(getattr(v, "id", "")),
                name=str(getattr(v, "name", "")),
                language_codes=_match_voice_languages(v),
            )
            for v in voices
        ]


def inspect_installed_sapi_voices() -> list[InstalledVoice]:
    """Inspect Windows SAPI installed voices dynamically without assuming language support."""
    return _run_on_sapi_sta(_inspect_voices_sync)


def get_tts_language_availability() -> dict[str, bool]:
    """Return honest per-language local SAPI readiness (True only when a matching voice is installed)."""
    availability = {"en": False, "hi": False, "kn": False}
    try:
        voices = inspect_installed_sapi_voices()
    except (ImportError, OSError, RuntimeError):
        return availability
    for voice in voices:
        for code in voice.language_codes:
            if code in availability:
                availability[code] = True
    return availability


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
_EDGE_PROBE_TTL_SECONDS = 60.0
_edge_probe_cache: tuple[float, dict[str, bool]] | None = None


def reset_edge_tts_probe_cache() -> None:
    """Clear the cached Edge TTS voice reachability result (used by tests)."""
    global _edge_probe_cache
    _edge_probe_cache = None


def _mp3_bytes_to_wav(mp3_bytes: bytes) -> bytes:
    """Decode Edge TTS MP3 audio in-memory to uncolored 24 kHz mono 16-bit PCM WAV."""
    if not mp3_bytes:
        raise RuntimeError("Edge TTS returned empty audio.")
    import av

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
    with wave.open(wav_out, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(24_000)
        wav_file.writeframes(bytes(pcm))
    wav_bytes = wav_out.getvalue()
    if len(wav_bytes) <= 44:
        raise RuntimeError("Decoded Edge TTS WAV header/payload is empty.")
    return wav_bytes


def _configured_edge_voices(settings: Settings | None = None) -> dict[str, str]:
    if settings is None:
        return dict(EDGE_TTS_VOICES)
    return {
        "en": settings.local_tts_edge_voice_en or EDGE_TTS_VOICES["en"],
        "hi": settings.local_tts_edge_voice_hi or EDGE_TTS_VOICES["hi"],
        "kn": settings.local_tts_edge_voice_kn or EDGE_TTS_VOICES["kn"],
        "hinglish": settings.local_tts_edge_voice_hinglish or EDGE_TTS_VOICES["hinglish"],
    }


async def probe_edge_tts_voices(
    *,
    timeout_seconds: float = 5.0,
    settings: Settings | None = None,
) -> dict[str, bool]:
    """Probe live Microsoft Edge neural voice availability using a bounded cache & timeout."""
    global _edge_probe_cache
    now = time.monotonic()
    if _edge_probe_cache is not None and now < _edge_probe_cache[0]:
        return dict(_edge_probe_cache[1])

    availability = {"en": False, "hi": False, "kn": False}
    try:
        from aiohttp import ClientError  # type: ignore[import-not-found]
    except ImportError:
        ClientError = OSError  # type: ignore[assignment,misc]
    voices_map = _configured_edge_voices(settings)
    try:
        import edge_tts

        voices = await asyncio.wait_for(edge_tts.list_voices(), timeout=timeout_seconds)
        short_names = {
            str(v.get("ShortName", ""))
            for v in voices
            if isinstance(v, dict)
        }
        availability = {
            lang: (
                voices_map[lang] in short_names
                or (lang == "en" and "en-IN-NeerjaNeural" in short_names)
            )
            for lang in ("en", "hi", "kn")
        }
    except (ImportError, OSError, TimeoutError, ValueError, RuntimeError, ClientError):
        availability = {"en": False, "hi": False, "kn": False}

    _edge_probe_cache = (now + _EDGE_PROBE_TTL_SECONDS, dict(availability))
    return dict(availability)


async def get_tts_capabilities_async(
    *,
    settings: Settings | None = None,
) -> tuple[dict[str, bool], str]:
    """Return honest per-language TTS capabilities across configured neural & offline providers."""
    provider = (settings.local_tts_provider if settings else "auto").strip().lower()
    if provider == "elevenlabs":
        if settings and settings.elevenlabs_api_key.strip():
            return {"en": True, "hi": True, "kn": False}, "ElevenLabs (cloud; API key configured)"
        return {"en": False, "hi": False, "kn": False}, "ElevenLabs (unconfigured; ELEVENLABS_API_KEY missing)"
    if provider == "google_cloud":
        if settings and settings.google_application_credentials.strip():
            return {"en": True, "hi": True, "kn": True}, "Google Cloud TTS (credentials configured)"
        return {"en": False, "hi": False, "kn": False}, "Google Cloud TTS (unconfigured; credentials missing)"
    if provider == "azure_speech":
        if settings and settings.azure_speech_key.strip() and settings.azure_speech_region.strip():
            return {"en": True, "hi": True, "kn": True}, "Azure AI Speech (credentials configured)"
        return {"en": False, "hi": False, "kn": False}, "Azure AI Speech (unconfigured; credentials missing)"

    sapi_avail = await asyncio.to_thread(get_tts_language_availability)
    edge_enabled = bool(settings is not None and settings.local_tts_edge_enabled)
    if provider == "windows_sapi" or not edge_enabled:
        return sapi_avail, "Windows SAPI (offline only)"

    timeout = min(5.0, float(settings.local_tts_edge_timeout_seconds)) if settings else 5.0
    edge_avail = await probe_edge_tts_voices(timeout_seconds=timeout, settings=settings)
    allow_sapi = bool(settings is not None and settings.local_tts_allow_sapi_fallback)
    combined = {
        lang: bool(edge_avail.get(lang, False) or (allow_sapi and sapi_avail.get(lang, False)))
        for lang in ("en", "hi", "kn")
    }
    if any(edge_avail.values()):
        label = (
            "Edge Neural en-IN/hi-IN/kn-IN (online) + SAPI fallback (en)"
            if allow_sapi
            else "Edge Neural en-IN/hi-IN/kn-IN (online)"
        )
        return combined, label
    if allow_sapi and any(sapi_avail.values()):
        return combined, "Windows SAPI fallback (Edge Neural unreachable)"
    return {"en": False, "hi": False, "kn": False}, "Edge Neural unreachable (online speech unavailable)"


async def synthesize_edge_speech_async(
    text: str,
    *,
    language: str = "en",
    timeout_seconds: float = 12.0,
    settings: Settings | None = None,
) -> tuple[bytes, str]:
    """Synthesize leveled WAV audio via Edge Neural TTS without persisting audio to disk."""
    call_lang = normalize_call_language(language)
    base_lang = normalize_base_language(call_lang)
    voices_map = _configured_edge_voices(settings)
    voice_name = voices_map.get(call_lang) or voices_map.get(base_lang)
    if not voice_name:
        raise UnsupportedTTSLanguageError(
            f"No Edge neural voice configured for '{base_lang}'."
        )

    try:
        import edge_tts
    except ImportError as exc:
        raise UnsupportedTTSLanguageError(
            f"No speech voice available for '{base_lang}'; edge-tts is not installed."
        ) from exc

    spoken_text = prepare_text_for_speech(
        text,
        language=call_lang,
        transliterate_hinglish=("Multilingual" not in voice_name),
    )
    if not spoken_text:
        raise ValueError("Speech text must not be empty.")
    rate = _EDGE_RATE_BY_LANG.get(call_lang, "+0%")

    async def _collect_mp3() -> bytes:
        communicator = edge_tts.Communicate(
            spoken_text,
            voice=voice_name,
            rate=rate,
            connect_timeout=max(2, min(10, int(timeout_seconds))),
            receive_timeout=max(3, min(30, int(timeout_seconds))),
        )
        chunks = bytearray()
        async for item in communicator.stream():
            if item.get("type") == "audio":
                data = item.get("data")
                if isinstance(data, (bytes, bytearray)):
                    chunks.extend(data)
        return bytes(chunks)

    try:
        mp3_bytes = await asyncio.wait_for(_collect_mp3(), timeout=timeout_seconds)
    except TimeoutError as exc:
        raise RuntimeError("Optional Edge neural TTS timed out.") from exc
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        raise RuntimeError(
            f"Optional Edge neural TTS failed ({type(exc).__name__})."
        ) from exc

    wav_bytes = await asyncio.to_thread(_mp3_bytes_to_wav, mp3_bytes)
    return wav_bytes, voice_name


def synthesize_local_speech(text: str, *, language: str = "en") -> bytes:
    """Synthesize WAV speech only if a compatible local SAPI voice is actually installed."""
    call_lang = normalize_call_language(language)
    base_lang = normalize_base_language(call_lang)
    spoken_text = prepare_text_for_speech(text, language=call_lang) or text.strip()

    def _synth() -> bytes:
        voices = _inspect_voices_sync()
        matching_voice = next((v for v in voices if base_lang in v.language_codes), None)
        if matching_voice is None:
            raise UnsupportedTTSLanguageError(
                f"No local Windows speech voice is installed for '{base_lang}'. The written response remains available."
            )

        with tempfile.TemporaryDirectory(prefix="anvaya-tts-") as directory:
            audio_path = Path(directory) / "response.wav"
            with _sapi_engine() as engine:
                engine.setProperty("voice", matching_voice.voice_id)
                engine.save_to_file(spoken_text, str(audio_path))
                engine.runAndWait()
            if not audio_path.is_file() or audio_path.stat().st_size < 44:
                raise RuntimeError("The installed Windows speech engine did not create audio.")
            return audio_path.read_bytes()

    return _run_on_sapi_sta(_synth)


async def synthesize_speech_async(
    text: str,
    *,
    language: str = "en",
    settings: Settings,
    local_synthesizer: Callable[..., bytes] | None = None,
) -> tuple[bytes, str]:
    """Route speech synthesis cleanly according to configured TTS strategy without silent robotic fallback."""
    call_lang = normalize_call_language(language)
    base_lang = normalize_base_language(call_lang)
    provider = settings.local_tts_provider.strip().lower()
    local_fn = local_synthesizer or synthesize_local_speech

    if provider in {"elevenlabs", "google_cloud", "azure_speech"}:
        raise UnsupportedTTSLanguageError(
            f"TTS provider '{provider}' requires configured cloud API credentials before use."
        )

    if provider == "windows_sapi" or not settings.local_tts_edge_enabled:
        wav_bytes = await asyncio.to_thread(local_fn, text, language=call_lang)
        return wav_bytes, "windows_sapi"

    try:
        return await synthesize_edge_speech_async(
            text,
            language=call_lang,
            timeout_seconds=settings.local_tts_edge_timeout_seconds,
            settings=settings,
        )
    except (UnsupportedTTSLanguageError, ImportError, OSError, RuntimeError) as edge_exc:
        if settings.local_tts_allow_sapi_fallback and base_lang == "en":
            wav_bytes = await asyncio.to_thread(local_fn, text, language=call_lang)
            return wav_bytes, "windows_sapi"
        raise UnsupportedTTSLanguageError(
            f"Natural neural speech for '{call_lang}' is currently unavailable ({type(edge_exc).__name__})."
        ) from edge_exc
