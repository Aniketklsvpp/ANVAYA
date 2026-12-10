"""Optional, CPU-compatible local speech adapters with truthful per-language capability reporting."""

import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.receptionist.language import SUPPORTED_STT_HINTS, normalize_base_language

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
            segments, info = model.transcribe(
                str(audio_path),
                language=whisper_language,
                beam_size=1,
                vad_filter=True,
                condition_on_previous_text=False,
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


def inspect_installed_sapi_voices() -> list[InstalledVoice]:
    """Inspect Windows SAPI installed voices dynamically without assuming language support."""
    import pyttsx3

    engine = pyttsx3.init(driverName="sapi5")
    try:
        voices = engine.getProperty("voices") or []
        return [
            InstalledVoice(
                voice_id=str(getattr(v, "id", "")),
                name=str(getattr(v, "name", "")),
                language_codes=_match_voice_languages(v),
            )
            for v in voices
        ]
    finally:
        engine.stop()


def get_tts_language_availability() -> dict[str, bool]:
    """Return honest per-language TTS readiness (True only when a matching voice is installed)."""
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


def synthesize_local_speech(text: str, *, language: str = "en") -> bytes:
    """Synthesize WAV speech only if a compatible local SAPI voice is actually installed."""
    import pyttsx3

    base_lang = normalize_base_language(language)
    voices = inspect_installed_sapi_voices()
    matching_voice = next((v for v in voices if base_lang in v.language_codes), None)
    if matching_voice is None:
        raise UnsupportedTTSLanguageError(
            f"No local Windows speech voice is installed for '{base_lang}'. The written response remains available."
        )

    with tempfile.TemporaryDirectory(prefix="anvaya-tts-") as directory:
        audio_path = Path(directory) / "response.wav"
        engine = pyttsx3.init(driverName="sapi5")
        try:
            engine.setProperty("voice", matching_voice.voice_id)
            engine.save_to_file(text, str(audio_path))
            engine.runAndWait()
        finally:
            engine.stop()
        if not audio_path.is_file() or audio_path.stat().st_size < 44:
            raise RuntimeError("The installed Windows speech engine did not create audio.")
        return audio_path.read_bytes()
