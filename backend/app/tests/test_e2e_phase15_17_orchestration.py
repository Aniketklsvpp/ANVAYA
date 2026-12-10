"""Phase 15-17 unified end-to-end orchestration suite (telephony + HIS + messaging + dashboard)."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from uuid import UUID, uuid4

import pytest

from app.core.config import Settings
from app.seed import BRANCH_BGR_ID, HOSPITAL_ID, PATIENT_RETURNING_ID, SLOT_RAO_1_ID
from app.telephony.service import compute_hmac_sha256_signature
from app.tests.conftest import make_supervisor_headers, make_voice_headers

HOSPITAL_SECOND_ID = UUID("22222222-2222-2222-2222-222222222222")


@pytest.mark.asyncio
async def test_phase15_17_unified_synthetic_orchestration(client, test_settings: Settings):
    test_settings.telephony_webhook_secret = "unified-e2e-telephony-secret-32"
    test_settings.whatsapp_webhook_app_secret = "unified-e2e-whatsapp-secret-32b"
    voice_headers = make_voice_headers(test_settings)
    sup_headers = make_supervisor_headers(test_settings)

    # 1. Signed inbound SIP call resolved to BGR branch & creates CallSession + Journey
    sid = f"e2e-call-{uuid4().hex[:8]}"
    inbound = {
        "provider_event_id": f"e2e-evt-{sid}",
        "provider_name": "livekit_sip",
        "external_call_sid": sid,
        "event_type": "INBOUND_RINGING",
        "dialed_number": "+918040001100",
        "caller_number": "+919876500001",
        "language": "en",
        "timestamp_epoch": int(time.time()),
    }
    raw_in = json.dumps(inbound).encode("utf-8")
    r_in = await client.post(
        "/api/v1/telephony/webhooks/inbound",
        content=raw_in,
        headers={
            "Content-Type": "application/json",
            "X-Anvaya-Signature": f"sha256={compute_hmac_sha256_signature(raw_in, test_settings.telephony_webhook_secret)}",
        },
    )
    assert r_in.status_code == 200
    call_id = r_in.json()["call_id"]
    journey_id = r_in.json()["journey_id"]
    assert r_in.json()["hospital_id"] == str(HOSPITAL_ID)
    assert r_in.json()["branch_id"] == str(BRANCH_BGR_ID)

    # 2. Verify returning patient identity via OTP sink
    r_lookup = await client.post(
        "/api/v1/patients/lookup",
        json={"call_id": call_id, "phone_number": "+919876500001"},
        headers=voice_headers,
    )
    assert r_lookup.status_code == 200
    cand_ref = r_lookup.json()["candidate_ref"]

    r_start_otp = await client.post(
        "/api/v1/patients/verification/start",
        json={"call_id": call_id, "candidate_ref": cand_ref, "method": "SMS_OTP"},
        headers=voice_headers,
    )
    assert r_start_otp.status_code == 200
    verif_id = r_start_otp.json()["verification_id"]
    otp_code = next(item["otp_code"] for item in client.app.state.otp_sink if item["verification_id"] == verif_id)

    r_verify = await client.post(
        "/api/v1/patients/verification/verify",
        json={"call_id": call_id, "verification_id": verif_id, "otp_code": otp_code},
        headers=voice_headers,
    )
    assert r_verify.status_code == 200
    verif_token = r_verify.json()["verification_token"]

    # 3. Opt returning patient into WhatsApp preferences, book slot, check auto notification & delivery webhook
    r_pref = await client.patch(
        f"/api/v1/patients/{PATIENT_RETURNING_ID}/communication-preferences",
        json={"preferred_channel": "WHATSAPP", "whatsapp_opt_in": True, "sms_opt_in": True},
        headers={**voice_headers, "X-Verification-Token": verif_token},
    )
    assert r_pref.status_code == 200

    class _OkWaProvider:
        provider_name = "whatsapp_sim"

        async def deliver(self, **kwargs):
            return True, None

    # Inject healthy provider for booking notification retry verification
    r_book = await client.post(
        "/api/v1/appointments",
        json={
            "call_id": call_id,
            "journey_id": journey_id,
            "patient_id": str(PATIENT_RETURNING_ID),
            "slot_id": str(SLOT_RAO_1_ID),
            "consultation_type": "IN_PERSON",
            "visit_reason": "Annual cardiac check",
            "explicit_confirmation": True,
        },
        headers={**voice_headers, "X-Verification-Token": verif_token, "Idempotency-Key": f"e2ebk-{uuid4().hex}"},
    )
    assert r_book.status_code == 201

    r_notifs = await client.get(
        "/api/v1/notifications",
        params={"patient_id": str(PATIENT_RETURNING_ID)},
        headers=sup_headers,
    )
    assert r_notifs.status_code == 200
    assert any(n["trigger_event"] == "APPOINTMENT_BOOKED" for n in r_notifs.json()["items"])

    # Retry auto-failed notification with healthy provider & confirm delivery via webhook
    target_notif = next(n for n in r_notifs.json()["items"] if n["trigger_event"] == "APPOINTMENT_BOOKED")
    client.app.state.notification_provider = _OkWaProvider()
    try:
        r_retry = await client.post(
            f"/api/v1/notifications/{target_notif['notification_id']}/retry",
            headers=sup_headers,
        )
        assert r_retry.status_code == 200
        assert r_retry.json()["status"] == "SENT"
        msg_id = r_retry.json()["provider_message_id"]
    finally:
        client.app.state.notification_provider = None

    cb_payload = {
        "provider_name": "whatsapp_sim",
        "provider_message_id": msg_id,
        "provider_event_id": f"delivery-{uuid4().hex}",
        "timestamp_epoch": int(time.time()),
        "status": "DELIVERED",
    }
    raw_cb = json.dumps(cb_payload).encode("utf-8")
    sig = "sha256=" + hmac.new(
        test_settings.whatsapp_webhook_app_secret.encode("utf-8"), raw_cb, hashlib.sha256
    ).hexdigest()
    r_wh = await client.post(
        "/api/v1/notifications/webhooks/delivery",
        content=raw_cb,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig},
    )
    assert r_wh.status_code == 200
    assert r_wh.json()["status"] == "DELIVERED"

    # 4. Mid-call red-flag safety escalation -> supervisor transfer request -> fallback on unconfigured SIP -> isolation verified
    r_safety = await client.post(
        "/api/v1/safety/evaluate",
        json={"call_id": call_id, "journey_id": journey_id, "utterance_text": "Suddenly having severe chest pain and difficulty breathing", "language": "en"},
        headers=voice_headers,
    )
    assert r_safety.status_code == 200
    assert r_safety.json()["requires_escalation"] is True

    r_esc = await client.post(
        "/api/v1/escalations",
        json={
            "call_id": call_id,
            "journey_id": journey_id,
            "patient_id": str(PATIENT_RETURNING_ID),
            "is_patient_verified": True,
            "reason_code": "CLINICAL_RED_FLAG",
            "severity": "CRITICAL",
            "summary": "Post-booking red flag escalation",
            "recommended_next_action": "Transfer to emergency desk",
        },
        headers={**voice_headers, "Idempotency-Key": f"e2eesc-{uuid4().hex}"},
    )
    assert r_esc.status_code == 201
    esc_id = r_esc.json()["escalation_id"]

    r_tx = await client.post(
        f"/api/v1/telephony/escalations/{esc_id}/transfer",
        json={"destination_type": "EMERGENCY_DESK"},
        headers=sup_headers,
    )
    assert r_tx.status_code == 200
    assert r_tx.json()["transfer_state"] == "TRANSFER_FAILED"
    assert r_tx.json()["fallback_instructions"]

    # Cross-hospital isolation check on notifications list returns empty for second hospital
    r_other_notifs = await client.get(
        "/api/v1/notifications",
        headers=make_supervisor_headers(test_settings, hospital_id=HOSPITAL_SECOND_ID),
    )
    assert r_other_notifs.status_code == 200
    assert r_other_notifs.json()["items"] == []
