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


def test_verified_profile_language_is_returned_without_exposing_profile_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace
    from uuid import UUID

    from anvaya_voice.backend import openapi_adapter as adapter_module

    patient_id = UUID("77777777-7777-7777-7777-777777777777")
    call_id = UUID("3fa85f64-5717-4562-b3fc-2c963f66afa6")
    profile_request: dict[str, object] = {}

    async def verify_request(**kwargs):
        return SimpleNamespace(
            status_code=200,
            parsed=SimpleNamespace(
                verified=True,
                patient_id=patient_id,
                journey_id=UUID("44444444-4444-4444-4444-444444444444"),
                verification_token="test-verification-token",
                journey_state=SimpleNamespace(value="IDENTIFICATION_REQUIRED"),
                resumed_existing_journey=False,
            ),
        )

    async def profile_request_fn(**kwargs):
        profile_request.update(kwargs)
        return SimpleNamespace(
            status_code=200,
            parsed=SimpleNamespace(
                preferred_language="kn",
                full_name="Synthetic Patient",
                phone_number="+910000000000",
            ),
        )

    monkeypatch.setattr(
        adapter_module.verify_patient_challenge,
        "asyncio_detailed",
        verify_request,
    )
    monkeypatch.setattr(
        adapter_module.get_verified_patient,
        "asyncio_detailed",
        profile_request_fn,
    )
    adapter = OpenAPIBackendAdapter(
        BackendConfig(
            mode="live",
            base_url="http://127.0.0.1:8000/api/v1",
            service_jwt_secret="test-only-ephemeral-secret-at-least-32-bytes",
            hospital_id="11111111-1111-1111-1111-111111111111",
        )
    )
    adapter.call_id = call_id

    result = asyncio.run(
        adapter.verify_patient(
            verification_id="55555555-5555-5555-5555-555555555555",
            otp_code="123456",
        )
    )

    assert result.accepted is True
    assert result.details["preferred_language"] == "kn"
    assert set(result.details) == {
        "patient_id",
        "journey_id",
        "resumed_existing_journey",
        "preferred_language",
    }
    assert profile_request["x_verification_token"] == "test-verification-token"
    assert profile_request["x_hospital_id"] == "11111111-1111-1111-1111-111111111111"

