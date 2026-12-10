"""Phase 17 WhatsApp Cloud API, SMS/Email adapters, consent/opt-out, delivery webhooks, retries, and appointment triggers."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.models.appointment import Appointment
from app.models.communication import (
    Notification,
    NotificationAttempt,
    NotificationWebhookEvent,
)
from app.notifications.providers import (
    EmailGatewayProvider,
    SmsGatewayProvider,
    WhatsAppCloudApiProvider,
)
from app.seed import BRANCH_BGR_ID, HOSPITAL_ID, PATIENT_RETURNING_ID, SLOT_RAO_1_ID, SLOT_RAO_2_ID
from app.tests.conftest import assert_matches_openapi, make_supervisor_headers, make_voice_headers


def _hub_sig(raw_body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


@pytest.mark.asyncio
async def test_whatsapp_cloud_api_sms_email_providers_with_mock_transport():
    captured: list[dict] = []

    def _wa_handler(request: httpx.Request) -> httpx.Response:
        captured.append(
            {
                "url": str(request.url),
                "auth": request.headers.get("authorization"),
                "body": json.loads(request.content),
            }
        )
        return httpx.Response(
            200,
            json={"messaging_product": "whatsapp", "messages": [{"id": "wamid.HBgLMDEyMzQ1Njc4OQ=="}]},
        )

    wa_settings = Settings(
        app_env="test",
        whatsapp_enabled=True,
        whatsapp_api_version="v21.0",
        whatsapp_phone_number_id="10099887766",
        whatsapp_access_token="wa-test-bearer-token",
    )
    from app.common.enums import NotificationChannel, NotificationTemplateCode

    wa = WhatsAppCloudApiProvider(wa_settings, transport=httpx.MockTransport(_wa_handler))
    res = await wa.send_message(
        hospital_id=HOSPITAL_ID,
        patient_id=PATIENT_RETURNING_ID,
        destination="+919845011122",
        channel=NotificationChannel.WHATSAPP,
        template_code=NotificationTemplateCode.APPOINTMENT_CONFIRMED,
        template_variables={"booking_reference": "ANV-1001", "doctor_name": "Dr. Rao"},
        language="kn",
    )
    assert res.ok is True
    assert res.provider_message_id == "wamid.HBgLMDEyMzQ1Njc4OQ=="
    assert captured[0]["url"] == "https://graph.facebook.com/v21.0/10099887766/messages"
    assert captured[0]["body"]["type"] == "template"
    assert captured[0]["body"]["template"]["language"]["code"] == "kn"

    # Unconfigured WhatsApp fails cleanly without claiming sent
    unconf_wa = WhatsAppCloudApiProvider(Settings(app_env="test", whatsapp_enabled=False))
    res_unconf = await unconf_wa.send_message(
        hospital_id=HOSPITAL_ID,
        patient_id=PATIENT_RETURNING_ID,
        destination="+919845011122",
        channel=NotificationChannel.WHATSAPP,
        template_code=NotificationTemplateCode.APPOINTMENT_CONFIRMED,
        template_variables={},
        language="en",
    )
    assert res_unconf.ok is False

    # SMS and Email HTTP providers work cleanly via MockTransport
    sms_settings = Settings(
        app_env="test",
        sms_provider_mode="http",
        sms_api_url="https://sms.example.org/send",
        sms_api_key="sms-key",
    )
    sms = SmsGatewayProvider(
        sms_settings,
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"message_id": "sms-msg-99"})),
    )
    sms_res = await sms.send_message(
        hospital_id=HOSPITAL_ID,
        patient_id=PATIENT_RETURNING_ID,
        destination="+919845011122",
        channel=NotificationChannel.SMS,
        template_code=NotificationTemplateCode.APPOINTMENT_CONFIRMED,
        template_variables={"booking_reference": "ANV-1001"},
        language="en",
    )
    assert sms_res.ok is True and sms_res.provider_message_id == "sms-msg-99"

    email_settings = Settings(
        app_env="test",
        email_provider_mode="http",
        email_api_url="https://mail.example.org/send",
        email_api_key="mail-key",
        email_from_address="noreply@anvaya.example.org",
    )
    email = EmailGatewayProvider(
        email_settings,
        transport=httpx.MockTransport(lambda req: httpx.Response(202, json={"id": "mail-msg-42"})),
    )
    mail_res = await email.send_message(
        hospital_id=HOSPITAL_ID,
        patient_id=PATIENT_RETURNING_ID,
        destination="patient@example.org",
        channel=NotificationChannel.EMAIL,
        template_code=NotificationTemplateCode.PREP_REMINDER,
        template_variables={"note": "Fast 8 hours"},
        language="en",
    )
    assert mail_res.ok is True and mail_res.provider_message_id == "mail-msg-42"


@pytest.mark.asyncio
async def test_consent_preferences_delivery_webhook_retry_and_triggers(
    client,
    test_settings: Settings,
    session_factory,
):
    test_settings.whatsapp_webhook_app_secret = "wa-app-secret-phase17-atleast32"
    test_settings.whatsapp_verify_token = "anvaya-wa-verify-token"
    voice_headers = make_voice_headers(test_settings)
    sup_headers = make_supervisor_headers(test_settings)

    # Meta WhatsApp webhook challenge GET
    r_chal_bad = await client.get(
        "/api/v1/notifications/webhooks/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "123"},
    )
    assert r_chal_bad.status_code == 403

    r_chal_ok = await client.get(
        "/api/v1/notifications/webhooks/whatsapp",
        params={"hub.mode": "subscribe", "hub.verify_token": "anvaya-wa-verify-token", "hub.challenge": "998877"},
    )
    assert r_chal_ok.status_code == 200
    assert r_chal_ok.text == "998877"

    # Notifications readiness check
    r_ready = await client.get("/api/v1/notifications/readiness", headers=sup_headers)
    assert r_ready.status_code == 200
    assert_matches_openapi("GET", "/notifications/readiness", 200, r_ready.json())
    assert r_ready.json()["channels"]["WHATSAPP"]["configured"] is False

    # Start call & register patient with WhatsApp opt-in + SMS opt-in
    r_call = await client.post(
        "/api/v1/calls",
        json={"external_call_sid": f"n17-{uuid4().hex[:8]}", "channel": "PSTN", "dialed_number": "+918040001100", "language": "en"},
        headers=voice_headers,
    )
    assert r_call.status_code == 201
    call_id = r_call.json()["call_id"]

    r_reg = await client.post(
        "/api/v1/patients",
        json={
            "call_id": call_id,
            "full_name": "Meera Nair",
            "date_of_birth": "1989-08-14",
            "gender": "FEMALE",
            "phone_number": f"+919845{uuid4().hex[:6]}",
            "email": "meera@example.org",
            "preferred_language": "en",
            "consent_recorded": True,
            "preferred_channel": "WHATSAPP",
            "sms_opt_in": True,
            "whatsapp_opt_in": True,
            "email_opt_in": False,
        },
        headers={**voice_headers, "Idempotency-Key": f"reg-{uuid4().hex}"},
    )
    assert r_reg.status_code == 201
    patient_id = r_reg.json()["patient"]["patient_id"]
    verif_token = r_reg.json()["verification_token"]

    # Verified patient reads & updates communication preferences
    r_prefs = await client.get(
        f"/api/v1/patients/{patient_id}/communication-preferences",
        headers={**voice_headers, "X-Verification-Token": verif_token},
    )
    assert r_prefs.status_code == 200
    assert_matches_openapi("GET", "/patients/{patient_id}/communication-preferences", 200, r_prefs.json())
    assert r_prefs.json()["whatsapp_opt_in"] is True
    assert r_prefs.json()["email_opt_in"] is False

    # EMAIL opted out -> blocked 403 CHANNEL_OPTED_OUT
    r_email_blocked = await client.post(
        "/api/v1/notifications",
        json={
            "patient_id": patient_id,
            "call_id": call_id,
            "channel": "EMAIL",
            "template_code": "APPOINTMENT_CONFIRMED",
        },
        headers={**voice_headers, "Idempotency-Key": f"nmail-{uuid4().hex}"},
    )
    assert r_email_blocked.status_code == 403

    # Inject controllable provider: fails first on retry test, then succeeds on manual retry
    class _ToggleProvider:
        provider_name = "mock_wa_toggle"
        should_succeed = True
        seq = 0

        async def deliver(self, **kwargs):
            self.seq += 1
            if not self.should_succeed:
                return False, "Simulated upstream gateway 503"
            return True, None

    toggle = _ToggleProvider()
    client.app.state.notification_provider = toggle
    try:
        r_sent = await client.post(
            "/api/v1/notifications",
            json={
                "patient_id": patient_id,
                "call_id": call_id,
                "channel": "WHATSAPP",
                "template_code": "PREP_REMINDER",
                "template_variables": {"prep": "Hydrate well"},
            },
            headers={**voice_headers, "Idempotency-Key": f"nwa-{uuid4().hex}"},
        )
        assert r_sent.status_code == 202
        sent_body = r_sent.json()
        assert_matches_openapi("POST", "/notifications", 202, sent_body)
        assert sent_body["status"] == "SENT"
        assert sent_body["provider_message_id"]
        assert "****" in (sent_body["destination_masked"] or "")
        msg_id = sent_body["provider_message_id"]
        notif_id = sent_body["notification_id"]
    finally:
        client.app.state.notification_provider = None

    # Delivery webhook signed -> transitions SENT -> DELIVERED
    wh_body = {
        "provider_name": "mock_wa_toggle",
        "provider_message_id": msg_id,
        "provider_event_id": f"delivery-{uuid4().hex}",
        "timestamp_epoch": int(time.time()),
        "status": "DELIVERED",
    }
    raw_wh = json.dumps(wh_body).encode("utf-8")
    r_bad_wh = await client.post(
        "/api/v1/notifications/webhooks/delivery",
        content=raw_wh,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=bad"},
    )
    assert r_bad_wh.status_code == 401

    expired_body = {
        **wh_body,
        "provider_event_id": f"expired-{uuid4().hex}",
        "timestamp_epoch": int(time.time()) - test_settings.telephony_replay_ttl_seconds - 1,
    }
    raw_expired = json.dumps(expired_body).encode("utf-8")
    r_expired = await client.post(
        "/api/v1/notifications/webhooks/delivery",
        content=raw_expired,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": _hub_sig(raw_expired, test_settings.whatsapp_webhook_app_secret),
        },
    )
    assert r_expired.status_code == 401

    r_ok_wh = await client.post(
        "/api/v1/notifications/webhooks/delivery",
        content=raw_wh,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": _hub_sig(raw_wh, test_settings.whatsapp_webhook_app_secret),
        },
    )
    assert r_ok_wh.status_code == 200
    assert r_ok_wh.json()["status"] == "DELIVERED"

    r_replay = await client.post(
        "/api/v1/notifications/webhooks/delivery",
        content=raw_wh,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": _hub_sig(raw_wh, test_settings.whatsapp_webhook_app_secret),
        },
    )
    assert r_replay.status_code == 200
    assert r_replay.json()["status"] == "DELIVERED"
    conflicting_body = {**wh_body, "status": "FAILED"}
    raw_conflict = json.dumps(conflicting_body).encode("utf-8")
    r_conflict = await client.post(
        "/api/v1/notifications/webhooks/delivery",
        content=raw_conflict,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": _hub_sig(
                raw_conflict,
                test_settings.whatsapp_webhook_app_secret,
            ),
        },
    )
    assert r_conflict.status_code == 409
    async with session_factory() as session:
        stored_events = (
            await session.execute(
                select(NotificationWebhookEvent).where(
                    NotificationWebhookEvent.notification_id == UUID(notif_id)
                )
            )
        ).scalars().all()
        stored_attempts = (
            await session.execute(
                select(NotificationAttempt).where(
                    NotificationAttempt.notification_id == UUID(notif_id)
                )
            )
        ).scalars().all()
    assert len(stored_events) == 1
    assert len(stored_attempts) == 2

    # Retrying DELIVERED notification conflicts cleanly with 409
    r_retry_final = await client.post(f"/api/v1/notifications/{notif_id}/retry", headers=sup_headers)
    assert r_retry_final.status_code == 409

    # Book, reschedule, and cancel appointment -> automatically trigger durable post-commit notifications
    # Even when default mock provider fails, appointment MUST still commit and persist!
    journey_id = r_reg.json()["journey_id"]
    appt_headers = {**voice_headers, "X-Verification-Token": verif_token, "Idempotency-Key": f"bk-{uuid4().hex}"}
    r_book = await client.post(
        "/api/v1/appointments",
        json={
            "call_id": call_id,
            "journey_id": journey_id,
            "patient_id": patient_id,
            "slot_id": str(SLOT_RAO_1_ID),
            "consultation_type": "IN_PERSON",
            "visit_reason": "Routine follow-up",
            "explicit_confirmation": True,
        },
        headers=appt_headers,
    )
    assert r_book.status_code == 201
    appt_id = r_book.json()["appointment_id"]

    r_resched = await client.post(
        f"/api/v1/appointments/{appt_id}/reschedule",
        json={
            "call_id": call_id,
            "journey_id": journey_id,
            "new_slot_id": str(SLOT_RAO_2_ID),
            "explicit_confirmation": True,
        },
        headers={**voice_headers, "X-Verification-Token": verif_token, "Idempotency-Key": f"rs-{uuid4().hex}"},
    )
    assert r_resched.status_code == 200

    r_cancel = await client.post(
        f"/api/v1/appointments/{appt_id}/cancel",
        json={
            "call_id": call_id,
            "journey_id": journey_id,
            "reason": "Schedule changed",
            "explicit_confirmation": True,
        },
        headers={**voice_headers, "X-Verification-Token": verif_token, "Idempotency-Key": f"cn-{uuid4().hex}"},
    )
    assert r_cancel.status_code == 200

    async with session_factory() as s:
        appt = (await s.execute(select(Appointment).where(Appointment.id == UUID(appt_id)))).scalar_one()
        assert appt.status == "CANCELLED"
        triggered = (
            await s.execute(select(Notification).where(Notification.appointment_id == UUID(appt_id)))
        ).scalars().all()
        events = {n.trigger_event for n in triggered}
        assert {"APPOINTMENT_BOOKED", "APPOINTMENT_RESCHEDULED", "APPOINTMENT_CANCELLED"} <= events

    # List notifications and retry one failed auto-triggered notification with healthy provider
    r_list = await client.get("/api/v1/notifications", params={"patient_id": patient_id}, headers=sup_headers)
    assert r_list.status_code == 200
    assert_matches_openapi("GET", "/notifications", 200, r_list.json())
    failed_items = [n for n in r_list.json()["items"] if n["status"] == "FAILED"]
    assert len(failed_items) >= 1

    client.app.state.notification_provider = _ToggleProvider()
    try:
        r_retried = await client.post(
            f"/api/v1/notifications/{failed_items[0]['notification_id']}/retry",
            headers=sup_headers,
        )
        assert r_retried.status_code == 200
        assert r_retried.json()["status"] == "SENT"
        assert r_retried.json()["retry_count"] >= 1
    finally:
        client.app.state.notification_provider = None

    # Patient opts out of all communications -> blocked with 403 PATIENT_OPTED_OUT
    r_optout = await client.patch(
        f"/api/v1/patients/{patient_id}/communication-preferences",
        json={"opt_out_all": True},
        headers={**voice_headers, "X-Verification-Token": verif_token},
    )
    assert r_optout.status_code == 200
    assert r_optout.json()["opted_out_at"] is not None

    r_blocked_after_optout = await client.post(
        "/api/v1/notifications",
        json={
            "patient_id": patient_id,
            "channel": "WHATSAPP",
            "template_code": "QUEUE_ALERT",
        },
        headers={**voice_headers, "Idempotency-Key": f"no-{uuid4().hex}"},
    )
    assert r_blocked_after_optout.status_code == 403
    _ = BRANCH_BGR_ID
