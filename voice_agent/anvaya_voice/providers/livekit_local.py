"""LiveKit Agents adapters for the explicit, loopback-only local voice providers."""

from __future__ import annotations

import asyncio
import inspect
import io
import json
import time
import uuid
import wave
from typing import Any, get_args, get_origin, get_type_hints

import httpx
from livekit import rtc
from livekit.agents import llm, stt, tts, utils
from livekit.agents.types import (
    DEFAULT_API_CONNECT_OPTIONS,
    NOT_GIVEN,
    APIConnectOptions,
    NotGivenOr,
)

from anvaya_voice.config import LLMConfig, SpeechConfig
from anvaya_voice.conversation import evaluate_offline_safety
from anvaya_voice.language import base_language_code, detect_language
from anvaya_voice.providers.base import (
    LOW_CONFIDENCE_SAFETY_MARKERS,
    LOW_CONFIDENCE_STT_PREFIX,
)
from anvaya_voice.providers.llm import validate_local_ollama_config
from anvaya_voice.providers.stt import FasterWhisperSTTProvider
from anvaya_voice.providers.tts import (
    EdgeTTSProvider,
    UnsupportedTTSLanguageError,
    WindowsSapiTTSProvider,
)


def _effective_timeout(configured_timeout: float, conn_options: APIConnectOptions) -> float:
    """Respect configured local model timeout when LiveKit supplies only its 10s default."""
    if conn_options.timeout == DEFAULT_API_CONNECT_OPTIONS.timeout:
        return configured_timeout
    return min(configured_timeout, conn_options.timeout)


def _audio_frames_to_wav(buffer: stt.AudioBuffer) -> bytes:
    frames = [buffer] if isinstance(buffer, rtc.AudioFrame) else list(buffer)
    if not frames:
        raise ValueError("LiveKit provided an empty speech buffer.")
    sample_rate = frames[0].sample_rate
    channels = frames[0].num_channels
    if not 8_000 <= sample_rate <= 48_000 or channels not in {1, 2}:
        raise ValueError("LiveKit audio must be mono or stereo PCM between 8 and 48 kHz.")
    audio_data = bytearray()
    for frame in frames:
        if (
            frame.sample_rate != sample_rate
            or frame.num_channels != channels
            or frame.samples_per_channel <= 0
        ):
            raise ValueError("LiveKit speech frames have inconsistent audio formats.")
        frame_data = bytes(frame.data)
        if len(frame_data) != frame.samples_per_channel * channels * 2:
            raise ValueError("LiveKit audio frames must contain 16-bit PCM samples.")
        audio_data.extend(frame_data)
        if len(audio_data) > 12 * 1024 * 1024:
            raise ValueError("Local speech input exceeds the 12 MB audio limit.")

    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(audio_data)
    return output.getvalue()


class LiveKitFasterWhisperSTT(stt.STT):
    """Non-streaming local Whisper recognizer, adapted through LiveKit's VAD stream adapter."""

    def __init__(self, config: SpeechConfig) -> None:
        self._provider = FasterWhisperSTTProvider(
            model_name=config.local_stt_model,
            compute_type=config.local_stt_compute_type,
            timeout_seconds=config.local_stt_timeout_seconds,
        )
        super().__init__(
            capabilities=stt.STTCapabilities(
                streaming=False,
                interim_results=False,
                offline_recognize=True,
            )
        )

    @property
    def model(self) -> str:
        return self._provider.model_name

    @property
    def provider(self) -> str:
        return self._provider.provider_name

    async def _recognize_impl(
        self,
        buffer: utils.AudioBuffer,
        *,
        language: NotGivenOr[str] = NOT_GIVEN,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> stt.SpeechEvent:
        wav_bytes = _audio_frames_to_wav(buffer)
        try:
            transcript = await asyncio.wait_for(
                self._provider.transcribe_audio(
                    wav_bytes,
                    language_hint=language if isinstance(language, str) else None,
                ),
                timeout=_effective_timeout(self._provider.timeout_seconds, conn_options),
            )
        except TimeoutError as exc:
            raise TimeoutError(
                "Local Whisper exceeded the LiveKit recognition timeout; native inference "
                "will clean up when its worker thread finishes."
            ) from exc
        alternatives = []
        if transcript.text or transcript.confidence == 0.0:
            language_code = (
                transcript.language_hint
                if transcript.language_hint in {"en", "hi", "kn"}
                else base_language_code(detect_language(transcript.text).mode)
            )
            text = transcript.text
            if transcript.confidence is None or transcript.confidence < 0.35:
                medical, human, _urgency, _reason = evaluate_offline_safety(text)
                marker = "emergency" if medical else "human" if human else ""
                if marker not in LOW_CONFIDENCE_SAFETY_MARKERS:
                    marker = ""
                text = f"{LOW_CONFIDENCE_STT_PREFIX}{marker}"
            alternatives.append(
                stt.SpeechData(
                    language=language_code,
                    text=text,
                    confidence=transcript.confidence or 0.0,
                )
            )
        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT,
            alternatives=alternatives,
            speech_end_time=time.time(),
        )

    async def aclose(self) -> None:
        await self._provider.aclose()


def _wav_to_livekit_pcm(audio_bytes: bytes, output_rate: int) -> bytes:
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wav:
            channels = wav.getnchannels()
            sample_width = wav.getsampwidth()
            sample_rate = wav.getframerate()
            sample_count = wav.getnframes()
            compression = wav.getcomptype()
            pcm = wav.readframes(sample_count)
    except (EOFError, wave.Error) as exc:
        raise ValueError("Windows SAPI returned an invalid WAV file.") from exc
    if (
        channels != 1
        or sample_width != 2
        or not 8_000 <= sample_rate <= 48_000
        or sample_count <= 0
        or compression != "NONE"
        or len(pcm) != sample_count * channels * sample_width
    ):
        raise ValueError("Windows SAPI must return mono 16-bit PCM WAV between 8 and 48 kHz.")

    frame = rtc.AudioFrame(
        data=pcm,
        sample_rate=sample_rate,
        num_channels=channels,
        samples_per_channel=sample_count,
    )
    if sample_rate == output_rate:
        return pcm
    resampler = rtc.AudioResampler(
        input_rate=sample_rate,
        output_rate=output_rate,
        num_channels=channels,
    )
    output_frames = resampler.push(frame)
    output_frames.extend(resampler.flush())
    return b"".join(bytes(output.data) for output in output_frames)


class LiveKitWindowsSapiTTS(tts.TTS):
    """Final-only Windows SAPI audio rendered as LiveKit PCM frames."""

    def __init__(self, config: SpeechConfig, *, output_rate: int = 24_000) -> None:
        self._provider = WindowsSapiTTSProvider(
            default_language=config.local_tts_language,
            timeout_seconds=config.local_tts_timeout_seconds,
        )
        self._output_rate = output_rate
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=output_rate,
            num_channels=1,
        )

    @property
    def model(self) -> str:
        return self._provider.provider_name

    @property
    def provider(self) -> str:
        return self._provider.provider_name

    def synthesize(
        self,
        text: str,
        *,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> tts.ChunkedStream:
        # Local SAPI errors (missing voice/COM state) are deterministic; fail fast without 4x retry loops.
        local_conn_options = APIConnectOptions(
            max_retry=0,
            retry_interval=conn_options.retry_interval,
            timeout=conn_options.timeout,
        )
        return _WindowsSapiChunkedStream(
            self,
            input_text=text,
            conn_options=local_conn_options,
            provider=self._provider,
            output_rate=self._output_rate,
        )

    async def aclose(self) -> None:
        await self._provider.aclose()


class _WindowsSapiChunkedStream(tts.ChunkedStream):
    def __init__(
        self,
        tts_provider: LiveKitWindowsSapiTTS,
        *,
        input_text: str,
        conn_options: Any,
        provider: WindowsSapiTTSProvider,
        output_rate: int,
    ) -> None:
        super().__init__(tts=tts_provider, input_text=input_text, conn_options=conn_options)
        self._provider = provider
        self._output_rate = output_rate
        self._timeout_seconds = _effective_timeout(provider.timeout_seconds, conn_options)

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        detected_language = detect_language(self._input_text).mode.value
        language_code = base_language_code(detected_language)
        initialized = False
        try:
            async with asyncio.timeout(self._timeout_seconds):
                try:
                    chunks = [
                        chunk
                        async for chunk in self._provider.synthesize(
                            self._input_text,
                            language=language_code,
                        )
                    ]
                except UnsupportedTTSLanguageError:
                    if language_code == "en":
                        raise
                    spoken_language = "Hindi" if language_code == "hi" else "Kannada"
                    fallback_text = (
                        f"I can't speak {spoken_language} with the installed voice. "
                        "Would you prefer English or a human receptionist?"
                    )
                    chunks = [
                        chunk
                        async for chunk in self._provider.synthesize(
                            fallback_text,
                            language="en",
                        )
                    ]
                for chunk in chunks:
                    pcm = await asyncio.to_thread(
                        _wav_to_livekit_pcm,
                        chunk.audio_bytes,
                        self._output_rate,
                    )
                    if not initialized:
                        output_emitter.initialize(
                            request_id=uuid.uuid4().hex,
                            sample_rate=self._output_rate,
                            num_channels=1,
                            mime_type="audio/pcm",
                            stream=False,
                        )
                        initialized = True
                    output_emitter.push(pcm)
        except TimeoutError as exc:
            raise TimeoutError("Windows SAPI exceeded the LiveKit synthesis timeout.") from exc
        finally:
            if initialized:
                output_emitter.end_input()


class LiveKitEdgeTTS(tts.TTS):
    """Online Microsoft Edge Neural TTS (en/hi/kn/hinglish/kanglish) rendered as LiveKit PCM frames."""

    def __init__(self, config: SpeechConfig, *, output_rate: int = 24_000) -> None:
        self._provider = EdgeTTSProvider(
            default_language=config.local_tts_language,
            timeout_seconds=min(30.0, config.local_tts_timeout_seconds),
        )
        self._output_rate = output_rate
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=output_rate,
            num_channels=1,
        )

    @property
    def model(self) -> str:
        return "edge-neural"

    @property
    def provider(self) -> str:
        return self._provider.provider_name

    def synthesize(
        self,
        text: str,
        *,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> tts.ChunkedStream:
        bounded_conn_options = APIConnectOptions(
            max_retry=min(1, conn_options.max_retry),
            retry_interval=conn_options.retry_interval,
            timeout=conn_options.timeout,
        )
        return _EdgeTTSChunkedStream(
            self,
            input_text=text,
            conn_options=bounded_conn_options,
            provider=self._provider,
            output_rate=self._output_rate,
        )

    async def aclose(self) -> None:
        await self._provider.aclose()


class _EdgeTTSChunkedStream(tts.ChunkedStream):
    def __init__(
        self,
        tts_provider: LiveKitEdgeTTS,
        *,
        input_text: str,
        conn_options: Any,
        provider: EdgeTTSProvider,
        output_rate: int,
    ) -> None:
        super().__init__(tts=tts_provider, input_text=input_text, conn_options=conn_options)
        self._provider = provider
        self._output_rate = output_rate
        self._timeout_seconds = _effective_timeout(provider.timeout_seconds, conn_options)

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        detected_language = detect_language(self._input_text).mode.value
        initialized = False
        try:
            async with asyncio.timeout(self._timeout_seconds):
                async for chunk in self._provider.synthesize(
                    self._input_text,
                    language=detected_language,
                ):
                    pcm = await asyncio.to_thread(
                        _wav_to_livekit_pcm,
                        chunk.audio_bytes,
                        self._output_rate,
                    )
                    if not initialized:
                        output_emitter.initialize(
                            request_id=uuid.uuid4().hex,
                            sample_rate=self._output_rate,
                            num_channels=1,
                            mime_type="audio/pcm",
                            stream=False,
                        )
                        initialized = True
                    output_emitter.push(pcm)
        except TimeoutError as exc:
            raise TimeoutError("Edge neural TTS exceeded the LiveKit synthesis timeout.") from exc
        finally:
            if initialized:
                output_emitter.end_input()


def _schema_type(annotation: Any) -> dict[str, Any]:
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin is not None and args:
        if origin is list:
            return {"type": "array", "items": _schema_type(args[0])}
        if origin is dict:
            return {"type": "object"}
        non_null = [arg for arg in args if arg is not type(None)]
        if len(non_null) == 1:
            return _schema_type(non_null[0])
    if annotation is str:
        return {"type": "string"}
    if annotation is bool:
        return {"type": "boolean"}
    if annotation is int:
        return {"type": "integer"}
    if annotation is float:
        return {"type": "number"}
    return {"type": "string"}


def _ollama_tool_schema(tool: llm.Tool) -> dict[str, Any]:
    if not isinstance(tool, llm.FunctionTool):
        raise TypeError("The local Ollama adapter supports LiveKit function tools only.")
    function = getattr(tool, "_func", None)
    if function is None:
        raise RuntimeError("A LiveKit function tool is missing its callable.")
    try:
        hints = get_type_hints(function)
    except (NameError, TypeError):
        hints = {}
    properties: dict[str, Any] = {}
    required: list[str] = []
    for parameter in inspect.signature(tool).parameters.values():
        properties[parameter.name] = _schema_type(
            hints.get(parameter.name, parameter.annotation)
        )
        if parameter.default is inspect.Parameter.empty:
            required.append(parameter.name)
    return {
        "type": "function",
        "function": {
            "name": tool.__name__,
            "description": tool.__doc__ or tool.__name__,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


def _ollama_messages(chat_ctx: llm.ChatContext) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    for item in chat_ctx.items:
        if isinstance(item, llm.ChatMessage):
            if any(
                not isinstance(part, (str, llm.CacheBreakpoint))
                for part in item.content
            ):
                raise RuntimeError(
                    "The local Ollama adapter supports text-only chat context."
                )
            content = item.raw_text_content or ""
            if content:
                role = "system" if item.role == "developer" else item.role
                messages.append({"role": role, "content": content})
        elif isinstance(item, llm.FunctionCall):
            try:
                arguments = json.loads(item.arguments)
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    "The LiveKit conversation contains invalid function-call JSON."
                ) from exc
            if not isinstance(arguments, dict):
                raise TypeError(
                    "The local Ollama adapter requires function arguments to be an object."
                )
            messages.append(
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": item.call_id,
                            "type": "function",
                            "function": {
                                "name": item.name,
                                "arguments": arguments,
                            },
                        }
                    ],
                }
            )
        elif isinstance(item, llm.FunctionCallOutput):
            messages.append(
                {
                    "role": "tool",
                    "content": item.output,
                }
            )
        elif isinstance(item, (llm.AgentHandoff, llm.AgentConfigUpdate)):
            continue
        else:
            raise TypeError(
                f"The local Ollama adapter cannot serialize LiveKit item {type(item).__name__}."
            )
    if not messages:
        raise ValueError("The local Ollama adapter requires text conversation context.")
    return messages


def _resolve_tools_for_choice(
    tools: list[llm.Tool] | None,
    tool_choice: NotGivenOr[llm.ToolChoice | None],
) -> list[llm.Tool]:
    available = list(tools or [])
    if (
        tool_choice is NOT_GIVEN
        or tool_choice is None
        or (isinstance(tool_choice, str) and tool_choice in {"auto", "required"})
    ):
        return available
    if tool_choice == "none":
        return []
    if isinstance(tool_choice, dict):
        fn_block = tool_choice.get("function")
        target_name = fn_block.get("name") if isinstance(fn_block, dict) else None
        if isinstance(target_name, str) and target_name:
            filtered = [t for t in available if getattr(t, "__name__", None) == target_name]
            if not filtered:
                raise RuntimeError(
                    f"Requested tool_choice {target_name!r} is not registered on this LiveKit session."
                )
            return filtered
    raise RuntimeError("The local Ollama adapter does not support this explicit tool_choice format.")


class LiveKitOllamaLLM(llm.LLM):
    """Streaming LiveKit LLM adapter for the local Ollama /api/chat endpoint."""

    def __init__(self, config: LLMConfig) -> None:
        super().__init__()
        self._base_url = validate_local_ollama_config(config)
        self._model = config.local_model
        self._timeout_seconds = config.local_timeout_seconds

    @property
    def model(self) -> str:
        return self._model

    @property
    def provider(self) -> str:
        return "ollama_local"

    def chat(
        self,
        *,
        chat_ctx: llm.ChatContext,
        tools: list[llm.Tool] | None = None,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
        parallel_tool_calls: NotGivenOr[bool] = NOT_GIVEN,
        tool_choice: NotGivenOr[llm.ToolChoice | None] = NOT_GIVEN,
        extra_kwargs: NotGivenOr[dict[str, Any]] = NOT_GIVEN,
    ) -> llm.LLMStream:
        if parallel_tool_calls is not NOT_GIVEN and parallel_tool_calls:
            raise RuntimeError("The local Ollama adapter does not support parallel tool calls.")
        if extra_kwargs is not NOT_GIVEN and extra_kwargs:
            raise RuntimeError("The local Ollama adapter does not accept extra provider arguments.")
        selected_tools = _resolve_tools_for_choice(tools, tool_choice)
        return _OllamaLLMStream(
            self,
            chat_ctx=chat_ctx,
            tools=selected_tools,
            conn_options=conn_options,
            base_url=self._base_url,
            model=self._model,
            timeout_seconds=_effective_timeout(self._timeout_seconds, conn_options),
        )


class _OllamaLLMStream(llm.LLMStream):
    def __init__(
        self,
        llm_provider: LiveKitOllamaLLM,
        *,
        chat_ctx: llm.ChatContext,
        tools: list[llm.Tool],
        conn_options: APIConnectOptions,
        base_url: str,
        model: str,
        timeout_seconds: float,
    ) -> None:
        super().__init__(
            llm_provider,
            chat_ctx=chat_ctx,
            tools=tools,
            conn_options=conn_options,
        )
        self._base_url = base_url
        self._model = model
        self._timeout_seconds = timeout_seconds

    async def _run(self) -> None:
        request_id = uuid.uuid4().hex
        produced_output = False
        payload: dict[str, Any] = {
            "model": self._model,
            "stream": True,
            "keep_alive": "10m",
            "options": {"temperature": 0.3},
            "messages": _ollama_messages(self._chat_ctx),
        }
        if self._tools:
            payload["tools"] = [_ollama_tool_schema(tool) for tool in self._tools]
        allowed_tool_names = {
            tool.__name__ for tool in self._tools if isinstance(tool, llm.FunctionTool)
        }

        try:
            async with (
                httpx.AsyncClient(timeout=self._timeout_seconds) as client,
                client.stream(
                    "POST",
                    f"{self._base_url}/api/chat",
                    json=payload,
                ) as response,
            ):
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        event = json.loads(line)
                        if not isinstance(event, dict):
                            raise TypeError("Local Ollama returned a malformed stream event.")
                        message = event.get("message", {})
                        if not isinstance(message, dict):
                            raise TypeError("Local Ollama returned a malformed chat message.")
                        content = message.get("content")
                        if isinstance(content, str) and content:
                            produced_output = True
                            self._event_ch.send_nowait(
                                llm.ChatChunk(
                                    id=request_id,
                                    delta=llm.ChoiceDelta(content=content),
                                )
                            )
                        tool_calls = message.get("tool_calls", [])
                        if isinstance(tool_calls, list):
                            calls = []
                            for index, tool_call in enumerate(tool_calls):
                                function = (
                                    tool_call.get("function")
                                    if isinstance(tool_call, dict)
                                    else None
                                )
                                if not isinstance(function, dict):
                                    continue
                                function_name = function.get("name")
                                if function_name not in allowed_tool_names:
                                    raise RuntimeError(
                                        "Local Ollama returned a function outside the allowed tool set."
                                    )
                                arguments = function.get("arguments", {})
                                calls.append(
                                    llm.FunctionToolCall(
                                        name=str(function_name),
                                        arguments=(
                                            arguments
                                            if isinstance(arguments, str)
                                            else json.dumps(arguments)
                                        ),
                                        call_id=str(
                                            tool_call.get("id")
                                            or f"{request_id}-{index}"
                                        ),
                                    )
                                )
                            if calls:
                                produced_output = True
                                self._event_ch.send_nowait(
                                    llm.ChatChunk(
                                        id=request_id,
                                        delta=llm.ChoiceDelta(tool_calls=calls),
                                    )
                                )
            if not produced_output:
                raise RuntimeError("The local Ollama stream produced no text or tool calls.")
        except httpx.TimeoutException as exc:
            raise TimeoutError("The local Ollama stream timed out.") from exc
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"The local Ollama stream failed with HTTP {exc.response.status_code}."
            ) from exc
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                f"The local Ollama stream failed ({type(exc).__name__})."
            ) from exc
