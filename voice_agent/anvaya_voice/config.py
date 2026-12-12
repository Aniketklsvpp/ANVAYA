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


def _environment_timeout(name: str, default: str) -> float:
    try:
        value = float(os.getenv(name, default))
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be a number between 1 and 600.") from exc
    if not 0 < value <= 600:
        raise ConfigurationError(f"{name} must be a number between 1 and 600.")
    return value


@dataclass(frozen=True)
class LiveKitConfig:
    url: str = ""
    api_key: str = ""
    api_secret: str = ""
    room_prefix: str = "anvaya-call-"
    sip_trunk_id: str = ""
    sip_dispatch_rule_id: str = ""
    sip_inbound_enabled: bool = False

    @property
    def is_configured(self) -> bool:
        return bool(self.url and self.api_key and self.api_secret)

    @property
    def sip_ingress_configured(self) -> bool:
        return bool(self.sip_inbound_enabled and self.sip_trunk_id)

    @property
    def sip_dispatch_configured(self) -> bool:
        return bool(self.sip_inbound_enabled and self.sip_dispatch_rule_id)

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
class LLMConfig:
    provider: str = "auto"
    local_base_url: str = "http://127.0.0.1:11434"
    local_model: str = "qwen2.5:1.5b"
    local_timeout_seconds: float = 45.0


@dataclass(frozen=True)
class SpeechConfig:
    stt_provider: str = "mock"
    tts_provider: str = "mock"
    local_stt_model: str = "tiny"
    local_stt_compute_type: str = "int8"
    local_stt_timeout_seconds: float = 45.0
    local_tts_language: str = "en"
    local_tts_timeout_seconds: float = 45.0
    deepgram_api_key: str = ""
    cartesia_api_key: str = ""
    elevenlabs_api_key: str = ""
    google_credentials_path: str = ""
    azure_speech_key: str = ""
    azure_speech_region: str = ""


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
    fallback_did_number: str = ""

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
    llm: LLMConfig = field(default_factory=LLMConfig)
    speech: SpeechConfig = field(default_factory=SpeechConfig)
    telephony_provider: str = "local_sim"
    telephony_enabled: bool = False
    fallback_did_number: str = ""
    reception_transfer_destination: str = ""
    emergency_transfer_destination: str = ""
    transfer_enabled: bool = False

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> VoiceAgentConfig:
        """Build configuration from environment variables (reconciling ANVAYA_* and TELEPHONY_*)."""
        _load_dotenv_if_present(env_path)
        raw_mode = os.getenv("ANVAYA_MODE", "local_mock").strip().lower()
        mode: Literal["local_mock", "livekit"] = (
            "livekit" if raw_mode == "livekit" else "local_mock"
        )
        raw_backend_mode = os.getenv("ANVAYA_BACKEND_MODE", "mock").strip().lower()
        backend_mode: Literal["mock", "live"] = (
            "live" if raw_backend_mode == "live" else "mock"
        )
        fallback_did = (
            os.getenv("ANVAYA_FALLBACK_DID_NUMBER", "").strip()
            or os.getenv("TELEPHONY_FALLBACK_DID", "").strip()
            or os.getenv("TELEPHONY_DID", "").strip()
        )
        reception_dest = (
            os.getenv("ANVAYA_RECEPTION_TRANSFER_DESTINATION", "").strip()
            or os.getenv("TELEPHONY_RECEPTION_DESTINATION", "").strip()
        )
        emergency_dest = (
            os.getenv("ANVAYA_EMERGENCY_TRANSFER_DESTINATION", "").strip()
            or os.getenv("TELEPHONY_EMERGENCY_DESTINATION", "").strip()
        )
        raw_transfer_enabled = (
            os.getenv("ANVAYA_TELEPHONY_TRANSFER_ENABLED")
            or os.getenv("TELEPHONY_TRANSFER_ENABLED")
            or "false"
        )
        telephony_enabled = (
            os.getenv("TELEPHONY_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
        )
        sip_inbound_enabled = (
            os.getenv("LIVEKIT_SIP_INBOUND_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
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
                fallback_did_number=fallback_did,
            ),
            livekit=LiveKitConfig(
                url=os.getenv("LIVEKIT_URL", "").strip(),
                api_key=os.getenv("LIVEKIT_API_KEY", "").strip(),
                api_secret=os.getenv("LIVEKIT_API_SECRET", "").strip(),
                room_prefix=os.getenv("LIVEKIT_ROOM_PREFIX", "anvaya-call-").strip(),
                sip_trunk_id=os.getenv("LIVEKIT_SIP_TRUNK_ID", "").strip(),
                sip_dispatch_rule_id=os.getenv(
                    "LIVEKIT_SIP_DISPATCH_RULE_ID", ""
                ).strip(),
                sip_inbound_enabled=sip_inbound_enabled,
            ),
            gemini=GeminiConfig(
                api_key=os.getenv("GEMINI_API_KEY", "").strip(),
                model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
            ),
            llm=LLMConfig(
                provider=os.getenv("ANVAYA_LLM_PROVIDER", "auto").strip().lower(),
                local_base_url=os.getenv(
                    "ANVAYA_LOCAL_LLM_BASE_URL", "http://127.0.0.1:11434"
                ).strip(),
                local_model=os.getenv(
                    "ANVAYA_LOCAL_LLM_MODEL", "qwen2.5:1.5b"
                ).strip(),
                local_timeout_seconds=_environment_timeout(
                    "ANVAYA_LOCAL_LLM_TIMEOUT_SECONDS", "45"
                ),
            ),
            speech=SpeechConfig(
                stt_provider=os.getenv("ANVAYA_STT_PROVIDER", "mock").strip().lower(),
                tts_provider=os.getenv("ANVAYA_TTS_PROVIDER", "mock").strip().lower(),
                local_stt_model=os.getenv("ANVAYA_LOCAL_STT_MODEL", "tiny").strip(),
                local_stt_compute_type=os.getenv(
                    "ANVAYA_LOCAL_STT_COMPUTE_TYPE", "int8"
                ).strip(),
                local_stt_timeout_seconds=_environment_timeout(
                    "ANVAYA_LOCAL_STT_TIMEOUT_SECONDS", "45"
                ),
                local_tts_language=os.getenv(
                    "ANVAYA_LOCAL_TTS_LANGUAGE", "en"
                ).strip().lower(),
                local_tts_timeout_seconds=_environment_timeout(
                    "ANVAYA_LOCAL_TTS_TIMEOUT_SECONDS", "45"
                ),
                deepgram_api_key=os.getenv("DEEPGRAM_API_KEY", "").strip(),
                cartesia_api_key=os.getenv("CARTESIA_API_KEY", "").strip(),
                elevenlabs_api_key=os.getenv("ELEVENLABS_API_KEY", "").strip(),
                google_credentials_path=os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip(),
                azure_speech_key=os.getenv("AZURE_SPEECH_KEY", "").strip(),
                azure_speech_region=os.getenv("AZURE_SPEECH_REGION", "").strip(),
            ),
            telephony_provider=os.getenv("TELEPHONY_PROVIDER", "local_sim").strip().lower(),
            telephony_enabled=telephony_enabled,
            fallback_did_number=fallback_did,
            reception_transfer_destination=reception_dest,
            emergency_transfer_destination=emergency_dest,
            transfer_enabled=raw_transfer_enabled.strip().lower() in {"1", "true", "yes"},
        )

