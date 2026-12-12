"""Phase 15 telephony webhook, DID tenant routing, replay guard, and human transfer tests."""

from __future__ import annotations

import asyncio
import json
import time
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.common.enums import TransferDestinationType, TransferState
from app.core.config import Settings
from app.core.logging import JsonLogFormatter
from app.models.journey import CallSession
from app.models.reliability import AuditLog
from app.models.safety import EscalationRecord
from app.models.telephony import TelephonyEvent
from app.seed import BRANCH_BGR_ID, HOSPITAL_ID
from app.telephony.adapters import (
    CloudSipTelephonyAdapter,
    LiveKitSipTelephonyAdapter,
    NullTelephonyAdapter,
    TelephonyCapabilities,
    TelephonyDispatchResult,
    TelephonyTransferDispatchResult,
    UnknownTelephonyAdapter,
    build_telephony_adapter,
)
from app.telephony.service import compute_hmac_sha256_signature
from app.tests.conftest import assert_matches_openapi, make_supervisor_headers, make_voice_headers

HOSPITAL_SECOND_ID = UUID("22222222-2222-2222-2222-222222222222")


class _SimulatedLiveTransferAdapter:
    provider_name = "livekit_sip_sim"

    def __init__(self, *, allow_dispatch: bool = True, transfer_accepted: bool = True) -> None:
        self.allow_dispatch = allow_dispatch
        self.transfer_accepted = transfer_accepted

    def evaluate_readiness(self) -> dict[str, object]:
        return {
            "livekit_connectivity_ready": True,
            "sip_trunk_ready": True,
            "inbound_dispatch_ready": self.allow_dispatch,
            "human_transfer_ready": self.transfer_accepted,
            "pstn_operational": False,
            "detail": "Simulated adapter for Phase 15 integration verification.",
        }

    async def dispatch_inbound_call(
        self,
        *,
        external_call_sid: str,
        hospital_id: str,
        branch_id: str | None,
        dialed_number: str,
    ) -> TelephonyDispatchResult:
        if not self.allow_dispatch:
            return TelephonyDispatchResult(
                dispatched=False,
                detail="Simulated SIP trunk capacity failure.",
            )
        return TelephonyDispatchResult(
            dispatched=True,
            room_name=f"room-{external_call_sid}",
            detail="Dispatched to room.",
        )

    async def initiate_transfer(
        self,
        *,
        external_call_sid: str,
        destination_type: TransferDestinationType,
        destination_target: str,
    ) -> TelephonyTransferDispatchResult:
        if not self.transfer_accepted:
            return TelephonyTransferDispatchResult(
                state=TransferState.TRANSFER_FAILED,
                failure_reason="Simulated SIP REFER rejected.",
            )
        return TelephonyTransferDispatchResult(
            state=TransferState.TRANSFER_REQUESTED,
            provider_ref=f"refer-{external_call_sid}",
        )


def _signed_headers(raw_body: bytes, secret: str) -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "X-Anvaya-Signature": f"sha256={compute_hmac_sha256_signature(raw_body, secret)}",
    }


@pytest.mark.asyncio
async def test_livekit_configuration_does_not_claim_connectivity_or_provider_actions(
    test_settings: Settings,
) -> None:
    disabled_settings = test_settings.model_copy(
        update={
            "telephony_enabled": False,
            "livekit_sip_inbound_enabled": False,
            "livekit_url": "wss://sandbox.example.invalid",
            "livekit_api_key": "synthetic-test-key",
            "livekit_api_secret": "synthetic-test-secret",
            "livekit_sip_trunk_id": "synthetic-trunk",
            "livekit_sip_dispatch_rule_id": "synthetic-dispatch-rule",
            "telephony_transfer_enabled": True,
            "telephony_reception_destination": "sip:reception@example.invalid",
        }
    )
    disabled_adapter = LiveKitSipTelephonyAdapter(disabled_settings)
    disabled_caps = disabled_adapter.capabilities()
    disabled_readiness = disabled_adapter.evaluate_readiness()
    assert disabled_caps == TelephonyCapabilities()
    assert disabled_readiness["sip_trunk_ready"] is False
    assert disabled_readiness["inbound_dispatch_ready"] is False
    assert disabled_readiness["pstn_operational"] is False

    enabled_settings = disabled_settings.model_copy(
        update={
            "telephony_enabled": True,
            "livekit_sip_inbound_enabled": True,
        }
    )
    adapter = LiveKitSipTelephonyAdapter(enabled_settings)
    caps = adapter.capabilities()
    assert caps.sip_connectivity is True
    assert caps.livekit_compatible is True
    assert caps.caller_id_preservation is False

    readiness = adapter.evaluate_readiness()
    assert readiness["livekit_connectivity_ready"] is False
    assert readiness["sip_trunk_ready"] is False
    assert readiness["inbound_dispatch_ready"] is False
    assert readiness["human_transfer_ready"] is False
    assert readiness["pstn_operational"] is False

    dispatch = await adapter.dispatch_inbound_call(
        external_call_sid="synthetic-call",
        hospital_id=str(HOSPITAL_SECOND_ID),
        branch_id=None,
        dialed_number="+910000000000",
    )
    transfer = await adapter.initiate_transfer(
        external_call_sid="synthetic-call",
        destination_type=TransferDestinationType.RECEPTION_DESK,
        destination_target="sip:reception@example.invalid",
    )
    assert dispatch.dispatched is False
    assert transfer.state is TransferState.TRANSFER_FAILED
    assert transfer.provider_ref is None


@pytest.mark.asyncio
async def test_telephony_readiness_and_signed_inbound_lifecycle(client, test_settings: Settings, session_factory):
    # Configure webhook secret cleanly for this test
    test_settings.telephony_webhook_secret = "phase15-test-webhook-secret-32chars"
    sup_headers = make_supervisor_headers(test_settings)
    voice_headers = make_voice_headers(test_settings)

    # Voice agent cannot access supervisor readiness
    r_denied = await client.get("/api/v1/telephony/readiness", headers=voice_headers)
    assert r_denied.status_code == 403

    r_ready = await client.get("/api/v1/telephony/readiness", headers=sup_headers)
    assert r_ready.status_code == 200
    assert_matches_openapi("GET", "/telephony/readiness", 200, r_ready.json())
    assert r_ready.json()["pstn_operational"] is False
    assert r_ready.json()["local_voice_worker_ready"] is True

    # Unsigned or tampered signature -> 401
    bad_payload = {
        "provider_event_id": "evt-bad-sig-1",
        "provider_name": "livekit_sip",
        "external_call_sid": "sip-call-bad-1",
        "event_type": "INBOUND_RINGING",
        "dialed_number": "+918040001100",
    }
    r_bad_sig = await client.post(
        "/api/v1/telephony/webhooks/inbound",
        json=bad_payload,
        headers={"X-Anvaya-Signature": "sha256=deadbeef"},
    )
    assert r_bad_sig.status_code == 401

    # Expired replay window -> 401
    expired_payload = {
        **bad_payload,
        "provider_event_id": "evt-expired-1",
        "timestamp_epoch": int(time.time()) - 900,
    }
    raw_exp = json.dumps(expired_payload).encode("utf-8")
    r_exp = await client.post(
        "/api/v1/telephony/webhooks/inbound",
        content=raw_exp,
        headers=_signed_headers(raw_exp, test_settings.telephony_webhook_secret),
    )
    assert r_exp.status_code == 401

    # Unknown DID -> 404 (no tenant leakage)
    unknown_did = {
        "provider_event_id": "evt-unknown-did",
        "provider_name": "livekit_sip",
        "external_call_sid": "sip-unknown-1",
        "event_type": "INBOUND_RINGING",
        "dialed_number": "+919999999999",
        "timestamp_epoch": int(time.time()),
    }
    raw_unk = json.dumps(unknown_did).encode("utf-8")
    r_unk = await client.post(
        "/api/v1/telephony/webhooks/inbound",
        content=raw_unk,
        headers=_signed_headers(raw_unk, test_settings.telephony_webhook_secret),
    )
    assert r_unk.status_code == 404

    # Valid signed inbound call for seeded BGR DID (+918040001001)
    call_sid = f"sip-call-{uuid4().hex[:8]}"
    inbound_payload = {
        "provider_event_id": f"evt-in-{call_sid}",
        "provider_name": "livekit_sip",
        "external_call_sid": call_sid,
        "event_type": "INBOUND_RINGING",
        "dialed_number": "+918040001100",
        "caller_number": "+919845001122",
        "language": "kn",
        "timestamp_epoch": int(time.time()),
    }
    raw_in = json.dumps(inbound_payload).encode("utf-8")
    r_in = await client.post(
        "/api/v1/telephony/webhooks/inbound",
        content=raw_in,
        headers=_signed_headers(raw_in, test_settings.telephony_webhook_secret),
    )
    assert r_in.status_code == 200
    body_in = r_in.json()
    assert_matches_openapi("POST", "/telephony/webhooks/inbound", 200, body_in)
    assert body_in["accepted"] is True
    assert body_in["duplicate"] is False
    assert body_in["hospital_id"] == str(HOSPITAL_ID)
    assert body_in["branch_id"] == str(BRANCH_BGR_ID)
    assert body_in["call_status"] == "ACTIVE"

    # Duplicate webhook replay (same provider_event_id) is idempotent
    r_dup = await client.post(
        "/api/v1/telephony/webhooks/inbound",
        content=raw_in,
        headers=_signed_headers(raw_in, test_settings.telephony_webhook_secret),
    )
    assert r_dup.status_code == 200
    assert r_dup.json()["duplicate"] is True
    assert r_dup.json()["call_id"] == body_in["call_id"]

    # Call interruption / timeout / end transitions call to ENDED
    end_payload = {
        "provider_event_id": f"evt-drop-{call_sid}",
        "provider_name": "livekit_sip",
        "external_call_sid": call_sid,
        "event_type": "CALL_INTERRUPTED",
        "dialed_number": "+918040001100",
        "timestamp_epoch": int(time.time()),
    }
    raw_end = json.dumps(end_payload).encode("utf-8")
    r_end = await client.post(
        "/api/v1/telephony/webhooks/inbound",
        content=raw_end,
        headers=_signed_headers(raw_end, test_settings.telephony_webhook_secret),
    )
    assert r_end.status_code == 200
    assert r_end.json()["call_status"] == "DROPPED"

    # Dispatch failure logs TelephonyEvent cleanly without creating CallSession
    client.app.state.telephony_adapter = _SimulatedLiveTransferAdapter(allow_dispatch=False)
    try:
        fail_sid = f"sip-fail-{uuid4().hex[:8]}"
        fail_payload = {
            "provider_event_id": f"evt-fail-{fail_sid}",
            "provider_name": "livekit_sip",
            "external_call_sid": fail_sid,
            "event_type": "INBOUND_RINGING",
            "dialed_number": "+918040001100",
            "timestamp_epoch": int(time.time()),
        }
        raw_fail = json.dumps(fail_payload).encode("utf-8")
        r_fail = await client.post(
            "/api/v1/telephony/webhooks/inbound",
            content=raw_fail,
            headers=_signed_headers(raw_fail, test_settings.telephony_webhook_secret),
        )
        assert r_fail.status_code == 200
        assert r_fail.json()["accepted"] is False
        assert r_fail.json()["call_status"] == "DISPATCH_FAILED"
    finally:
        client.app.state.telephony_adapter = None

    async with session_factory() as s:
        events = (await s.execute(select(TelephonyEvent))).scalars().all()
        assert len(events) >= 3


@pytest.mark.asyncio
async def test_human_transfer_five_stage_lifecycle_and_isolation(client, test_settings: Settings, session_factory):
    test_settings.telephony_webhook_secret = "phase15-transfer-secret-atleast32bytes"
    voice_headers = make_voice_headers(test_settings)
    sup_headers = make_supervisor_headers(test_settings)
    sup_other = make_supervisor_headers(test_settings, hospital_id=HOSPITAL_SECOND_ID)

    # Create call & escalation
    r_call = await client.post(
        "/api/v1/calls",
        json={"external_call_sid": f"tr-{uuid4().hex[:8]}", "channel": "PSTN", "dialed_number": "+918040001100", "language": "en"},
        headers=voice_headers,
    )
    assert r_call.status_code == 201
    call_id = r_call.json()["call_id"]
    journey_id = r_call.json()["journey_id"]

    r_esc = await client.post(
        "/api/v1/escalations",
        json={
            "call_id": call_id,
            "journey_id": journey_id,
            "is_patient_verified": False,
            "reason_code": "CLINICAL_RED_FLAG",
            "severity": "CRITICAL",
            "summary": "Chest tightness reported.",
            "recommended_next_action": "Transfer to emergency desk immediately.",
        },
        headers={**voice_headers, "Idempotency-Key": f"esc-{uuid4().hex}"},
    )
    assert r_esc.status_code == 201
    assert_matches_openapi("POST", "/escalations", 201, r_esc.json())
    assert r_esc.json()["transfer_state"] == "STAFF_NOTIFIED"
    esc_id = r_esc.json()["escalation_id"]

    # Cross-hospital supervisor cannot transfer another hospital's escalation -> 404
    r_cross = await client.post(
        f"/api/v1/telephony/escalations/{esc_id}/transfer",
        json={"destination_type": "EMERGENCY_DESK"},
        headers=sup_other,
    )
    assert r_cross.status_code == 404

    # Default local_sim adapter fails honestly with structured fallback instructions
    r_fail_tx = await client.post(
        f"/api/v1/telephony/escalations/{esc_id}/transfer",
        json={"destination_type": "RECEPTION_DESK"},
        headers=sup_headers,
    )
    assert r_fail_tx.status_code == 200
    assert_matches_openapi("POST", "/telephony/escalations/{escalation_id}/transfer", 200, r_fail_tx.json())
    assert r_fail_tx.json()["transfer_state"] == "TRANSFER_FAILED"
    assert r_fail_tx.json()["fallback_instructions"]

    # Simulated SIP REFER transfer -> TRANSFER_REQUESTED -> webhook TRANSFER_ACCEPTED -> TRANSFER_COMPLETED
    prev_dest = test_settings.telephony_emergency_destination
    test_settings.telephony_emergency_destination = "+918040009999"
    client.app.state.telephony_adapter = _SimulatedLiveTransferAdapter(transfer_accepted=True)
    try:
        r_req = await client.post(
            f"/api/v1/telephony/escalations/{esc_id}/transfer",
            json={"destination_type": "EMERGENCY_DESK", "notes": "Urgent triage handoff"},
            headers=sup_headers,
        )
        assert r_req.status_code == 200
        assert r_req.json()["transfer_state"] == "TRANSFER_REQUESTED"
        assert r_req.json()["provider_ref"]
        assert r_req.json()["destination_masked"]
    finally:
        client.app.state.telephony_adapter = None
        test_settings.telephony_emergency_destination = prev_dest

    for idx, state in enumerate(("TRANSFER_ACCEPTED", "TRANSFER_COMPLETED"), start=1):
        cb = {
            "provider_event_id": f"tx-cb-{esc_id}-{idx}",
            "provider_name": "livekit_sip",
            "escalation_id": esc_id,
            "hospital_id": str(HOSPITAL_ID),
            "call_id": call_id,
            "transfer_state": state,
            "provider_ref": f"refer-{idx}",
            "timestamp_epoch": int(time.time()),
        }
        raw_cb = json.dumps(cb).encode("utf-8")
        r_cb = await client.post(
            "/api/v1/telephony/webhooks/transfer-status",
            content=raw_cb,
            headers=_signed_headers(raw_cb, test_settings.telephony_webhook_secret),
        )
        assert r_cb.status_code == 200
        assert_matches_openapi("POST", "/telephony/webhooks/transfer-status", 200, r_cb.json())
        assert r_cb.json()["transfer_state"] == state

    conflicting_callback = {
        "provider_event_id": f"tx-cb-{esc_id}-1",
        "provider_name": "livekit_sip",
        "escalation_id": esc_id,
        "hospital_id": str(HOSPITAL_ID),
        "call_id": call_id,
        "transfer_state": "TRANSFER_FAILED",
        "timestamp_epoch": int(time.time()),
    }
    raw_conflicting_callback = json.dumps(conflicting_callback).encode("utf-8")
    r_conflicting_callback = await client.post(
        "/api/v1/telephony/webhooks/transfer-status",
        content=raw_conflicting_callback,
        headers=_signed_headers(raw_conflicting_callback, test_settings.telephony_webhook_secret),
    )
    assert r_conflicting_callback.status_code == 409

    wrong_tenant = {
        "provider_event_id": f"tx-cb-wrong-{esc_id}",
        "provider_name": "livekit_sip",
        "escalation_id": esc_id,
        "hospital_id": str(HOSPITAL_SECOND_ID),
        "call_id": call_id,
        "transfer_state": "TRANSFER_FAILED",
        "timestamp_epoch": int(time.time()),
    }
    raw_wrong_tenant = json.dumps(wrong_tenant).encode("utf-8")
    r_wrong_tenant = await client.post(
        "/api/v1/telephony/webhooks/transfer-status",
        content=raw_wrong_tenant,
        headers=_signed_headers(raw_wrong_tenant, test_settings.telephony_webhook_secret),
    )
    assert r_wrong_tenant.status_code == 404

    wrong_call = {
        "provider_event_id": f"tx-cb-wrong-call-{esc_id}",
        "provider_name": "livekit_sip",
        "escalation_id": esc_id,
        "hospital_id": str(HOSPITAL_ID),
        "call_id": str(uuid4()),
        "transfer_state": "TRANSFER_FAILED",
        "timestamp_epoch": int(time.time()),
    }
    raw_wrong_call = json.dumps(wrong_call).encode("utf-8")
    r_wrong_call = await client.post(
        "/api/v1/telephony/webhooks/transfer-status",
        content=raw_wrong_call,
        headers=_signed_headers(raw_wrong_call, test_settings.telephony_webhook_secret),
    )
    assert r_wrong_call.status_code == 404

    async with session_factory() as s:
        rec = (
            await s.execute(select(EscalationRecord).where(EscalationRecord.id == UUID(esc_id)))
        ).scalar_one()
        assert rec.transfer_state == "TRANSFER_COMPLETED"

    r_get = await client.get(f"/api/v1/escalations/{esc_id}", headers=sup_headers)
    assert r_get.status_code == 200
    assert r_get.json()["transfer_state"] == "TRANSFER_COMPLETED"


@pytest.mark.asyncio
async def test_indian_cloud_did_formats_caller_id_preservation_and_jio_privacy(
    client,
    test_settings: Settings,
    session_factory,
    caplog,
):
    """Cloud-telephony DID variants normalize cleanly while forwarded personal numbers stay private."""
    import logging

    prev_secret = test_settings.telephony_webhook_secret
    test_settings.telephony_webhook_secret = "phase15-jio-cloud-did-secret-32"
    try:
        voice_headers = make_voice_headers(test_settings)
        # Hospital resolution supports 10-digit, 0-prefixed, 91-prefixed, +91, and SIP URI formats
        for variant in ("8040001100", "08040001100", "918040001100", "sip:+918040001100@cloud.in"):
            r_res = await client.get(
                "/api/v1/hospitals/resolve",
                params={"did_number": variant},
                headers=voice_headers,
            )
            assert r_res.status_code == 200, f"Failed resolving variant={variant}"
            assert r_res.json()["hospital_id"] == str(HOSPITAL_ID)
            assert r_res.json()["branch"]["branch_id"] == str(BRANCH_BGR_ID)

        # Inbound webhook forwarded via cloud DID preserves patient CLI while shielding personal Jio number
        private_jio_sim = "+919000009999"
        call_sid = f"cloud-did-{uuid4().hex[:8]}"
        inbound_payload = {
            "provider_event_id": f"evt-{call_sid}",
            "provider_name": "indian_cloud_sip",
            "external_call_sid": call_sid,
            "event_type": "INBOUND_RINGING",
            "dialed_number": "8040001100",
            "caller_number": "9876543210",
            "language": "kn",
            "timestamp_epoch": int(time.time()),
            "metadata": {"forwarded_from": private_jio_sim},
        }
        raw_in = json.dumps(inbound_payload).encode("utf-8")
        with caplog.at_level(logging.INFO):
            r_in = await client.post(
                "/api/v1/telephony/webhooks/inbound",
                content=raw_in,
                headers=_signed_headers(raw_in, test_settings.telephony_webhook_secret),
            )
        assert r_in.status_code == 200
        body = r_in.json()
        assert body["accepted"] is True
        assert body["hospital_id"] == str(HOSPITAL_ID)
        assert body["branch_id"] == str(BRANCH_BGR_ID)

        async with session_factory() as s:
            call = (
                await s.execute(select(CallSession).where(CallSession.id == UUID(body["call_id"])))
            ).scalar_one()
            # Normalized CLI preserved on call session while identity remains unverified until OTP
            assert call.caller_number == "+919876543210"
            assert call.dialed_number == "+918040001100"
            assert call.is_patient_verified is False

            audits = (
                await s.execute(select(AuditLog).where(AuditLog.call_id == call.id))
            ).scalars().all()
            assert private_jio_sim not in json.dumps([a.metadata_json for a in audits])

        # Verify JsonLogFormatter redacts personal forwarding/phone extra fields
        fmt = JsonLogFormatter()
        rec = logging.LogRecord(
            name="anvaya.telephony",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="inbound_forward_check",
            args=(),
            exc_info=None,
        )
        rec.extra_fields = {"forwarded_from": private_jio_sim, "caller_number": "+919876543210"}
        formatted = fmt.format(rec)
        assert private_jio_sim not in formatted
        assert "+919876543210" not in formatted
    finally:
        test_settings.telephony_webhook_secret = prev_secret


@pytest.mark.asyncio
async def test_provider_abstraction_unknown_disabled_capabilities_timeout_and_caller_edge_cases(
    client,
    test_settings: Settings,
    session_factory,
):
    """Covers none/unknown providers, explicit capability flags, timeouts, out-of-order, and CLI edge cases."""
    # 1. None/disabled and unknown providers fail safely without masquerading as local_sim
    none_adapter = build_telephony_adapter(Settings(app_env="test", telephony_provider="none"))
    assert isinstance(none_adapter, NullTelephonyAdapter)
    assert none_adapter.capabilities() == TelephonyCapabilities()

    unk_adapter = build_telephony_adapter(
        Settings(app_env="test", telephony_provider="mystery_vendor")
    )
    assert isinstance(unk_adapter, UnknownTelephonyAdapter)
    assert unk_adapter.evaluate_readiness()["pstn_operational"] is False
    unk_tx = await unk_adapter.initiate_transfer(
        external_call_sid="sid-unk",
        destination_type=TransferDestinationType.RECEPTION_DESK,
        destination_target="+918040009999",
    )
    assert unk_tx.state == TransferState.TRANSFER_FAILED

    # 2. Exotel/Ozonetel cloud SIP adapter stays disabled when TELEPHONY_ENABLED=false, honest when enabled
    exotel_disabled = build_telephony_adapter(
        Settings(
            app_env="test",
            telephony_provider="exotel",
            telephony_enabled=False,
            telephony_did="+918040001100",
        )
    )
    assert isinstance(exotel_disabled, CloudSipTelephonyAdapter)
    assert exotel_disabled.capabilities() == TelephonyCapabilities()
    assert exotel_disabled.evaluate_readiness()["pstn_operational"] is False

    exotel_adapter = build_telephony_adapter(
        Settings(
            app_env="test",
            telephony_provider="exotel",
            telephony_enabled=True,
            telephony_did="+918040001100",
        )
    )
    assert isinstance(exotel_adapter, CloudSipTelephonyAdapter)
    assert exotel_adapter.capabilities().inbound_did is True
    assert exotel_adapter.capabilities().caller_id_preservation is False
    assert exotel_adapter.capabilities().sip_refer_transfer is False

    # Readiness endpoint exposes capabilities & safe flags
    sup_headers = make_supervisor_headers(test_settings)
    r_ready = await client.get("/api/v1/telephony/readiness", headers=sup_headers)
    assert r_ready.status_code == 200
    assert_matches_openapi("GET", "/telephony/readiness", 200, r_ready.json())
    assert "capabilities" in r_ready.json()
    assert r_ready.json()["capabilities"]["inbound_did"] is True

    prev_secret = test_settings.telephony_webhook_secret
    prev_timeout = test_settings.telephony_transfer_timeout_seconds
    prev_dest = test_settings.telephony_reception_destination
    test_settings.telephony_webhook_secret = "phase15-edge-secret-atleast32bytes"
    test_settings.telephony_transfer_timeout_seconds = 1
    test_settings.telephony_reception_destination = "+918040009999"
    try:
        voice_headers = make_voice_headers(test_settings)

        # 3. Missing, withheld, and malformed caller IDs do not crash or leak junk
        for label, cli in (("missing", None), ("withheld", "anonymous"), ("malformed", "bad<script>")):
            sid = f"cli-{label}-{uuid4().hex[:6]}"
            p = {
                "provider_event_id": f"evt-{sid}",
                "provider_name": "local_sim",
                "external_call_sid": sid,
                "event_type": "INBOUND_RINGING",
                "dialed_number": "+918040001100",
                "caller_number": cli,
                "language": "en",
                "timestamp_epoch": int(time.time()),
            }
            raw = json.dumps(p).encode("utf-8")
            r = await client.post(
                "/api/v1/telephony/webhooks/inbound",
                content=raw,
                headers=_signed_headers(raw, test_settings.telephony_webhook_secret),
            )
            assert r.status_code == 200
            cid = r.json()["call_id"]
            async with session_factory() as s:
                rec = (await s.execute(select(CallSession).where(CallSession.id == UUID(cid)))).scalar_one()
                assert rec.caller_number is None
                assert rec.is_patient_verified is False

        # 4. Duplicate provider_event_id with modified payload rejects cleanly with 409
        conf_sid = f"conf-{uuid4().hex[:6]}"
        evt_id = f"evt-conf-{conf_sid}"
        p_orig = {
            "provider_event_id": evt_id,
            "provider_name": "local_sim",
            "external_call_sid": conf_sid,
            "event_type": "INBOUND_RINGING",
            "dialed_number": "+918040001100",
            "timestamp_epoch": int(time.time()),
        }
        raw_orig = json.dumps(p_orig).encode("utf-8")
        r_orig = await client.post(
            "/api/v1/telephony/webhooks/inbound",
            content=raw_orig,
            headers=_signed_headers(raw_orig, test_settings.telephony_webhook_secret),
        )
        assert r_orig.status_code == 200
        p_mod = {**p_orig, "caller_number": "+919876543210"}
        raw_mod = json.dumps(p_mod).encode("utf-8")
        r_conf = await client.post(
            "/api/v1/telephony/webhooks/inbound",
            content=raw_mod,
            headers=_signed_headers(raw_mod, test_settings.telephony_webhook_secret),
        )
        assert r_conf.status_code == 409

        # 5. Out-of-order CALL_ENDED before call creation records cleanly without error
        ooo_sid = f"ooo-{uuid4().hex[:6]}"
        ooo_payload = {
            "provider_event_id": f"evt-ooo-{ooo_sid}",
            "provider_name": "local_sim",
            "external_call_sid": ooo_sid,
            "event_type": "CALL_ENDED",
            "dialed_number": "+918040001100",
            "timestamp_epoch": int(time.time()),
        }
        raw_ooo = json.dumps(ooo_payload).encode("utf-8")
        r_ooo = await client.post(
            "/api/v1/telephony/webhooks/inbound",
            content=raw_ooo,
            headers=_signed_headers(raw_ooo, test_settings.telephony_webhook_secret),
        )
        assert r_ooo.status_code == 200
        assert r_ooo.json()["call_status"] == "RECORDED"

        # 6. Call lifecycle correlation + unsupported capability + transfer timeout -> safe TRANSFER_FAILED
        r_call = await client.post(
            "/api/v1/calls",
            json={
                "external_call_sid": f"tx-edge-{uuid4().hex[:6]}",
                "channel": "PSTN",
                "dialed_number": "+918040001100",
                "language": "en",
            },
            headers=voice_headers,
        )
        assert r_call.status_code == 201
        r_esc = await client.post(
            "/api/v1/escalations",
            json={
                "call_id": r_call.json()["call_id"],
                "journey_id": r_call.json()["journey_id"],
                "is_patient_verified": False,
                "reason_code": "EXPLICIT_HUMAN_REQUEST",
                "severity": "HIGH",
                "summary": "Caller requested receptionist handoff.",
                "recommended_next_action": "Transfer or provide fallback desk line.",
            },
            headers={**voice_headers, "Idempotency-Key": f"esc-edge-{uuid4().hex}"},
        )
        assert r_esc.status_code == 201
        esc_id = r_esc.json()["escalation_id"]

        class _NoTransferCapAdapter(_SimulatedLiveTransferAdapter):
            def capabilities(self) -> TelephonyCapabilities:
                return TelephonyCapabilities(inbound_did=True, webhooks=True)

        class _SlowTransferAdapter(_SimulatedLiveTransferAdapter):
            def capabilities(self) -> TelephonyCapabilities:
                return TelephonyCapabilities(api_based_transfer=True)

            async def initiate_transfer(self, **kwargs):
                await asyncio.sleep(2.5)
                return TelephonyTransferDispatchResult(state=TransferState.TRANSFER_COMPLETED)

        client.app.state.telephony_adapter = _NoTransferCapAdapter()
        try:
            r_no_cap = await client.post(
                f"/api/v1/telephony/escalations/{esc_id}/transfer",
                json={"destination_type": "RECEPTION_DESK"},
                headers=sup_headers,
            )
            assert r_no_cap.status_code == 200
            assert r_no_cap.json()["transfer_state"] == "TRANSFER_FAILED"
            assert "does not support" in (r_no_cap.json()["failure_reason"] or "")
        finally:
            client.app.state.telephony_adapter = None

        client.app.state.telephony_adapter = _SlowTransferAdapter()
        try:
            r_timeout = await client.post(
                f"/api/v1/telephony/escalations/{esc_id}/transfer",
                json={"destination_type": "RECEPTION_DESK"},
                headers=sup_headers,
            )
            assert r_timeout.status_code == 200
            assert r_timeout.json()["transfer_state"] == "TRANSFER_FAILED"
            assert "timed out" in (r_timeout.json()["failure_reason"] or "").lower()
        finally:
            client.app.state.telephony_adapter = None
    finally:
        test_settings.telephony_webhook_secret = prev_secret
        test_settings.telephony_transfer_timeout_seconds = prev_timeout
        test_settings.telephony_reception_destination = prev_dest


@pytest.mark.asyncio
async def test_audit_remediation_correlation_sip_uri_security_ordering_transfer_and_privacy(
    client,
    test_settings: Settings,
    session_factory,
    monkeypatch,
):
    """Covers every audit remediation requirement end-to-end."""
    import importlib
    import logging

    from pydantic import ValidationError
    from sqlalchemy import func

    from app.models.events import RealtimeEventRecord
    from app.models.journey import PatientJourney

    prev_secret = test_settings.telephony_webhook_secret
    prev_provider = test_settings.telephony_provider
    prev_enabled = test_settings.telephony_enabled
    prev_dest = test_settings.telephony_emergency_destination
    test_settings.telephony_webhook_secret = "audit-remediation-webhook-secret-32"
    test_settings.telephony_emergency_destination = "+918040009999"
    voice_headers = make_voice_headers(test_settings)
    sup_headers = make_supervisor_headers(test_settings)

    try:
        # 1. Realistic 43+ char LiveKit SIP URI + spaced/dashed/IDD CLI + withheld variants
        long_dialed_uri = "sip:+918040001100@anvaya-blr.sip.livekit.cloud:5061;transport=tls"
        assert len(long_dialed_uri) > 43
        spaced_caller_uri = '"Caller" <sips:+91 98450-01122@sip.exotel.in;user=phone>'

        sid_wh_first = f"wh-first-{uuid4().hex[:6]}"
        room_first = f"anvaya-call-{sid_wh_first}"
        sip_call_1 = f"sip-cid-{uuid4().hex[:8]}"
        p_wh = {
            "provider_event_id": f"evt-wh1-{sid_wh_first}",
            "provider_name": "local_sim",
            "external_call_sid": sid_wh_first,
            "sip_call_id": sip_call_1,
            "livekit_room_name": room_first,
            "event_type": "INBOUND_RINGING",
            "dialed_number": long_dialed_uri,
            "caller_number": spaced_caller_uri,
            "language": "kn",
            "timestamp_epoch": int(time.time()),
        }
        raw_wh = json.dumps(p_wh).encode("utf-8")
        r_wh = await client.post(
            "/api/v1/telephony/webhooks/inbound",
            content=raw_wh,
            headers=_signed_headers(raw_wh, test_settings.telephony_webhook_secret),
        )
        assert r_wh.status_code == 200
        wh_body = r_wh.json()
        assert wh_body["hospital_id"] == str(HOSPITAL_ID)
        assert wh_body["branch_id"] == str(BRANCH_BGR_ID)

        # LiveKit worker now starts with room_name and matching sip_call_id -> attaches idempotently (no duplicate journey!)
        r_worker_attach = await client.post(
            "/api/v1/calls",
            json={
                "external_call_sid": room_first,
                "provider_call_sid": sid_wh_first,
                "sip_call_id": sip_call_1,
                "livekit_room_name": room_first,
                "channel": "PSTN",
                "dialed_number": long_dialed_uri,
                "caller_number": "00919845001122",
                "language": "kn",
            },
            headers=voice_headers,
        )
        assert r_worker_attach.status_code == 200
        assert r_worker_attach.json()["call_id"] == wh_body["call_id"]
        assert r_worker_attach.json()["journey_id"] == wh_body["journey_id"]

        # Conflicting correlation identifier -> 409 CALL_CORRELATION_CONFLICT
        r_conflict = await client.post(
            "/api/v1/calls",
            json={
                "external_call_sid": room_first,
                "sip_call_id": "different-sip-call-id",
                "channel": "PSTN",
                "dialed_number": "+918040001100",
                "language": "en",
            },
            headers=voice_headers,
        )
        assert r_conflict.status_code == 409
        assert r_conflict.json()["error"]["code"] == "CALL_CORRELATION_CONFLICT"

        # Worker-first -> webhook arrives later with matching room_name/sip_call_id -> reuses single CallSession
        room_second = f"anvaya-call-wf-{uuid4().hex[:6]}"
        sip_call_2 = f"sip-wf-{uuid4().hex[:8]}"
        r_wf = await client.post(
            "/api/v1/calls",
            json={
                "external_call_sid": room_second,
                "sip_call_id": sip_call_2,
                "livekit_room_name": room_second,
                "channel": "PSTN",
                "dialed_number": long_dialed_uri,
                "caller_number": "private",
                "language": "en",
            },
            headers=voice_headers,
        )
        assert r_wf.status_code == 201
        wf_call_id = r_wf.json()["call_id"]

        prov_sid_2 = f"ca-{uuid4().hex[:8]}"
        p_wh2 = {
            "provider_event_id": f"evt-wf-{prov_sid_2}",
            "provider_name": "local_sim",
            "external_call_sid": prov_sid_2,
            "provider_call_sid": prov_sid_2,
            "sip_call_id": sip_call_2,
            "livekit_room_name": room_second,
            "event_type": "INBOUND_RINGING",
            "dialed_number": long_dialed_uri,
            "caller_number": "unavailable",
            "timestamp_epoch": int(time.time()),
        }
        raw_wh2 = json.dumps(p_wh2).encode("utf-8")
        r_wh2 = await client.post(
            "/api/v1/telephony/webhooks/inbound",
            content=raw_wh2,
            headers=_signed_headers(raw_wh2, test_settings.telephony_webhook_secret),
        )
        assert r_wh2.status_code == 200
        assert r_wh2.json()["call_id"] == wf_call_id

        # Simultaneous concurrent initialization -> only 1 CallSession created
        simul_sid = f"simul-{uuid4().hex[:6]}"
        r_s1, r_s2 = await asyncio.gather(
            client.post(
                "/api/v1/calls",
                json={
                    "external_call_sid": simul_sid,
                    "channel": "PSTN",
                    "dialed_number": "+918040001100",
                    "language": "en",
                },
                headers=voice_headers,
            ),
            client.post(
                "/api/v1/calls",
                json={
                    "external_call_sid": simul_sid,
                    "channel": "PSTN",
                    "dialed_number": "+918040001100",
                    "language": "en",
                },
                headers=voice_headers,
            ),
        )
        assert {r_s1.status_code, r_s2.status_code}.issubset({200, 201})
        assert r_s1.json()["call_id"] == r_s2.json()["call_id"]

        # Simultaneous concurrent duplicate inbound webhooks -> no 500 IntegrityError
        dup_sid = f"conc-{uuid4().hex[:6]}"
        p_conc = {
            "provider_event_id": f"evt-conc-{dup_sid}",
            "provider_name": "local_sim",
            "external_call_sid": dup_sid,
            "event_type": "INBOUND_RINGING",
            "dialed_number": "+918040001100",
            "timestamp_epoch": int(time.time()),
        }
        raw_conc = json.dumps(p_conc).encode("utf-8")
        headers_conc = _signed_headers(raw_conc, test_settings.telephony_webhook_secret)
        c_res1, c_res2 = await asyncio.gather(
            client.post("/api/v1/telephony/webhooks/inbound", content=raw_conc, headers=headers_conc),
            client.post("/api/v1/telephony/webhooks/inbound", content=raw_conc, headers=headers_conc),
        )
        assert c_res1.status_code == 200 and c_res2.status_code == 200
        assert c_res1.json()["call_id"] == c_res2.json()["call_id"]

        # 2. Webhook timestamp missing & future rejection
        missing_ts = {
            "provider_event_id": f"evt-nots-{uuid4().hex[:6]}",
            "provider_name": "local_sim",
            "external_call_sid": f"nots-{uuid4().hex[:6]}",
            "event_type": "INBOUND_RINGING",
            "dialed_number": "+918040001100",
        }
        raw_nots = json.dumps(missing_ts).encode("utf-8")
        r_nots = await client.post(
            "/api/v1/telephony/webhooks/inbound",
            content=raw_nots,
            headers=_signed_headers(raw_nots, test_settings.telephony_webhook_secret),
        )
        assert r_nots.status_code == 422

        future_ts = {
            **missing_ts,
            "provider_event_id": f"evt-future-{uuid4().hex[:6]}",
            "timestamp_epoch": int(time.time()) + 180,
        }
        raw_fut = json.dumps(future_ts).encode("utf-8")
        r_fut = await client.post(
            "/api/v1/telephony/webhooks/inbound",
            content=raw_fut,
            headers=_signed_headers(raw_fut, test_settings.telephony_webhook_secret),
        )
        assert r_fut.status_code == 401
        assert r_fut.json()["error"]["code"] == "WEBHOOK_TIMESTAMP_EXPIRED"

        # 3. Out-of-order CALL_ENDED followed by delayed INBOUND_RINGING NEVER creates ACTIVE CallSession
        dead_sid = f"dead-{uuid4().hex[:6]}"
        p_dead_end = {
            "provider_event_id": f"evt-dead-end-{dead_sid}",
            "provider_name": "local_sim",
            "external_call_sid": dead_sid,
            "event_type": "CALL_ENDED",
            "dialed_number": "+918040001100",
            "timestamp_epoch": int(time.time()),
        }
        raw_dead_end = json.dumps(p_dead_end).encode("utf-8")
        assert (
            await client.post(
                "/api/v1/telephony/webhooks/inbound",
                content=raw_dead_end,
                headers=_signed_headers(raw_dead_end, test_settings.telephony_webhook_secret),
            )
        ).status_code == 200

        p_delayed_ring = {
            "provider_event_id": f"evt-delayed-ring-{dead_sid}",
            "provider_name": "local_sim",
            "external_call_sid": dead_sid,
            "event_type": "INBOUND_RINGING",
            "dialed_number": "+918040001100",
            "timestamp_epoch": int(time.time()),
        }
        raw_delayed_ring = json.dumps(p_delayed_ring).encode("utf-8")
        r_delayed = await client.post(
            "/api/v1/telephony/webhooks/inbound",
            content=raw_delayed_ring,
            headers=_signed_headers(raw_delayed_ring, test_settings.telephony_webhook_secret),
        )
        assert r_delayed.status_code == 200
        assert r_delayed.json()["call_status"] == "ALREADY_ENDED"
        assert r_delayed.json()["call_id"] is None

        # 4. Provider mismatch when external cloud provider enabled
        test_settings.telephony_provider = "exotel"
        test_settings.telephony_enabled = True
        mismatch_payload = {
            "provider_event_id": f"evt-mismatch-{uuid4().hex[:6]}",
            "provider_name": "ozonetel",
            "external_call_sid": f"mm-{uuid4().hex[:6]}",
            "event_type": "INBOUND_RINGING",
            "dialed_number": "+918040001100",
            "timestamp_epoch": int(time.time()),
        }
        raw_mm = json.dumps(mismatch_payload).encode("utf-8")
        r_mm = await client.post(
            "/api/v1/telephony/webhooks/inbound",
            content=raw_mm,
            headers=_signed_headers(raw_mm, test_settings.telephony_webhook_secret),
        )
        assert r_mm.status_code == 400
        assert r_mm.json()["error"]["code"] == "TELEPHONY_PROVIDER_MISMATCH"
        test_settings.telephony_provider = prev_provider
        test_settings.telephony_enabled = prev_enabled

        # 5. Transfer state guards, delayed completion regression block, voice-agent transfer, & masking
        r_esc = await client.post(
            "/api/v1/escalations",
            json={
                "call_id": wf_call_id,
                "journey_id": r_wf.json()["journey_id"],
                "is_patient_verified": False,
                "reason_code": "CLINICAL_RED_FLAG",
                "severity": "CRITICAL",
                "summary": "Critical symptom escalation",
                "recommended_next_action": "Transfer to emergency desk.",
            },
            headers={**voice_headers, "Idempotency-Key": f"esc-aud-{uuid4().hex}"},
        )
        assert r_esc.status_code == 201
        esc_id = r_esc.json()["escalation_id"]

        client.app.state.telephony_adapter = _SimulatedLiveTransferAdapter(transfer_accepted=True)
        try:
            # Voice agent with escalations:create initiates transfer cleanly
            r_va_tx = await client.post(
                f"/api/v1/telephony/escalations/{esc_id}/transfer",
                json={"destination_type": "EMERGENCY_DESK"},
                headers=voice_headers,
            )
            assert r_va_tx.status_code == 200
            assert r_va_tx.json()["transfer_state"] == "TRANSFER_REQUESTED"

            # Duplicate transfer request while TRANSFER_REQUESTED -> 409 TRANSFER_STATE_CONFLICT
            r_dup_tx = await client.post(
                f"/api/v1/telephony/escalations/{esc_id}/transfer",
                json={"destination_type": "EMERGENCY_DESK"},
                headers=sup_headers,
            )
            assert r_dup_tx.status_code == 409
            assert r_dup_tx.json()["error"]["code"] == "TRANSFER_STATE_CONFLICT"
        finally:
            client.app.state.telephony_adapter = None

        # Complete transfer via webhook -> verify escalation response masks transfer_target & emits SSE
        cb_ok = {
            "provider_event_id": f"evt-tx-ok-{esc_id}",
            "provider_name": "local_sim",
            "escalation_id": esc_id,
            "hospital_id": str(HOSPITAL_ID),
            "call_id": wf_call_id,
            "transfer_state": "TRANSFER_COMPLETED",
            "provider_ref": "refer-completed-1",
            "timestamp_epoch": int(time.time()),
        }
        raw_ok = json.dumps(cb_ok).encode("utf-8")
        assert (
            await client.post(
                "/api/v1/telephony/webhooks/transfer-status",
                content=raw_ok,
                headers=_signed_headers(raw_ok, test_settings.telephony_webhook_secret),
            )
        ).status_code == 200

        # Delayed TRANSFER_FAILED / TRANSFER_ACCEPTED after TRANSFER_COMPLETED -> 409 TRANSFER_STATE_CONFLICT
        cb_late = {
            **cb_ok,
            "provider_event_id": f"evt-tx-late-{esc_id}",
            "transfer_state": "TRANSFER_FAILED",
            "failure_reason": "Stale timeout event",
        }
        raw_late = json.dumps(cb_late).encode("utf-8")
        r_late = await client.post(
            "/api/v1/telephony/webhooks/transfer-status",
            content=raw_late,
            headers=_signed_headers(raw_late, test_settings.telephony_webhook_secret),
        )
        assert r_late.status_code == 409
        assert r_late.json()["error"]["code"] == "TRANSFER_STATE_CONFLICT"

        # Escalation API masks transfer_target instead of returning "+918040009999" raw
        r_get_esc = await client.get(f"/api/v1/escalations/{esc_id}", headers=sup_headers)
        assert r_get_esc.status_code == 200
        assert r_get_esc.json()["transfer_target"] != "+918040009999"
        assert "***" in (r_get_esc.json()["transfer_target"] or "")
        assert r_get_esc.json()["transfer_state"] == "TRANSFER_COMPLETED"

        # End call via inbound webhook -> post-transfer CALL_ENDED yields status TRANSFERRED
        p_wf_end = {
            "provider_event_id": f"evt-wf-end-{prov_sid_2}",
            "provider_name": "local_sim",
            "external_call_sid": prov_sid_2,
            "event_type": "CALL_ENDED",
            "dialed_number": "+918040001100",
            "timestamp_epoch": int(time.time()),
        }
        raw_wf_end = json.dumps(p_wf_end).encode("utf-8")
        r_wf_end = await client.post(
            "/api/v1/telephony/webhooks/inbound",
            content=raw_wf_end,
            headers=_signed_headers(raw_wf_end, test_settings.telephony_webhook_secret),
        )
        assert r_wf_end.status_code == 200
        assert r_wf_end.json()["call_status"] == "TRANSFERRED"

        # Transfer rejected on ended call or resolved escalation -> 409
        r_esc_ended_call = await client.post(
            "/api/v1/escalations",
            json={
                "call_id": wf_call_id,
                "journey_id": r_wf.json()["journey_id"],
                "is_patient_verified": False,
                "reason_code": "EXPLICIT_HUMAN_REQUEST",
                "severity": "MODERATE",
                "summary": "Secondary escalation on ended call",
                "recommended_next_action": "Callback.",
            },
            headers={**voice_headers, "Idempotency-Key": f"esc-ended-{uuid4().hex}"},
        )
        assert r_esc_ended_call.status_code == 201
        r_tx_ended = await client.post(
            f"/api/v1/telephony/escalations/{r_esc_ended_call.json()['escalation_id']}/transfer",
            json={"destination_type": "RECEPTION_DESK"},
            headers=sup_headers,
        )
        assert r_tx_ended.status_code == 409
        assert r_tx_ended.json()["error"]["code"] == "CALL_NOT_ACTIVE"

        # Resolve escalation on first call and verify transfer rejects 409 ESCALATION_ALREADY_RESOLVED
        r_esc_res_target = await client.post(
            "/api/v1/escalations",
            json={
                "call_id": wh_body["call_id"],
                "journey_id": wh_body["journey_id"],
                "is_patient_verified": False,
                "reason_code": "EXPLICIT_HUMAN_REQUEST",
                "severity": "MODERATE",
                "summary": "To resolve before transfer",
                "recommended_next_action": "Close.",
            },
            headers={**voice_headers, "Idempotency-Key": f"esc-res-{uuid4().hex}"},
        )
        esc_res_id = r_esc_res_target.json()["escalation_id"]
        assert (
            await client.post(
                f"/api/v1/escalations/{esc_res_id}/resolve",
                json={"action": "RESOLVE", "staff_id": "sup-1", "resolution_notes": "Handled"},
                headers=sup_headers,
            )
        ).status_code == 200
        r_tx_resolved = await client.post(
            f"/api/v1/telephony/escalations/{esc_res_id}/transfer",
            json={"destination_type": "RECEPTION_DESK"},
            headers=sup_headers,
        )
        assert r_tx_resolved.status_code == 409
        assert r_tx_resolved.json()["error"]["code"] == "ESCALATION_ALREADY_RESOLVED"

        # 6. Disabled readiness, missing faster_whisper, production validation, audit & log scrub
        monkeypatch.setattr(importlib.util, "find_spec", lambda name: None if name == "faster_whisper" else object())
        r_no_fw = await client.get("/api/v1/telephony/readiness", headers=sup_headers)
        assert r_no_fw.status_code == 200
        assert r_no_fw.json()["local_voice_worker_ready"] is False

        with pytest.raises(ValidationError):
            Settings(  # type: ignore[call-arg]
                _env_file=None,
                app_env="production",
                jwt_secret_key="production-only-test-secret-with-32-bytes",
                telephony_enabled=True,
                telephony_provider="local_sim",
                telephony_webhook_secret="production-webhook-secret-32-chars",
            )
        with pytest.raises(ValidationError):
            Settings(  # type: ignore[call-arg]
                _env_file=None,
                app_env="production",
                jwt_secret_key="production-only-test-secret-with-32-bytes",
                telephony_enabled=True,
                telephony_provider="exotel",
                telephony_webhook_secret="short",
            )

        # Verify SSE escalation.transfer_updated persisted, single journey per call, and plain message redaction
        async with session_factory() as s:
            tx_sse = (
                await s.execute(
                    select(RealtimeEventRecord).where(
                        RealtimeEventRecord.event_type == "escalation.transfer_updated"
                    )
                )
            ).scalars().all()
            assert len(tx_sse) >= 2
            j_cnt = (
                await s.execute(
                    select(func.count())
                    .select_from(PatientJourney)
                    .where(PatientJourney.id == UUID(wh_body["journey_id"]))
                )
            ).scalar_one()
            assert j_cnt == 1

        fmt = JsonLogFormatter()
        rec = logging.LogRecord("anvaya.test", logging.INFO, __file__, 1, "Caller +919876543210 from sip:+918040001100@example.sip.livekit.cloud", (), None)
        out = fmt.format(rec)
        assert "9876543210" not in out
        assert "8040001100" not in out
    finally:
        test_settings.telephony_webhook_secret = prev_secret
        test_settings.telephony_provider = prev_provider
        test_settings.telephony_enabled = prev_enabled
        test_settings.telephony_emergency_destination = prev_dest
