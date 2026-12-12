"""Speech-to-Text (STT) provider adapters and local mock."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import math
import os
import re
import threading
import wave
from pathlib import Path
from typing import Any

import numpy as np

from anvaya_voice.config import ConfigurationError
from anvaya_voice.providers.base import STTProvider, STTTranscript


def _resolve_cached_whisper_model(model_name: str) -> Path:
    model_path = Path(model_name).expanduser()
    if model_path.is_dir():
        if (model_path / "model.bin").is_file():
            return model_path.resolve()
        raise ConfigurationError("The configured local Whisper directory has no model.bin.")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", model_name):
        raise ConfigurationError("ANVAYA_LOCAL_STT_MODEL must be a model name or local model directory.")

    cache_value = os.environ.get("HF_HUB_CACHE")
    if cache_value:
        cache_root = Path(cache_value).expanduser()
    elif os.environ.get("HF_HOME"):
        cache_root = Path(os.environ["HF_HOME"]).expanduser() / "hub"
    else:
        cache_root = Path.home() / ".cache" / "huggingface" / "hub"
    snapshots = (
        cache_root
        / f"models--Systran--faster-whisper-{model_name}"
        / "snapshots"
    )
    if snapshots.is_dir():
        cached_models = [
            path
            for path in snapshots.iterdir()
            if path.is_dir() and (path / "model.bin").is_file()
        ]
        if cached_models:
            return max(cached_models, key=lambda path: path.stat().st_mtime).resolve()
    raise ConfigurationError(
        f"Local faster-whisper model {model_name!r} is not cached; model downloads are disabled."
    )


def _normalize_local_stt_language(language: str | None) -> str | None:
    if language is None or language.strip().lower() in {"", "auto"}:
        return None
    normalized = language.strip().lower()
    if normalized == "hinglish":
        return "hi"
    if normalized == "kanglish":
        return "kn"
    if normalized not in {"en", "hi", "kn"}:
        raise ValueError("Local Whisper supports only en, hi, kn, or auto language hints.")
    return normalized


def _validate_wav_audio(audio_bytes: bytes) -> None:
    if not audio_bytes or len(audio_bytes) > 12 * 1024 * 1024:
        raise ValueError("Audio must be non-empty and no larger than 12 MB.")
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as audio:
            channels = audio.getnchannels()
            sample_width = audio.getsampwidth()
            sample_rate = audio.getframerate()
            frame_count = audio.getnframes()
            compression = audio.getcomptype()
    except (EOFError, wave.Error) as exc:
        raise ValueError("Local faster-whisper accepts PCM WAV audio only.") from exc
    if (
        channels not in {1, 2}
        or sample_width != 2
        or not 8_000 <= sample_rate <= 48_000
        or frame_count <= 0
        or compression != "NONE"
    ):
        raise ValueError(
            "Audio must be mono or stereo, 16-bit PCM WAV between 8 and 48 kHz."
        )


def _wav_bytes_to_float32_16k_mono(audio_bytes: bytes) -> np.ndarray:
    """Decode validated 16-bit PCM WAV directly to 16 kHz mono float32 without PyAV."""
    _validate_wav_audio(audio_bytes)
    with wave.open(io.BytesIO(audio_bytes), "rb") as audio:
        channels = audio.getnchannels()
        sample_rate = audio.getframerate()
        frame_count = audio.getnframes()
        pcm = audio.readframes(frame_count)
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
    if channels == 2:
        samples = samples.reshape(-1, 2).mean(axis=1)
    if sample_rate == 16_000 or len(samples) == 0:
        return np.ascontiguousarray(samples, dtype=np.float32)
    try:
        from livekit import rtc

        mono_i16 = np.clip(samples * 32767.0, -32768.0, 32767.0).astype("<i2")
        frame = rtc.AudioFrame(
            data=mono_i16.tobytes(),
            sample_rate=sample_rate,
            num_channels=1,
            samples_per_channel=len(mono_i16),
        )
        resampler = rtc.AudioResampler(input_rate=sample_rate, output_rate=16_000, num_channels=1)
        out_frames = resampler.push(frame)
        out_frames.extend(resampler.flush())
        resampled_pcm = b"".join(bytes(f.data) for f in out_frames)
        return np.ascontiguousarray(
            np.frombuffer(resampled_pcm, dtype="<i2").astype(np.float32) / 32768.0,
            dtype=np.float32,
        )
    except ImportError:
        target_len = max(1, int(round(len(samples) * 16_000 / sample_rate)))
        positions = np.linspace(0, len(samples) - 1, num=target_len, dtype=np.float64)
        return np.ascontiguousarray(
            np.interp(positions, np.arange(len(samples)), samples),
            dtype=np.float32,
        )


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


class FasterWhisperSTTProvider(STTProvider):
    """Final-transcript local STT using a cached CPU faster-whisper model."""

    provider_name = "faster_whisper_local"
    is_live_service = False

    def __init__(
        self,
        *,
        model_name: str,
        compute_type: str = "int8",
        timeout_seconds: float = 45.0,
    ) -> None:
        if model_name.strip().lower().endswith(".en"):
            raise ConfigurationError(
                "English-only faster-whisper models cannot recognize Hindi or Kannada; "
                "select a multilingual model such as 'tiny' or 'base'."
            )
        if importlib.util.find_spec("faster_whisper") is None:
            raise ConfigurationError(
                "faster-whisper is unavailable in this voice-agent environment. "
                "Install the existing optional local-voice dependencies before selecting "
                "ANVAYA_STT_PROVIDER=faster_whisper."
            )
        if not 0 < timeout_seconds <= 600:
            raise ConfigurationError("ANVAYA_LOCAL_STT_TIMEOUT_SECONDS must be between 1 and 600.")
        if compute_type not in {"auto", "float32", "float16", "int8", "int8_float16", "int8_float32"}:
            raise ConfigurationError("ANVAYA_LOCAL_STT_COMPUTE_TYPE is not supported.")
        self._model_name = model_name
        self._model_path = _resolve_cached_whisper_model(model_name)
        self._compute_type = compute_type
        self._timeout_seconds = timeout_seconds
        self._model: Any | None = None
        self._model_lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def timeout_seconds(self) -> float:
        return self._timeout_seconds

    def _load_model(self) -> Any:
        with self._model_lock:
            if self._model is None:
                from faster_whisper import WhisperModel

                self._model = WhisperModel(
                    str(self._model_path),
                    device="cpu",
                    compute_type=self._compute_type,
                    cpu_threads=4,
                    num_workers=1,
                )
            return self._model

    _WHISPER_INITIAL_PROMPTS: dict[str, str] = {
        "en": "Anvaya Hospital reception. Cardiology, General Medicine, Orthopedics, appointment.",
        "hi": "नमस्ते, अन्वया अस्पताल। डॉक्टर से मिलना है, कार्डियोलॉजी, सीने में दर्द, सांस लेने में तकलीफ।",
    }

    def _transcribe_sync(
        self, audio_bytes: bytes, language: str | None
    ) -> tuple[str, str | None, float | None]:
        audio_array = _wav_bytes_to_float32_16k_mono(audio_bytes)
        model = self._load_model()
        transcribe_kwargs: dict[str, Any] = {
            "language": language,
            "beam_size": 1,
            "vad_filter": True,
            "condition_on_previous_text": False,
        }
        # Guide Devanagari/English vocabulary cleanly; avoid Kannada initial_prompt (triggers slow CPU loops).
        prompt = self._WHISPER_INITIAL_PROMPTS.get(language or "")
        if prompt:
            transcribe_kwargs["initial_prompt"] = prompt
        segments, info = model.transcribe(audio_array, **transcribe_kwargs)
        segment_list = list(segments)
        text = " ".join(segment.text.strip() for segment in segment_list).strip()
        log_probabilities = [
            float(segment.avg_logprob)
            for segment in segment_list
            if getattr(segment, "avg_logprob", None) is not None
        ]
        confidence = (
            math.exp(min(0.0, sum(log_probabilities) / len(log_probabilities)))
            if log_probabilities
            else 0.0
        )
        detected_lang = getattr(info, "language", None)
        if (language == "kn" or detected_lang == "kn") and not re.search(r"[\u0C80-\u0CFF]", text):
            confidence = min(confidence, 0.2)
        return text, detected_lang, confidence

    async def transcribe_audio(
        self, audio_bytes: bytes, *, language_hint: str | None = None
    ) -> STTTranscript:
        language = _normalize_local_stt_language(language_hint)
        try:
            text, detected_language, confidence = await asyncio.wait_for(
                asyncio.to_thread(self._transcribe_sync, audio_bytes, language),
                timeout=self._timeout_seconds,
            )
        except TimeoutError as exc:
            raise TimeoutError(
                "Local Whisper transcription timed out; the in-progress native inference "
                "thread will finish before releasing its resources."
            ) from exc
        except (OSError, RuntimeError, ValueError) as exc:
            raise RuntimeError(
                f"Local Whisper transcription failed ({type(exc).__name__})."
            ) from exc
        return STTTranscript(
            text=text,
            language_hint=detected_language or language or "auto",
            confidence=confidence,
            is_final=True,
            is_mock=False,
        )

