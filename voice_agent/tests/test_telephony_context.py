import asyncio
from pathlib import Path

from anvaya_voice.config import GeminiConfig, LiveKitConfig, SpeechConfig, VoiceAgentConfig
from anvaya_voice.telephony import (
    CallTelephonyContext,
    TelephonyTransferAdapter,
    TransferOutcome,
    get_livekit_readiness_report,
    resolve_call_telephony_context,
    validate_inbound_call_metadata,
    validate_livekit_sip_configuration,
)


class _Room:
    metadata = {
        "dialed_number": "+918040001100",
        "caller_number": "+919876543210",
        "participant_identity": "sip-participant-1",
    }


class _Context:
    room = _Room()


def test_resolves_sip_metadata_for_backend_call():
    context = resolve_call_telephony_context(
        room_name="lk-sip-room-1",
        job_context=_Context(),
        fallback_did_number="+918040009999",
    )
    assert context.external_call_sid == "lk-sip-room-1"
    assert context.dialed_number == "+918040001100"
    assert context.caller_number == "+919876543210"
    assert context.participant_identity == "sip-participant-1"


def test_missing_dialed_number_has_no_configured_fallback():
    class _EmptyRoom:
        metadata = {}

    class _EmptyContext:
        room = _EmptyRoom()

    context = resolve_call_telephony_context(
        room_name="lk-sip-room-2",
        job_context=_EmptyContext(),
    )
    assert context.dialed_number is None


def test_transfer_adapter_never_claims_connection_without_provider():
    adapter = TelephonyTransferAdapter(
        transfer_enabled=True,
        reception_destination="sip:reception@example.invalid",
    )
    result = asyncio.run(adapter.request_transfer(emergency=False))
    assert result.outcome == TransferOutcome.REQUESTED
    assert result.destination == "sip:reception@example.invalid"


def test_transfer_adapter_reports_disabled_or_missing_destination():
    disabled = asyncio.run(
        TelephonyTransferAdapter(
            transfer_enabled=False,
            reception_destination="sip:reception@example.invalid",
        ).request_transfer()
    )
    missing = asyncio.run(
        TelephonyTransferAdapter(
            transfer_enabled=True,
            reception_destination="",
        ).request_transfer()
    )
    assert disabled.outcome == TransferOutcome.NOT_CONFIGURED
    assert missing.outcome == TransferOutcome.NOT_CONFIGURED


def test_missing_livekit_sip_trunk_and_dispatch_are_reported():
    config = VoiceAgentConfig(
        livekit=LiveKitConfig(
            url="wss://example.invalid",
            api_key="test-key",
            api_secret="test-secret",
        )
    )
    issues = validate_livekit_sip_configuration(config)
    assert any("SIP trunk" in issue for issue in issues)
    assert any("SIP dispatch" in issue for issue in issues)


def test_readiness_report_never_contains_secret_values():
    config = VoiceAgentConfig(
        livekit=LiveKitConfig(
            url="wss://example.invalid",
            api_key="DO-NOT-PRINT-KEY",
            api_secret="DO-NOT-PRINT-SECRET",
            sip_trunk_id="ST-test",
            sip_dispatch_rule_id="DR-test",
        )
    )
    report = get_livekit_readiness_report(config)
    serialized = repr(report)
    assert "DO-NOT-PRINT-KEY" not in serialized
    assert "DO-NOT-PRINT-SECRET" not in serialized
    assert report["sip_trunk_configured"] is True
    assert report["sip_dispatch_configured"] is True


def test_provider_readiness_requires_credentials_for_selected_plugins(tmp_path):
    missing = get_livekit_readiness_report(
        VoiceAgentConfig(
            gemini=GeminiConfig(),
            speech=SpeechConfig(
                stt_provider="deepgram",
                tts_provider="google",
                google_credentials_path=str(tmp_path / "missing.json"),
            ),
        )
    )
    assert missing["stt_configured"] is False
    assert missing["tts_configured"] is False
    assert missing["llm_configured"] is False

    credentials = tmp_path / "google.json"
    credentials.write_text("{}", encoding="utf-8")
    configured = get_livekit_readiness_report(
        VoiceAgentConfig(
            gemini=GeminiConfig(api_key="test-key"),
            speech=SpeechConfig(
                stt_provider="deepgram",
                tts_provider="google",
                deepgram_api_key="test-key",
                google_credentials_path=str(credentials),
            ),
        )
    )
    assert configured["stt_configured"] is True
    assert configured["tts_configured"] is True
    assert configured["llm_configured"] is True


def test_invalid_dialed_and_caller_metadata_are_rejected():
    invalid_did = resolve_call_telephony_context(
        room_name="lk-invalid",
        job_context=_Context(),
        fallback_did_number="not-a-did",
    )
    invalid_did = CallTelephonyContext(
        external_call_sid=invalid_did.external_call_sid,
        dialed_number="not-a-did",
        caller_number="***",
    )
    issues = validate_inbound_call_metadata(invalid_did)
    assert any("DID" in issue or "route" in issue for issue in issues)
    assert any("Caller" in issue for issue in issues)


def test_missing_tenant_routing_metadata_is_rejected():
    context = CallTelephonyContext(
        external_call_sid="lk-no-did",
        dialed_number=None,
        caller_number=None,
    )
    issues = validate_inbound_call_metadata(context)
    assert "Dialed DID or called-number metadata is missing." in issues


def test_duplicate_context_keeps_the_same_external_call_sid():
    first = resolve_call_telephony_context(
        room_name="lk-duplicate",
        job_context=_Context(),
    )
    second = resolve_call_telephony_context(
        room_name="lk-duplicate",
        job_context=_Context(),
    )
    assert first.external_call_sid == second.external_call_sid


def test_livekit_sip_ids_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("LIVEKIT_SIP_TRUNK_ID", "ST-environment-test")
    monkeypatch.setenv("LIVEKIT_SIP_DISPATCH_RULE_ID", "DR-environment-test")
    config = VoiceAgentConfig.from_env(Path("/nonexistent/anvaya.env"))
    assert config.livekit.sip_trunk_id == "ST-environment-test"
    assert config.livekit.sip_dispatch_rule_id == "DR-environment-test"
