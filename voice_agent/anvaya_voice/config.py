"""Environment-driven configuration for the ANVAYA voice agent.

All provider credentials are loaded exclusively from environment variables
(and optionally a local .env file). No secrets are hardcoded.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


class ConfigurationError(RuntimeError):
    """Raised when required live-service configuration or credentials are missing."""


def _load_dotenv_if_present(env_path: Path | None = None) -> None:
    """Load key=value pairs from a .env file without overriding existing env vars."""
    target = env_path or Path(__file__).resolve().parent.parent / ".env"
    if not target.is_file():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class LiveKitConfig:
    url: str = ""
    api_key: str = ""
    api_secret: str = ""
    room_prefix: str = "anvaya-call-"

    @property
    def is_configured(self) -> bool:
        return bool(self.url and self.api_key and self.api_secret)

    def require_configured(self) -> None:
        missing = [
            name
            for name, val in (
                ("LIVEKIT_URL", self.url),
                ("LIVEKIT_API_KEY", self.api_key),
                ("LIVEKIT_API_SECRET", self.api_secret),
            )
            if not val
        ]
        if missing:
            raise ConfigurationError(
                f"Missing LiveKit credentials: {', '.join(missing)}. "
                "Set them in environment variables or use ANVAYA_MODE=local_mock for local testing."
            )


@dataclass(frozen=True)
class GeminiConfig:
    api_key: str = ""
    model: str = "gemini-2.5-flash"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def require_configured(self) -> None:
        if not self.api_key:
            raise ConfigurationError(
                "Missing GEMINI_API_KEY. Set GEMINI_API_KEY in environment variables "
                "or use the mock LLM provider for offline testing."
            )


@dataclass(frozen=True)
class SpeechConfig:
    stt_provider: str = "mock"
    tts_provider: str = "mock"
    deepgram_api_key: str = ""
    cartesia_api_key: str = ""
    elevenlabs_api_key: str = ""
    google_credentials_path: str = ""


@dataclass(frozen=True)
class BackendConfig:
    mode: Literal["mock", "live"] = "mock"
    base_url: str = ""
    service_jwt_secret: str = ""
    service_jwt_issuer: str = "anvaya-voice-agent"
    service_jwt_audience: str = "anvaya-backend-api"
    service_subject: str = "anvaya-voice-worker"
    hospital_id: str = ""
    branch_id: str = ""

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url and self.service_jwt_secret)

    def require_configured(self) -> None:
        missing = [
            name
            for name, val in (
                ("ANVAYA_BACKEND_BASE_URL", self.base_url),
                ("ANVAYA_SERVICE_JWT_SECRET", self.service_jwt_secret),
            )
            if not val
        ]
        if missing:
            raise ConfigurationError(
                f"Missing live backend configuration: {', '.join(missing)}. "
                "Set them in environment variables or use ANVAYA_BACKEND_MODE=mock."
            )


@dataclass(frozen=True)
class VoiceAgentConfig:
    mode: Literal["local_mock", "livekit"] = "local_mock"
    log_level: str = "INFO"
    backend_mode: str = "mock"
    backend: BackendConfig = field(default_factory=BackendConfig)
    livekit: LiveKitConfig = field(default_factory=LiveKitConfig)
    gemini: GeminiConfig = field(default_factory=GeminiConfig)
    speech: SpeechConfig = field(default_factory=SpeechConfig)

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> "VoiceAgentConfig":
        """Build configuration from environment variables."""
        _load_dotenv_if_present(env_path)
        raw_mode = os.getenv("ANVAYA_MODE", "local_mock").strip().lower()
        mode: Literal["local_mock", "livekit"] = (
            "livekit" if raw_mode == "livekit" else "local_mock"
        )
        raw_backend_mode = os.getenv("ANVAYA_BACKEND_MODE", "mock").strip().lower()
        backend_mode: Literal["mock", "live"] = (
            "live" if raw_backend_mode == "live" else "mock"
        )
        return cls(
            mode=mode,
            log_level=os.getenv("ANVAYA_LOG_LEVEL", "INFO").strip().upper(),
            backend_mode=backend_mode,
            backend=BackendConfig(
                mode=backend_mode,
                base_url=os.getenv("ANVAYA_BACKEND_BASE_URL", "").strip(),
                service_jwt_secret=os.getenv("ANVAYA_SERVICE_JWT_SECRET", "").strip(),
                service_jwt_issuer=os.getenv("ANVAYA_SERVICE_JWT_ISSUER", "anvaya-voice-agent").strip(),
                service_jwt_audience=os.getenv("ANVAYA_SERVICE_JWT_AUDIENCE", "anvaya-backend-api").strip(),
                service_subject=os.getenv("ANVAYA_SERVICE_SUBJECT", "anvaya-voice-worker").strip(),
                hospital_id=os.getenv("ANVAYA_HOSPITAL_ID", "").strip(),
                branch_id=os.getenv("ANVAYA_BRANCH_ID", "").strip(),
            ),
            livekit=LiveKitConfig(
                url=os.getenv("LIVEKIT_URL", "").strip(),
                api_key=os.getenv("LIVEKIT_API_KEY", "").strip(),
                api_secret=os.getenv("LIVEKIT_API_SECRET", "").strip(),
                room_prefix=os.getenv("LIVEKIT_ROOM_PREFIX", "anvaya-call-").strip(),
            ),
            gemini=GeminiConfig(
                api_key=os.getenv("GEMINI_API_KEY", "").strip(),
                model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
            ),
            speech=SpeechConfig(
                stt_provider=os.getenv("ANVAYA_STT_PROVIDER", "mock").strip().lower(),
                tts_provider=os.getenv("ANVAYA_TTS_PROVIDER", "mock").strip().lower(),
                deepgram_api_key=os.getenv("DEEPGRAM_API_KEY", "").strip(),
                cartesia_api_key=os.getenv("CARTESIA_API_KEY", "").strip(),
                elevenlabs_api_key=os.getenv("ELEVENLABS_API_KEY", "").strip(),
                google_credentials_path=os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip(),
            ),
        )

