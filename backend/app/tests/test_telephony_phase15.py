"""Phase 15 telephony webhook, DID tenant routing, replay guard, and human transfer tests."""

from __future__ import annotations

import json
import time
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.common.enums import TransferDestinationType, TransferState
from app.core.config import Settings
from app.models.safety import EscalationRecord
from app.models.telephony import TelephonyEvent
from app.seed import BRANCH_BGR_ID, HOSPITAL_ID
from app.telephony.adapters import (
    LiveKitSipTelephonyAdapter,
    TelephonyDispatchResult,
    TelephonyTransferDispatchResult,
)

HOSPITAL_SECOND_ID = UUID("22222222-2222-2222-2222-222222222222")
from app.telephony.service import compute_hmac_sha256_signature
from app.tests.conftest import assert_matches_openapi, make_supervisor_headers, make_voice_headers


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
    configured_settings = test_settings.model_copy(
        update={
            "livekit_url": "wss://sandbox.example.invalid",
            "livekit_api_key": "synthetic-test-key",
            "livekit_api_secret": "synthetic-test-secret",
            "livekit_sip_trunk_id": "synthetic-trunk",
            "livekit_sip_dispatch_rule_id": "synthetic-dispatch-rule",
            "telephony_transfer_enabled": True,
            "telephony_reception_destination": "sip:reception@example.invalid",
        }
    )
    adapter = LiveKitSipTelephonyAdapter(configured_settings)

    readiness = adapter.evaluate_readiness()
    assert readiness["livekit_connectivity_ready"] is False
    assert readiness["sip_trunk_ready"] is True
    assert readiness["inbound_dispatch_ready"] is True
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
