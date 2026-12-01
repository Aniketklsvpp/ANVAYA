"""Tests for OpenAPIBackendAdapter, service JWT auth, and live/mock mode switching."""

import asyncio
import jwt
import pytest

from anvaya_voice.agent import build_backend_client
from anvaya_voice.backend.auth import mint_service_jwt
from anvaya_voice.backend.mock_client import MockBackendClient
from anvaya_voice.backend.openapi_adapter import OpenAPIBackendAdapter
from anvaya_voice.config import BackendConfig, ConfigurationError, VoiceAgentConfig


def test_live_backend_mode_fails_clearly_when_unconfigured() -> None:
    cfg = VoiceAgentConfig(backend=BackendConfig(mode="live"))
    with pytest.raises(ConfigurationError, match="ANVAYA_BACKEND_BASE_URL"):
        build_backend_client(cfg)


def test_mock_backend_mode_returns_mock_client() -> None:
    cfg = VoiceAgentConfig(backend=BackendConfig(mode="mock"))
    client = build_backend_client(cfg)
    assert isinstance(client, MockBackendClient)
    assert client.is_mock_client is True


def test_service_jwt_claims_ttl_and_no_supervisor_scopes() -> None:
    secret = "test-only-ephemeral-secret-not-for-prod"
    token = mint_service_jwt(
        secret=secret,
        hospital_id="11111111-1111-1111-1111-111111111111",
        branch_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        call_id="3fa85f64-5717-4562-b3fc-2c963f66afa6",
        ttl_seconds=600,
    )
    decoded = jwt.decode(
        token,
        secret,
        algorithms=["HS256"],
        audience="anvaya-backend-api",
        issuer="anvaya-voice-agent",
    )
    assert decoded["hospital_id"] == "11111111-1111-1111-1111-111111111111"
    assert decoded["call_id"] == "3fa85f64-5717-4562-b3fc-2c963f66afa6"
    assert not any(s.startswith("supervisor:") for s in decoded["scopes"])

    with pytest.raises(ValueError, match="supervisor"):
        mint_service_jwt(secret=secret, scopes=["supervisor:resolve"])


def test_openapi_adapter_blocks_phi_mutation_without_verification_token() -> None:
    adapter = OpenAPIBackendAdapter(
        BackendConfig(
            mode="live",
            base_url="http://localhost:8000/api/v1",
            service_jwt_secret="test-only-ephemeral-secret",
            hospital_id="11111111-1111-1111-1111-111111111111",
            branch_id="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
        )
    )
    assert adapter.is_mock_client is False
    with pytest.raises(PermissionError, match="verified"):
        asyncio.run(
            adapter.submit_confirmed_action(
                "book_appointment",
                {
                    "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                    "journey_id": "44444444-4444-4444-4444-444444444444",
                    "patient_id": "77777777-7777-7777-7777-777777777777",
                    "slot_id": "88888888-8888-8888-8888-888888888888",
                },
            )
        )

