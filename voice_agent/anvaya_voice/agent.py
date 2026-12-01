"""LiveKit agent entry point and local session factory for ANVAYA."""

from __future__ import annotations

import logging
import uuid

from anvaya_voice.backend.interface import BackendClient
from anvaya_voice.backend.mock_client import MockBackendClient
from anvaya_voice.backend.openapi_adapter import OpenAPIBackendAdapter
from anvaya_voice.config import ConfigurationError, VoiceAgentConfig
from anvaya_voice.prompts.instructions import ANVAYA_SYSTEM_PROMPT
from anvaya_voice.providers.factory import build_providers
from anvaya_voice.session import VoiceSession

logger = logging.getLogger("anvaya_voice.agent")


def build_backend_client(config: VoiceAgentConfig) -> BackendClient:
    """Select MockBackendClient or OpenAPIBackendAdapter based on config."""
    if config.backend.mode == "live":
        return OpenAPIBackendAdapter(config.backend)
    return MockBackendClient()


def create_local_session(
    config: VoiceAgentConfig | None = None,
    *,
    session_id: str | None = None,
) -> VoiceSession:
    """Create a VoiceSession wired with configured providers and BackendClient."""
    cfg = config or VoiceAgentConfig.from_env()
    providers = build_providers(cfg, allow_mock_llm=True)
    backend = build_backend_client(cfg)
    return VoiceSession(
        session_id=session_id or f"local-{uuid.uuid4().hex[:8]}",
        stt=providers.stt,
        tts=providers.tts,
        llm=providers.llm,
        backend=backend,
    )


def run_livekit_worker(config: VoiceAgentConfig | None = None) -> None:
    """Start the LiveKit Agents worker when LiveKit credentials and SDK are available."""
    cfg = config or VoiceAgentConfig.from_env()
    cfg.livekit.require_configured()
    cfg.gemini.require_configured()

    try:
        from livekit import agents
        from livekit.agents import Agent, AgentSession
        from livekit.plugins import google as lk_google
    except ImportError as exc:
        raise ConfigurationError(
            "LiveKit Agents SDK is not installed. Install with: "
            "pip install 'anvaya-voice[livekit]' "
            "or run local text mode: python -m anvaya_voice.cli --local-text"
        ) from exc

    async def entrypoint(ctx: agents.JobContext) -> None:
        await ctx.connect()
        session = AgentSession(
            llm=lk_google.realtime.RealtimeModel(
                model=cfg.gemini.model,
                api_key=cfg.gemini.api_key,
            ),
        )
        await session.start(
            room=ctx.room,
            agent=Agent(instructions=ANVAYA_SYSTEM_PROMPT),
        )
        await session.generate_reply(
            instructions="Greet the caller warmly as ANVAYA Hospital Reception and ask how you can help."
        )

    agents.cli.run_app(
        agents.WorkerOptions(
            entrypoint_fnc=entrypoint,
            ws_url=cfg.livekit.url,
            api_key=cfg.livekit.api_key,
            api_secret=cfg.livekit.api_secret,
        )
    )

