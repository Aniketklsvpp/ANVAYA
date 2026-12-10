"""Tests for provider abstractions, environment config, and mock boundaries."""

import asyncio
import math
from types import SimpleNamespace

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


def test_faster_whisper_exposes_transcription_quality_for_uncertainty_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from anvaya_voice.providers import stt as stt_module
    from anvaya_voice.providers.stt import FasterWhisperSTTProvider

    class _Model:
        def transcribe(self, audio, **kwargs):
            return (
                [SimpleNamespace(text=" synthetic transcript ", avg_logprob=-2.0)],
                SimpleNamespace(language="hi"),
            )

    provider = object.__new__(FasterWhisperSTTProvider)
    provider._load_model = lambda: _Model()
    monkeypatch.setattr(
        stt_module,
        "_wav_bytes_to_float32_16k_mono",
        lambda audio_bytes: object(),
    )

    text, language, confidence = provider._transcribe_sync(b"synthetic audio", None)

    assert text == "synthetic transcript"
    assert language == "hi"
    assert confidence == pytest.approx(math.exp(-2.0))


def test_faster_whisper_rejects_english_only_model_for_multilingual_calls() -> None:
    from anvaya_voice.providers.stt import FasterWhisperSTTProvider

    with pytest.raises(ConfigurationError, match="English-only"):
        FasterWhisperSTTProvider(model_name="small.en")

