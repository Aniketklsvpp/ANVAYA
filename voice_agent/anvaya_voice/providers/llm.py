"""LLM orchestration adapters (Gemini / Google ADK + offline mock)."""

from __future__ import annotations

import ipaddress
import json
import time
from collections.abc import AsyncIterator, Sequence
from urllib.parse import urlsplit

import httpx

from anvaya_voice.config import ConfigurationError, LLMConfig
from anvaya_voice.providers.base import LLMMessage, LLMProvider, LLMResponse


def validate_local_ollama_config(config: LLMConfig) -> str:
    """Return a loopback-only Ollama base URL, rejecting accidental remote use."""
    parsed = urlsplit(config.local_base_url)
    try:
        port = parsed.port
    except ValueError as exc:
        raise ConfigurationError("ANVAYA_LOCAL_LLM_BASE_URL has an invalid port.") from exc
    try:
        is_loopback = ipaddress.ip_address(parsed.hostname or "").is_loopback
    except ValueError:
        is_loopback = False
    if (
        parsed.scheme != "http"
        or not is_loopback
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or (port is not None and not 1 <= port <= 65_535)
        or parsed.query
        or parsed.fragment
    ):
        raise ConfigurationError(
            "The local Ollama endpoint must be an HTTP loopback URL without credentials or a path."
        )
    if not config.local_model.strip():
        raise ConfigurationError("ANVAYA_LOCAL_LLM_MODEL must be configured for Ollama.")
    if not 0 < config.local_timeout_seconds <= 600:
        raise ConfigurationError(
            "ANVAYA_LOCAL_LLM_TIMEOUT_SECONDS must be between 1 and 600."
        )
    return config.local_base_url.rstrip("/")


class MockLLMProvider(LLMProvider):
    """Deterministic local LLM mock for offline unit tests and CLI smoke tests.

    Explicitly marked `is_live_service = False`.
    """

    provider_name = "mock_llm"
    is_live_service = False

    async def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        system_instruction: str = "",
        temperature: float = 0.3,
    ) -> LLMResponse:
        last_user = ""
        for msg in reversed(messages):
            if msg.role == "user":
                last_user = msg.content.strip()
                break
        reply = (
            f"[mock-llm] I heard: '{last_user}'. "
            "Could you please share one detail at a time so I can assist you?"
            if last_user
            else "[mock-llm] Namaste! Welcome to ANVAYA Hospital Reception. How may I help you today?"
        )
        return LLMResponse(
            text=reply,
            model="mock-gemini",
            finish_reason="stop",
            is_mock=True,
        )


class GeminiLLMProvider(LLMProvider):
    """Gemini LLM adapter using `google-genai` when installed and configured."""

    provider_name = "gemini"
    is_live_service = True

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        if not api_key:
            raise ConfigurationError(
                "GEMINI_API_KEY is required for GeminiLLMProvider. "
                "Use MockLLMProvider for offline testing."
            )
        self._api_key = api_key
        self._model = model

    async def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        system_instruction: str = "",
        temperature: float = 0.3,
    ) -> LLMResponse:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise ConfigurationError(
                "google-genai package is not installed. Install with: pip install 'anvaya-voice[gemini]'"
            ) from exc

        client = genai.Client(api_key=self._api_key)
        contents = [
            types.Content(
                role="model" if m.role == "assistant" else "user",
                parts=[types.Part.from_text(text=m.content)],
            )
            for m in messages
            if m.role in ("user", "assistant")
        ]
        config = types.GenerateContentConfig(
            system_instruction=system_instruction or None,
            temperature=temperature,
        )
        response = await client.aio.models.generate_content(
            model=self._model,
            contents=contents,
            config=config,
        )
        return LLMResponse(
            text=(response.text or "").strip(),
            model=self._model,
            finish_reason="stop",
            is_mock=False,
        )


class OllamaLLMProvider(LLMProvider):
    """Non-streaming local Ollama adapter for the isolated VoiceSession harness."""

    provider_name = "ollama_local"
    is_live_service = False

    def __init__(self, config: LLMConfig) -> None:
        self._base_url = validate_local_ollama_config(config)
        self._model = config.local_model
        self._timeout_seconds = config.local_timeout_seconds

    async def generate(
        self,
        messages: Sequence[LLMMessage],
        *,
        system_instruction: str = "",
        temperature: float = 0.3,
    ) -> LLMResponse:
        chat_messages: list[dict[str, str]] = []
        if system_instruction:
            chat_messages.append({"role": "system", "content": system_instruction})
        chat_messages.extend(
            {"role": message.role, "content": message.content}
            for message in messages
            if message.role in {"system", "user", "assistant"}
        )
        if not chat_messages:
            raise ValueError("Ollama generation requires at least one text message.")

        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await client.post(
                    f"{self._base_url}/api/chat",
                    json={
                        "model": self._model,
                        "stream": False,
                        "keep_alive": "15m",
                        "options": {
                            "temperature": temperature,
                            "num_ctx": 1024,
                            "num_predict": 72,
                        },
                        "messages": chat_messages,
                    },
                )
                response.raise_for_status()
                body = response.json()
        except httpx.TimeoutException as exc:
            raise RuntimeError("The local Ollama request timed out.") from exc
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"The local Ollama request failed with HTTP {exc.response.status_code}."
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise RuntimeError(
                f"The local Ollama request failed ({type(exc).__name__})."
            ) from exc

        message = body.get("message") if isinstance(body, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("The local Ollama response did not contain text.")
        return LLMResponse(
            text=content.strip(),
            model=self._model,
            finish_reason="stop",
            is_mock=False,
        )

    async def warmup(self) -> float:
        """Pre-load the local Ollama model into RAM with a 1-token request."""
        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            response = await client.post(
                f"{self._base_url}/api/chat",
                json={
                    "model": self._model,
                    "stream": False,
                    "keep_alive": "15m",
                    "options": {"num_ctx": 1024, "num_predict": 1, "temperature": 0},
                    "messages": [{"role": "user", "content": "hi"}],
                },
            )
            response.raise_for_status()
        return round((time.perf_counter() - t0) * 1000.0, 1)

    async def generate_stream(
        self,
        messages: Sequence[LLMMessage],
        *,
        system_instruction: str = "",
        temperature: float = 0.3,
    ) -> AsyncIterator[str]:
        """Stream Ollama response tokens incrementally for low time-to-first-token (TTFT)."""
        chat_messages: list[dict[str, str]] = []
        if system_instruction:
            chat_messages.append({"role": "system", "content": system_instruction})
        chat_messages.extend(
            {"role": message.role, "content": message.content}
            for message in messages
            if message.role in {"system", "user", "assistant"}
        )
        if not chat_messages:
            raise ValueError("Ollama generation requires at least one text message.")

        async with (
            httpx.AsyncClient(timeout=self._timeout_seconds) as client,
            client.stream(
                "POST",
                f"{self._base_url}/api/chat",
                json={
                    "model": self._model,
                    "stream": True,
                    "keep_alive": "15m",
                    "options": {
                        "temperature": temperature,
                        "num_ctx": 1024,
                        "num_predict": 72,
                    },
                    "messages": chat_messages,
                },
            ) as response,
        ):
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                event = json.loads(line)
                message = event.get("message") if isinstance(event, dict) else None
                content = message.get("content") if isinstance(message, dict) else None
                if isinstance(content, str) and content:
                    yield content

