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
        telephony_enabled=True,
        livekit=LiveKitConfig(
            url="wss://example.invalid",
            api_key="DO-NOT-PRINT-KEY",
            api_secret="DO-NOT-PRINT-SECRET",
            sip_trunk_id="ST-test",
            sip_dispatch_rule_id="DR-test",
            sip_inbound_enabled=True,
        ),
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


def test_invalid_dialed_metadata_rejected_while_bad_caller_sanitized_without_drop():
    invalid_did = CallTelephonyContext(
        external_call_sid="lk-invalid",
        dialed_number="not-a-did",
        caller_number=None,
    )
    issues = validate_inbound_call_metadata(invalid_did)
    assert any("DID" in issue or "route" in issue for issue in issues)

    # Spaced, IDD, withheld, and malformed caller numbers sanitize cleanly without dropping calls
    class _MessySipRoom:
        remote_participants = {
            "p1": type(
                "_P",
                (),
                {
                    "identity": "sip_caller",
                    "attributes": {
                        "sip.trunkPhoneNumber": "sip:+918040001100@anvaya-blr.sip.livekit.cloud:5061;transport=tls",
                        "sip.phoneNumber": "bad<script>",
                        "sip.callID": "sip-cid-12345",
                    },
                },
            )()
        }

    class _MessyCtx:
        room = _MessySipRoom()

    sanitized_ctx = resolve_call_telephony_context(room_name="anvaya-call-messy", job_context=_MessyCtx())
    assert sanitized_ctx.dialed_number == "+918040001100"
    assert sanitized_ctx.caller_number is None
    assert sanitized_ctx.caller_id_status == "MALFORMED"
    assert sanitized_ctx.sip_call_id == "sip-cid-12345"
    assert validate_inbound_call_metadata(sanitized_ctx) == []

    for withheld in ("anonymous", "private", "unavailable", "withheld", "restricted"):
        class _WhRoom:
            metadata = {"sip.trunkPhoneNumber": "+918040001100", "sip.phoneNumber": withheld}

        class _WhCtx:
            room = _WhRoom()

        wh_ctx = resolve_call_telephony_context(room_name="anvaya-call-wh", job_context=_WhCtx())
        assert wh_ctx.caller_number is None
        assert wh_ctx.caller_id_status == "WITHHELD"
        assert validate_inbound_call_metadata(wh_ctx) == []

    class _SpacedRoom:
        metadata = {
            "sip.trunkPhoneNumber": "00918040001100",
            "sip.phoneNumber": '"Patient" <sips:+91 98450-01122@sip.exotel.in;user=phone>',
        }

    class _SpacedCtx:
        room = _SpacedRoom()

    spaced_ctx = resolve_call_telephony_context(room_name="anvaya-call-spaced", job_context=_SpacedCtx())
    assert spaced_ctx.dialed_number == "+918040001100"
    assert spaced_ctx.caller_number == "+919845001122"
    assert spaced_ctx.caller_id_status == "VALID"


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


def test_livekit_sip_ids_and_reconciled_telephony_vars_loaded_from_env(monkeypatch):
    monkeypatch.setenv("LIVEKIT_SIP_TRUNK_ID", "ST-environment-test")
    monkeypatch.setenv("LIVEKIT_SIP_DISPATCH_RULE_ID", "DR-environment-test")
    monkeypatch.setenv("LIVEKIT_SIP_INBOUND_ENABLED", "true")
    monkeypatch.setenv("TELEPHONY_ENABLED", "true")
    monkeypatch.setenv("TELEPHONY_PROVIDER", "exotel")
    monkeypatch.setenv("TELEPHONY_FALLBACK_DID", "+918040001100")
    monkeypatch.setenv("TELEPHONY_RECEPTION_DESTINATION", "+918040009999")
    monkeypatch.setenv("TELEPHONY_TRANSFER_ENABLED", "true")
    config = VoiceAgentConfig.from_env(Path("/nonexistent/anvaya.env"))
    assert config.livekit.sip_trunk_id == "ST-environment-test"
    assert config.livekit.sip_dispatch_rule_id == "DR-environment-test"
    assert config.livekit.sip_inbound_enabled is True
    assert config.telephony_enabled is True
    assert config.telephony_provider == "exotel"
    assert config.fallback_did_number == "+918040001100"
    assert config.reception_transfer_destination == "+918040009999"
    assert config.transfer_enabled is True

    # Readiness respects LIVEKIT_SIP_INBOUND_ENABLED=false
    disabled_report = get_livekit_readiness_report(
        VoiceAgentConfig(
            telephony_enabled=False,
            livekit=LiveKitConfig(
                url="wss://example.invalid",
                api_key="k",
                api_secret="s",
                sip_trunk_id="ST-1",
                sip_dispatch_rule_id="SDR-1",
                sip_inbound_enabled=False,
            ),
        )
    )
    assert disabled_report["sip_trunk_configured"] is False
    assert disabled_report["sip_dispatch_configured"] is False
    assert disabled_report["pstn_ready"] is False


def test_livekit_sip_participant_attributes_and_indian_did_routing():
    class _SipParticipant:
        identity = "sip_+919876543210"
        attributes = {
            "sip.trunkPhoneNumber": "sip:+918040001100@example.sip.livekit.cloud",
            "sip.phoneNumber": "+919876543210",
            "forwarded_from": "+919000009999",
        }

    class _SipRoom:
        remote_participants = {"p1": _SipParticipant()}

    class _SipContext:
        room = _SipRoom()

    context = resolve_call_telephony_context(
        room_name="anvaya-call-lk-99",
        job_context=_SipContext(),
    )
    assert context.dialed_number == "+918040001100"
    assert context.caller_number == "+919876543210"
    assert validate_inbound_call_metadata(context) == []


def test_forwarding_and_jio_number_fields_are_redacted_from_voice_logs(caplog):
    import logging

    from anvaya_voice.logging_utils import get_structured_logger, log_event

    logger = get_structured_logger("test.telephony.redaction")
    with caplog.at_level(logging.INFO):
        log_event(
            logger,
            "sip_inbound",
            session_id="anvaya-call-redact",
            forwarded_from="+919000009999",
            jio_number="+919000009999",
            trunk_phone="+918040001100",
        )
    joined = "\n".join(rec.message for rec in caplog.records)
    assert "+919000009999" not in joined
    assert "+918040001100" not in joined
    assert "[REDACTED]" in joined
