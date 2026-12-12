"""Factory for constructing STT, TTS, and LLM providers from VoiceAgentConfig."""

from __future__ import annotations

from dataclasses import dataclass

from anvaya_voice.config import ConfigurationError, VoiceAgentConfig
from anvaya_voice.providers.base import LLMProvider, STTProvider, TTSProvider
from anvaya_voice.providers.llm import (
    GeminiLLMProvider,
    MockLLMProvider,
    OllamaLLMProvider,
)
from anvaya_voice.providers.stt import (
    DeepgramSTTProvider,
    FasterWhisperSTTProvider,
    GoogleSTTProvider,
    MockSTTProvider,
)
from anvaya_voice.providers.tts import (
    AzureSpeechTTSProvider,
    CartesiaTTSProvider,
    EdgeTTSProvider,
    ElevenLabsTTSProvider,
    GoogleTTSProvider,
    MockTTSProvider,
    WindowsSapiTTSProvider,
)


@dataclass(frozen=True)
class ProviderBundle:
    stt: STTProvider
    tts: TTSProvider
    llm: LLMProvider


def build_providers(config: VoiceAgentConfig, *, allow_mock_llm: bool = True) -> ProviderBundle:
    """Instantiate configured STT, TTS, and LLM providers without hardcoded secrets."""
    if config.mode != "livekit" and config.backend.mode != "mock" and (
        config.speech.stt_provider == "faster_whisper"
        or config.speech.tts_provider == "windows_sapi"
        or config.llm.provider == "ollama"
    ):
        raise ConfigurationError(
            "Local voice providers require ANVAYA_BACKEND_MODE=mock outside the LiveKit worker."
        )
    stt = _build_stt(config)
    tts = _build_tts(config)
    llm = _build_llm(config, allow_mock_llm=allow_mock_llm)
    return ProviderBundle(stt=stt, tts=tts, llm=llm)


def _build_stt(config: VoiceAgentConfig) -> STTProvider:
    name = config.speech.stt_provider
    if name == "mock":
        return MockSTTProvider()
    if name == "deepgram":
        return DeepgramSTTProvider(api_key=config.speech.deepgram_api_key)
    if name == "google":
        return GoogleSTTProvider(credentials_path=config.speech.google_credentials_path)
    if name == "faster_whisper":
        return FasterWhisperSTTProvider(
            model_name=config.speech.local_stt_model,
            compute_type=config.speech.local_stt_compute_type,
            timeout_seconds=config.speech.local_stt_timeout_seconds,
        )
    raise ConfigurationError(f"Unsupported ANVAYA_STT_PROVIDER: {name!r}")


def _build_tts(config: VoiceAgentConfig) -> TTSProvider:
    name = config.speech.tts_provider
    if name == "mock":
        return MockTTSProvider()
    if name == "cartesia":
        return CartesiaTTSProvider(api_key=config.speech.cartesia_api_key)
    if name == "elevenlabs":
        return ElevenLabsTTSProvider(api_key=config.speech.elevenlabs_api_key)
    if name == "google":
        return GoogleTTSProvider(credentials_path=config.speech.google_credentials_path)
    if name in {"azure", "azure_speech"}:
        return AzureSpeechTTSProvider(
            speech_key=config.speech.azure_speech_key,
            speech_region=config.speech.azure_speech_region,
        )
    if name == "windows_sapi":
        return WindowsSapiTTSProvider(
            default_language=config.speech.local_tts_language,
            timeout_seconds=config.speech.local_tts_timeout_seconds,
        )
    if name == "edge_tts":
        return EdgeTTSProvider(
            default_language=config.speech.local_tts_language,
            timeout_seconds=min(30.0, config.speech.local_tts_timeout_seconds),
        )
    raise ConfigurationError(f"Unsupported ANVAYA_TTS_PROVIDER: {name!r}")


def _build_llm(config: VoiceAgentConfig, *, allow_mock_llm: bool) -> LLMProvider:
    provider = config.llm.provider
    if provider == "auto":
        provider = (
            "gemini"
            if config.mode == "livekit" and config.gemini.is_configured
            else "mock"
        )
    if provider == "ollama":
        return OllamaLLMProvider(config.llm)
    if provider == "gemini":
        config.gemini.require_configured()
        return GeminiLLMProvider(api_key=config.gemini.api_key, model=config.gemini.model)
    if provider == "mock" and allow_mock_llm and config.mode != "livekit":
        return MockLLMProvider()
    if provider == "mock":
        raise ConfigurationError("Mock LLM providers cannot be selected in live mode.")
    raise ConfigurationError(f"Unsupported ANVAYA_LLM_PROVIDER: {provider!r}")

