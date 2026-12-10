"""LiveKit agent entry point and local session factory for ANVAYA."""

from __future__ import annotations

import logging
import uuid

from anvaya_voice.backend.interface import BackendClient
from anvaya_voice.backend.mock_client import MockBackendClient
from anvaya_voice.backend.openapi_adapter import OpenAPIBackendAdapter
from anvaya_voice.config import ConfigurationError, VoiceAgentConfig
from anvaya_voice.livekit_runner import run_livekit_worker as _run_livekit_worker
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
    if cfg.backend.mode == "live":
        raise ConfigurationError(
            "Local text simulation cannot create a PSTN call session. "
            "Use the LiveKit worker for real call lifecycle integration."
        )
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
    _run_livekit_worker(config)

