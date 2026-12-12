"""Offline tests for local provider selection and LiveKit adapter boundaries."""

from __future__ import annotations

import asyncio
import io
import json
import os
import sys
import threading
import wave
from pathlib import Path

import httpx
import pytest
from anvaya_voice.backend import MockBackendClient
from anvaya_voice.backend.interface import SafetyEvaluationResult
from anvaya_voice.config import (
    BackendConfig,
    ConfigurationError,
    GeminiConfig,
    LiveKitConfig,
    LLMConfig,
    SpeechConfig,
    VoiceAgentConfig,
)
from anvaya_voice.conversation import (
    ConversationContext,
    ConversationManager,
    ConversationTopic,
    PendingAction,
)
from anvaya_voice.livekit_runner import resolve_livekit_pipeline_spec
from anvaya_voice.providers import llm as llm_providers
from anvaya_voice.providers.factory import build_providers
from anvaya_voice.providers.livekit_local import (
    LiveKitOllamaLLM,
    _audio_frames_to_wav,
    _ollama_messages,
    _wav_to_livekit_pcm,
)
from anvaya_voice.providers.llm import OllamaLLMProvider, validate_local_ollama_config
from livekit import rtc
from livekit.agents import function_tool, llm


def _wav_bytes(sample_rate: int = 22_050, frames: int = 220) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        audio.writeframes(b"\x00\x00" * frames)
    return output.getvalue()


def test_local_ollama_configuration_is_loopback_only() -> None:
    assert validate_local_ollama_config(LLMConfig()) == "http://127.0.0.1:11434"
    for endpoint in (
        "https://127.0.0.1:11434",
        "http://localhost:11434",
        "http://example.invalid:11434",
        "http://127.0.0.1:11434/api",
        "http://user:password@127.0.0.1:11434",
    ):
        with pytest.raises(ConfigurationError):
            validate_local_ollama_config(LLMConfig(local_base_url=endpoint))


def test_local_providers_require_an_isolated_mock_backend() -> None:
    config = VoiceAgentConfig(
        backend=BackendConfig(mode="live"),
        llm=LLMConfig(provider="ollama"),
    )
    with pytest.raises(ConfigurationError, match="ANVAYA_BACKEND_MODE=mock"):
        build_providers(config)


def test_local_mock_mode_does_not_select_gemini_implicitly() -> None:
    from anvaya_voice.providers.llm import MockLLMProvider

    providers = build_providers(
        VoiceAgentConfig(
            gemini=GeminiConfig(api_key="test-only"),
            llm=LLMConfig(provider="auto"),
        )
    )
    assert isinstance(providers.llm, MockLLMProvider)


@pytest.mark.parametrize("failure_reason", [None, "backend_unavailable"])
def test_safety_service_failure_blocks_generation_and_expires_pending_action(
    failure_reason: str | None,
) -> None:
    from anvaya_voice.providers.llm import MockLLMProvider

    class FailingSafetyBackend(MockBackendClient):
        async def evaluate_safety(self, session_id: str, utterance: str):
            if failure_reason is None:
                raise RuntimeError("synthetic safety-service outage")
            return SafetyEvaluationResult(
                decision="ESCALATE",
                reason=failure_reason,
                is_mock=False,
            )

    class SpyLLM(MockLLMProvider):
        generated = False

        async def generate(self, messages, *, system_instruction="", temperature=0.3):
            self.generated = True
            return await super().generate(
                messages,
                system_instruction=system_instruction,
                temperature=temperature,
            )

    context = ConversationContext(session_id="synthetic-safety-outage")
    context.pending_action = PendingAction(
        action_type="book_appointment",
        summary="synthetic appointment",
        payload={"slot_id": "synthetic-slot"},
    )
    llm_provider = SpyLLM()
    manager = ConversationManager(
        llm=llm_provider,
        context=context,
        backend=FailingSafetyBackend(),
    )

    result = asyncio.run(manager.handle_user_utterance("I need appointment information."))

    assert result.topic is ConversationTopic.SYSTEM_UNAVAILABLE
    assert "cannot continue" in result.reply_text
    assert result.confirmed_action is None
    assert context.pending_action is None
    assert llm_provider.generated is False


def test_livekit_resolves_explicit_local_providers_and_rejects_mock_llm() -> None:
    config = VoiceAgentConfig(
        mode="livekit",
        livekit=LiveKitConfig(url="wss://livekit.invalid", api_key="test", api_secret="test"),
        llm=LLMConfig(provider="ollama"),
        speech=SpeechConfig(
            stt_provider="faster_whisper",
            tts_provider="windows_sapi",
        ),
    )
    spec = resolve_livekit_pipeline_spec(config)
    assert (spec.stt_provider, spec.tts_provider, spec.llm_provider) == (
        "faster_whisper",
        "windows_sapi",
        "ollama",
    )

    with pytest.raises(ConfigurationError, match="mock LLM"):
        resolve_livekit_pipeline_spec(
            VoiceAgentConfig(
                mode="livekit",
                livekit=config.livekit,
                llm=LLMConfig(provider="mock"),
                speech=config.speech,
            )
        )


def test_cached_whisper_model_resolution_never_downloads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from anvaya_voice.providers.stt import _resolve_cached_whisper_model

    cache = tmp_path / "hub"
    snapshot = (
        cache
        / "models--Systran--faster-whisper-tiny"
        / "snapshots"
        / "synthetic-hash"
    )
    snapshot.mkdir(parents=True)
    (snapshot / "model.bin").write_bytes(b"synthetic model marker")
    (snapshot / "config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("HF_HUB_CACHE", str(cache))
    assert _resolve_cached_whisper_model("tiny") == snapshot.resolve()

    with pytest.raises(ConfigurationError, match="model downloads are disabled"):
        _resolve_cached_whisper_model("not-cached")


def test_livekit_audio_boundaries_validate_and_resample_pcm() -> None:
    source = _wav_bytes()
    with wave.open(io.BytesIO(source), "rb") as audio:
        frame = rtc.AudioFrame(
            data=audio.readframes(audio.getnframes()),
            sample_rate=audio.getframerate(),
            num_channels=audio.getnchannels(),
            samples_per_channel=audio.getnframes(),
        )

    livekit_wav = _audio_frames_to_wav(frame)
    with wave.open(io.BytesIO(livekit_wav), "rb") as audio:
        assert audio.getframerate() == 22_050
        assert audio.getnchannels() == 1
        assert audio.getsampwidth() == 2

    pcm = _wav_to_livekit_pcm(source, output_rate=24_000)
    assert pcm
    assert len(pcm) % 2 == 0

    invalid_frame = rtc.AudioFrame(
        data=b"\x00\x00\x00\x00",
        sample_rate=22_050,
        num_channels=1,
        samples_per_channel=1,
    )
    with pytest.raises(ValueError, match="16-bit PCM"):
        _audio_frames_to_wav(invalid_frame)


def test_ollama_provider_uses_loopback_and_surfaces_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        request_urls.append(str(request.url))
        return httpx.Response(
            200,
            json={"message": {"content": "Synthetic local response."}},
        )

    transport = httpx.MockTransport(handler)
    original_client = httpx.AsyncClient

    def mocked_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    monkeypatch.setattr(llm_providers.httpx, "AsyncClient", mocked_client)
    provider = OllamaLLMProvider(LLMConfig(provider="ollama"))
    response = asyncio.run(
        provider.generate(
            [llm_providers.LLMMessage(role="user", content="synthetic request")],
            system_instruction="synthetic system",
        )
    )
    assert response.text == "Synthetic local response."
    assert response.is_mock is False
    assert request_urls == ["http://127.0.0.1:11434/api/chat"]

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    timeout_transport = httpx.MockTransport(timeout_handler)

    def timeout_client(*args, **kwargs):
        kwargs["transport"] = timeout_transport
        return original_client(*args, **kwargs)

    monkeypatch.setattr(llm_providers.httpx, "AsyncClient", timeout_client)
    with pytest.raises(RuntimeError, match="timed out"):
        asyncio.run(provider.generate([llm_providers.LLMMessage(role="user", content="test")]))


def test_whisper_timeout_is_explicit_and_does_not_block_the_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from anvaya_voice.providers.stt import FasterWhisperSTTProvider

    started = threading.Event()
    release = threading.Event()

    def slow_transcription(self, audio_bytes: bytes, language: str | None):
        started.set()
        release.wait(timeout=2)
        return "synthetic transcript", language

    monkeypatch.setattr(
        FasterWhisperSTTProvider,
        "_transcribe_sync",
        slow_transcription,
    )
    provider = object.__new__(FasterWhisperSTTProvider)
    provider._timeout_seconds = 0.01
    with pytest.raises(TimeoutError, match="native inference thread"):
        asyncio.run(provider.transcribe_audio(b"synthetic", language_hint="en"))
    assert started.is_set()
    release.set()


@pytest.mark.skipif(os.name != "nt", reason="Windows SAPI adapter is Windows-specific.")
def test_sapi_cancellation_suppresses_audio_after_native_work(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from anvaya_voice.providers.tts import WindowsSapiTTSProvider

    started = threading.Event()
    release = threading.Event()

    def synthetic_synthesis(text: str, language: str) -> tuple[bytes, int]:
        started.set()
        release.wait(timeout=2)
        return _wav_bytes(), 22_050

    monkeypatch.setattr(
        WindowsSapiTTSProvider,
        "_synthesize_sync",
        staticmethod(synthetic_synthesis),
    )
    provider = object.__new__(WindowsSapiTTSProvider)
    provider._default_language = "en"
    provider._timeout_seconds = 5
    provider._active_cancellations = set()

    async def cancel_before_result():
        chunks = []

        async def collect():
            async for chunk in provider.synthesize("synthetic response", language="en"):
                chunks.append(chunk)

        task = asyncio.create_task(collect())
        await asyncio.to_thread(started.wait, 1)
        await provider.cancel_active_synthesis()
        release.set()
        await task
        return chunks

    assert asyncio.run(cancel_before_result()) == []


def test_livekit_ollama_streams_text_and_allowed_tool_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def lookup_local(value: str) -> str:
        """A harmless synthetic tool for schema validation."""
        return value

    tool = function_tool(lookup_local)
    lines = [
        {"message": {"content": "Synthetic response."}},
        {
            "message": {
                "tool_calls": [
                    {
                        "id": "synthetic-call",
                        "function": {
                            "name": "lookup_local",
                            "arguments": {"value": "test"},
                        },
                    }
                ]
            },
            "done": True,
        },
    ]
    body = "\n".join(json.dumps(line) for line in lines) + "\n"
    payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payloads.append(json.loads(request.content))
        return httpx.Response(
            200,
            headers={"content-type": "application/x-ndjson"},
            content=body,
        )

    transport = httpx.MockTransport(handler)
    original_client = httpx.AsyncClient

    def mocked_client(*args, **kwargs):
        kwargs["transport"] = transport
        return original_client(*args, **kwargs)

    monkeypatch.setattr(
        "anvaya_voice.providers.livekit_local.httpx.AsyncClient",
        mocked_client,
    )
    chat_context = llm.ChatContext.empty()
    chat_context.add_message(role="user", content="Synthetic local request.")
    provider = LiveKitOllamaLLM(LLMConfig(provider="ollama"))
    async def collect_chunks() -> list[llm.ChatChunk]:
        stream = provider.chat(chat_ctx=chat_context, tools=[tool])
        return await _collect_llm_chunks(stream)

    chunks = asyncio.run(collect_chunks())

    assert any(chunk.delta and chunk.delta.content == "Synthetic response." for chunk in chunks)
    tool_calls = [
        call
        for chunk in chunks
        if chunk.delta
        for call in chunk.delta.tool_calls
    ]
    assert len(tool_calls) == 1
    assert tool_calls[0].name == "lookup_local"
    assert json.loads(tool_calls[0].arguments) == {"value": "test"}
    assert payloads[0]["stream"] is True
    assert payloads[0]["tools"][0]["function"]["parameters"]["required"] == ["value"]


async def _collect_llm_chunks(stream) -> list[llm.ChatChunk]:
    return [chunk async for chunk in stream]


def test_livekit_chat_context_preserves_function_results() -> None:
    context = llm.ChatContext.empty()
    context.add_message(role="user", content="Synthetic request.")
    context.insert(
        [
            llm.FunctionCall(
                call_id="synthetic-call",
                name="lookup_local",
                arguments='{"value":"test"}',
            ),
            llm.FunctionCallOutput(
                call_id="synthetic-call",
                name="lookup_local",
                output="synthetic result",
                is_error=False,
            ),
        ]
    )
    messages = _ollama_messages(context)
    assert messages[1]["tool_calls"][0]["function"]["arguments"] == {"value": "test"}
    assert messages[2] == {"role": "tool", "content": "synthetic result"}


@pytest.mark.skipif(os.name != "nt", reason="Windows SAPI adapter is Windows-specific.")
def test_local_provider_dependencies_fail_closed_when_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    with pytest.raises(ConfigurationError, match="faster-whisper is unavailable"):
        build_providers(
            VoiceAgentConfig(
                speech=SpeechConfig(stt_provider="faster_whisper"),
            )
        )

    monkeypatch.setitem(sys.modules, "pyttsx3", None)
    with pytest.raises(ConfigurationError, match="pyttsx3 is unavailable"):
        build_providers(
            VoiceAgentConfig(
                speech=SpeechConfig(tts_provider="windows_sapi"),
            )
        )


def test_livekit_sapi_missing_language_voice_uses_explicit_english_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from anvaya_voice.providers import livekit_local
    from anvaya_voice.providers.base import TTSAudioChunk
    from anvaya_voice.providers.livekit_local import _WindowsSapiChunkedStream
    from anvaya_voice.providers.tts import UnsupportedTTSLanguageError

    synthesis_calls: list[tuple[str, str]] = []

    class _Provider:
        async def synthesize(self, text: str, *, language: str):
            synthesis_calls.append((text, language))
            if language == "kn":
                raise UnsupportedTTSLanguageError("no Kannada voice installed")
            yield TTSAudioChunk(
                audio_bytes=b"synthetic wav",
                text_spoken=text,
                language="en",
            )

    class _Emitter:
        def __init__(self) -> None:
            self.initialized = False
            self.frames: list[bytes] = []
            self.ended = False

        def initialize(self, **kwargs) -> None:
            self.initialized = True

        def push(self, frame: bytes) -> None:
            self.frames.append(frame)

        def end_input(self) -> None:
            self.ended = True

    stream = object.__new__(_WindowsSapiChunkedStream)
    stream._input_text = "ನಮಸ್ಕಾರ"
    stream._provider = _Provider()
    stream._output_rate = 24_000
    stream._timeout_seconds = 5
    monkeypatch.setattr(livekit_local, "_wav_to_livekit_pcm", lambda audio, rate: b"\x00\x00")
    emitter = _Emitter()

    asyncio.run(stream._run(emitter))

    assert synthesis_calls[0] == ("ನಮಸ್ಕಾರ", "kn")
    assert synthesis_calls[1][1] == "en"
    assert "Kannada" in synthesis_calls[1][0]
    assert emitter.initialized is True
    assert emitter.frames == [b"\x00\x00"]
    assert emitter.ended is True


def test_livekit_sapi_missing_english_fallback_fails_truthfully() -> None:
    from anvaya_voice.providers.livekit_local import _WindowsSapiChunkedStream
    from anvaya_voice.providers.tts import UnsupportedTTSLanguageError

    class _Provider:
        async def synthesize(self, text: str, *, language: str):
            raise UnsupportedTTSLanguageError(f"no {language} voice installed")
            yield  # pragma: no cover

    stream = object.__new__(_WindowsSapiChunkedStream)
    stream._input_text = "ನಮಸ್ಕಾರ"
    stream._provider = _Provider()
    stream._output_rate = 24_000
    stream._timeout_seconds = 5

    class _Emitter:
        def initialize(self, **kwargs) -> None:
            raise AssertionError("No audio should be emitted without an English fallback voice.")

    with pytest.raises(UnsupportedTTSLanguageError, match="no en voice installed"):
        asyncio.run(stream._run(_Emitter()))


def test_google_livekit_stt_is_configured_for_all_supported_indian_languages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import ModuleType

    from anvaya_voice.livekit_runner import _build_livekit_stt

    configured: dict[str, list[str]] = {}
    google_module = ModuleType("livekit.plugins.google")
    google_module.STT = lambda **kwargs: configured.update(kwargs) or kwargs
    monkeypatch.setitem(sys.modules, "livekit.plugins.google", google_module)

    _build_livekit_stt(SpeechConfig(), "google")

    assert configured["languages"] == ["en-IN", "hi-IN", "kn-IN"]


@pytest.mark.skipif(os.name != "nt", reason="Windows SAPI COM STA concurrency is Windows-specific.")
def test_windows_sapi_concurrent_synthesis_and_recovery_after_failure() -> None:
    from anvaya_voice.providers.tts import UnsupportedTTSLanguageError, WindowsSapiTTSProvider

    provider = WindowsSapiTTSProvider(default_language="en", timeout_seconds=15.0)

    async def _run() -> None:
        # 1. Unsupported language fails immediately without poisoning STA worker
        with pytest.raises(UnsupportedTTSLanguageError):
            async for _ in provider.synthesize("ನಮಸ್ಕಾರ", language="kn"):
                pass

        # 2. Concurrent English SAPI syntheses serialize safely on COM STA thread
        async def _synth_one(idx: int) -> int:
            chunks = [c async for c in provider.synthesize(f"Slot {idx} ready", language="en")]
            assert len(chunks) == 1
            assert chunks[0].audio_bytes[:4] == b"RIFF"
            return len(chunks[0].audio_bytes)

        sizes = await asyncio.gather(*(_synth_one(i) for i in range(3)))
        assert all(size > 44 for size in sizes)
        await provider.aclose()

    asyncio.run(asyncio.wait_for(_run(), timeout=20.0))


def test_edge_tts_provider_supports_en_hi_kn_hinglish_and_handles_timeout_cancellation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import ModuleType

    from anvaya_voice.providers import tts as tts_module
    from anvaya_voice.providers.tts import EdgeTTSProvider

    seen_voices: list[tuple[str, str]] = []
    synthetic_wav = _wav_bytes()
    monkeypatch.setattr(tts_module, "_mp3_bytes_to_wav", lambda _mp3: (synthetic_wav, 24_000))

    mode = {"behavior": "ok"}

    class _Communicate:
        def __init__(self, text: str, *, voice: str, **_kwargs):
            seen_voices.append((voice, text))

        async def stream(self):
            if mode["behavior"] == "hang":
                await asyncio.sleep(5.0)
            elif mode["behavior"] == "error":
                raise OSError("network disconnected")
            yield {"type": "audio", "data": b"ID3-mock-mp3"}

    fake_edge = ModuleType("edge_tts")
    fake_edge.Communicate = _Communicate  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "edge_tts", fake_edge)

    provider = EdgeTTSProvider(default_language="en", timeout_seconds=1.5)
    assert provider.is_live_service is True

    async def _verify() -> None:
        for lang, expected_voice, phrase in [
            ("en", "en-IN-NeerjaExpressiveNeural", "Hello patient"),
            ("hi", "hi-IN-SwaraNeural", "नमस्ते"),
            ("hinglish", "en-US-AvaMultilingualNeural", "Kal morning slot"),
            ("kn", "kn-IN-SapnaNeural", "ನಮಸ್ಕಾರ"),
        ]:
            chunks = [c async for c in provider.synthesize(phrase, language=lang)]
            assert len(chunks) == 1
            assert chunks[0].audio_bytes[:4] == b"RIFF"
            assert chunks[0].sample_rate_hz == 24_000
            assert seen_voices[-1][0] == expected_voice

        assert [v for v, _ in seen_voices] == [
            "en-IN-NeerjaExpressiveNeural",
            "hi-IN-SwaraNeural",
            "en-US-AvaMultilingualNeural",
            "kn-IN-SapnaNeural",
        ]

        # Multi-sentence turns stream incrementally for faster first-audio and cleaner barge-in
        multi_chunks = [
            c
            async for c in provider.synthesize(
                "Good morning, welcome to ANVAYA Hospital. Dr. Kavya has a slot on 2026-12-13 at 14:30. Would you like to confirm?",
                language="en",
            )
        ]
        assert len(multi_chunks) >= 2
        assert "Doctor Kavya" in multi_chunks[1].text_spoken
        assert "13 December 2026" in multi_chunks[1].text_spoken
        assert "2:30 PM" in multi_chunks[1].text_spoken

        mode["behavior"] = "hang"
        with pytest.raises(TimeoutError, match="timed out"):
            async for _ in provider.synthesize("Timeout check", language="hi"):
                pass

        mode["behavior"] = "error"
        with pytest.raises(RuntimeError, match="Edge neural TTS failed"):
            async for _ in provider.synthesize("Offline check", language="kn"):
                pass

        await provider.aclose()

    asyncio.run(_verify())


def test_azure_speech_provider_fails_closed_without_credentials() -> None:
    from anvaya_voice.providers.tts import AzureSpeechTTSProvider

    with pytest.raises(ConfigurationError, match="AZURE_SPEECH_KEY"):
        AzureSpeechTTSProvider(speech_key="", speech_region="")
