"""Factory for constructing STT, TTS, and LLM providers from VoiceAgentConfig."""

from __future__ import annotations

from dataclasses import dataclass

from anvaya_voice.config import ConfigurationError, VoiceAgentConfig
from anvaya_voice.providers.base import LLMProvider, STTProvider, TTSProvider
from anvaya_voice.providers.llm import GeminiLLMProvider, MockLLMProvider
from anvaya_voice.providers.stt import DeepgramSTTProvider, GoogleSTTProvider, MockSTTProvider
from anvaya_voice.providers.tts import (
    CartesiaTTSProvider,
    ElevenLabsTTSProvider,
    GoogleTTSProvider,
    MockTTSProvider,
)


@dataclass(frozen=True)
class ProviderBundle:
    stt: STTProvider
    tts: TTSProvider
    llm: LLMProvider


def build_providers(config: VoiceAgentConfig, *, allow_mock_llm: bool = True) -> ProviderBundle:
    """Instantiate configured STT, TTS, and LLM providers without hardcoded secrets."""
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
    raise ConfigurationError(f"Unsupported ANVAYA_TTS_PROVIDER: {name!r}")


def _build_llm(config: VoiceAgentConfig, *, allow_mock_llm: bool) -> LLMProvider:
    if config.gemini.is_configured:
        return GeminiLLMProvider(api_key=config.gemini.api_key, model=config.gemini.model)
    if allow_mock_llm and config.mode == "local_mock":
        return MockLLMProvider()
    config.gemini.require_configured()
    return MockLLMProvider()  # unreachable

