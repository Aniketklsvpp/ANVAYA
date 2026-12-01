"""Tests for provider abstractions, environment config, and mock boundaries."""

import asyncio
import pytest

from anvaya_voice.config import ConfigurationError, VoiceAgentConfig
from anvaya_voice.providers import (
    CartesiaTTSProvider,
    DeepgramSTTProvider,
    ElevenLabsTTSProvider,
    GeminiLLMProvider,
    GoogleSTTProvider,
    GoogleTTSProvider,
    MockLLMProvider,
    MockSTTProvider,
    MockTTSProvider,
    build_providers,
)


def test_mock_providers_never_claim_live_service() -> None:
    stt = MockSTTProvider()
    tts = MockTTSProvider()
    llm = MockLLMProvider()

    assert stt.is_live_service is False
    assert tts.is_live_service is False
    assert llm.is_live_service is False

    transcript = asyncio.run(stt.transcribe_audio(b"hello"))
    assert transcript.is_mock is True
    assert transcript.text == "hello"


def test_live_providers_require_credentials() -> None:
    with pytest.raises(ConfigurationError):
        DeepgramSTTProvider(api_key="")
    with pytest.raises(ConfigurationError):
        GoogleSTTProvider(credentials_path="")
    with pytest.raises(ConfigurationError):
        CartesiaTTSProvider(api_key="")
    with pytest.raises(ConfigurationError):
        ElevenLabsTTSProvider(api_key="")
    with pytest.raises(ConfigurationError):
        GoogleTTSProvider(credentials_path="")
    with pytest.raises(ConfigurationError):
        GeminiLLMProvider(api_key="")


def test_build_providers_defaults_to_local_mocks(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "ANVAYA_MODE",
        "ANVAYA_STT_PROVIDER",
        "ANVAYA_TTS_PROVIDER",
        "GEMINI_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)

    cfg = VoiceAgentConfig.from_env()
    bundle = build_providers(cfg)
    assert isinstance(bundle.stt, MockSTTProvider)
    assert isinstance(bundle.tts, MockTTSProvider)
    assert isinstance(bundle.llm, MockLLMProvider)

