"""Application settings loaded from environment variables."""

from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed backend configuration matching `.env.example`."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "anvaya-backend"
    app_version: str = "1.0.0"
    app_env: str = "development"
    app_debug: bool = False
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    cors_allowed_origins: str = "http://localhost:5173"

    # Database
    database_url: str = "postgresql+asyncpg://anvaya_user:change_me_local_only@localhost:5432/anvaya"
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # JWT & Service Authentication
    jwt_secret_key: str = Field(default="dev-only-insecure-secret-change-in-prod-32bytes")
    jwt_algorithm: str = "HS256"
    jwt_allowed_algorithms: str = "HS256"
    jwt_access_token_ttl_minutes: int = 60
    voice_agent_jwt_issuer: str = "anvaya-voice-agent"
    supervisor_jwt_issuer: str = "anvaya-supervisor-auth"
    voice_agent_jwt_audience: str = "anvaya-backend-api"
    voice_agent_jwt_ttl_seconds: int = 600

    # Patient Verification & Notifications
    otp_provider_mode: str = "mock"
    otp_length: int = 6
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 3
    otp_rate_limit_window_seconds: int = 600
    otp_rate_limit_max_starts: int = 5
    verification_token_ttl_seconds: int = 1800
    notification_provider_mode: str = "mock"
    notification_event_triggers_enabled: bool = True
    whatsapp_enabled: bool = False
    whatsapp_api_version: str = "v21.0"
    whatsapp_phone_number_id: str = ""
    whatsapp_business_account_id: str = ""
    whatsapp_access_token: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_webhook_app_secret: str = ""
    sms_provider_mode: str = "mock"
    sms_api_url: str = ""
    sms_api_key: str = ""
    sms_sender_id: str = "ANVAYA"
    email_provider_mode: str = "mock"
    email_api_url: str = ""
    email_api_key: str = ""
    email_from_address: str = ""

    # Local patient receptionist (all model URLs are loopback-only by design)
    receptionist_session_ttl_seconds: int = 3600
    receptionist_demo_otp_enabled: bool = True
    local_llm_base_url: str = "http://127.0.0.1:11434"
    local_llm_model: str = "qwen2.5:1.5b"
    local_llm_timeout_seconds: float = 20.0
    local_stt_model: str = "tiny"
    local_stt_compute_type: str = "int8"
    local_tts_edge_enabled: bool = True
    local_tts_edge_timeout_seconds: float = 12.0
    local_tts_provider: str = "auto"
    local_tts_allow_sapi_fallback: bool = False
    local_tts_edge_voice_en: str = "en-IN-NeerjaExpressiveNeural"
    local_tts_edge_voice_hi: str = "hi-IN-SwaraNeural"
    local_tts_edge_voice_kn: str = "kn-IN-SapnaNeural"
    local_tts_edge_voice_hinglish: str = "en-US-AvaMultilingualNeural"
    elevenlabs_api_key: str = ""
    azure_speech_key: str = ""
    azure_speech_region: str = ""
    google_application_credentials: str = ""

    # Approved Knowledge & Local-First RAG
    rag_chunk_size_chars: int = 700
    rag_chunk_overlap_chars: int = 120
    rag_max_document_bytes: int = 262_144
    rag_min_relevance_score: float = 0.33
    rag_keyword_weight: float = 0.45
    rag_vector_weight: float = 0.55
    embedding_provider: str = "local_onnx"
    embedding_model_id: str = "Xenova/multilingual-e5-small"
    embedding_onnx_filename: str = "onnx/model_int8.onnx"
    embedding_dimensions: int = 384
    embedding_max_length: int = 256
    embedding_timeout_seconds: float = 10.0
    embedding_allow_remote_download: bool = False

    # Hospital Operations, HIS/EMR & Safety
    hospital_adapter_mode: str = "mock_his"
    his_fhir_base_url: str = ""
    his_fhir_auth_mode: str = "bearer"
    his_fhir_bearer_token: str = ""
    his_fhir_client_id: str = ""
    his_fhir_client_secret: str = ""
    his_fhir_token_url: str = ""
    his_timeout_seconds: float = 10.0
    his_max_retries: int = 2
    hospital_default_timezone: str = "Asia/Kolkata"
    appointment_slot_hold_seconds: int = 120
    safety_rules_strict_mode: bool = True
    sse_heartbeat_seconds: float = 15.0
    notification_max_retries: int = 2

    # Telephony & LiveKit SIP Integration
    telephony_provider: str = "local_sim"
    telephony_enabled: bool = False
    telephony_did: str = ""
    telephony_sip_uri: str = ""
    telephony_webhook_secret: str = ""
    telephony_replay_ttl_seconds: int = 300
    telephony_transfer_timeout_seconds: int = 20
    livekit_url: str = ""
    livekit_api_key: str = ""
    livekit_api_secret: str = ""
    livekit_sip_trunk_id: str = ""
    livekit_sip_dispatch_rule_id: str = ""
    livekit_sip_inbound_enabled: bool = False
    telephony_fallback_did: str = ""
    telephony_reception_destination: str = ""
    telephony_appointment_destination: str = ""
    telephony_emergency_destination: str = ""
    telephony_supervisor_destination: str = ""
    telephony_transfer_enabled: bool = False

    @model_validator(mode="after")
    def require_production_jwt_secret(self) -> "Settings":
        if self.app_env.strip().casefold() in {"prod", "production"}:
            secret = self.jwt_secret_key.strip()
            if (
                secret == "dev-only-insecure-secret-change-in-prod-32bytes"
                or len(secret) < 32
            ):
                raise ValueError(
                    "Production requires a unique JWT_SECRET_KEY with at least 32 characters."
                )
            if self.telephony_enabled:
                provider = self.telephony_provider.strip().casefold()
                if provider in {"", "none", "disabled", "local_sim"}:
                    raise ValueError(
                        "Production with TELEPHONY_ENABLED=true cannot use local_sim or disabled telephony provider."
                    )
                webhook_secret = self.telephony_webhook_secret.strip()
                if len(webhook_secret) < 32:
                    raise ValueError(
                        "Production with TELEPHONY_ENABLED=true requires TELEPHONY_WEBHOOK_SECRET of at least 32 characters."
                    )
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def allowed_jwt_algorithms_list(self) -> list[str]:
        return [a.strip() for a in self.jwt_allowed_algorithms.split(",") if a.strip()]

    @property
    def trusted_jwt_issuers(self) -> list[str]:
        return [self.voice_agent_jwt_issuer, self.supervisor_jwt_issuer]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
