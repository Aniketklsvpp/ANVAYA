"""Application settings loaded from environment variables."""

from functools import lru_cache
from pydantic import Field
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
    otp_length: int = 6
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 3
    otp_rate_limit_window_seconds: int = 600
    otp_rate_limit_max_starts: int = 5
    verification_token_ttl_seconds: int = 1800
    notification_provider_mode: str = "mock"

    # Hospital Operations & Safety
    hospital_adapter_mode: str = "mock_his"
    hospital_default_timezone: str = "Asia/Kolkata"
    appointment_slot_hold_seconds: int = 120
    safety_rules_strict_mode: bool = True
    sse_heartbeat_seconds: float = 15.0
    notification_max_retries: int = 2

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
