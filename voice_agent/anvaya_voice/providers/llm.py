"""LLM orchestration adapters (Gemini / Google ADK + offline mock)."""

from __future__ import annotations

from typing import Sequence

from anvaya_voice.config import ConfigurationError
from anvaya_voice.providers.base import LLMMessage, LLMProvider, LLMResponse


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

