"""Tests for discovery, slot availability, booking safeguards, concurrency, reschedule, and cancel."""

import asyncio
from datetime import date, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models.events import RealtimeEventRecord
from app.models.reliability import AuditLog
from app.seed import PATIENT_RETURNING_ID, SLOT_IYER_1_ID, SLOT_RAO_1_ID, SLOT_RAO_2_ID
from app.tests.conftest import assert_matches_openapi, make_voice_headers


async def _verify_returning_patient(client, headers):
    call = (
        await client.post(
            "/api/v1/calls",
            headers=headers,
            json={"external_call_sid": f"lk-{uuid4().hex}", "channel": "PSTN"},
        )
    ).json()
    lookup = (
        await client.post(
            "/api/v1/patients/lookup",
            headers=headers,
            json={"call_id": call["call_id"], "phone_number": "+919876500001"},
        )
    ).json()
    start = (
        await client.post(
            "/api/v1/patients/verification/start",
            headers=headers,
            json={"call_id": call["call_id"], "candidate_ref": lookup["candidate_ref"], "method": "SMS_OTP"},
        )
    ).json()
    otp = client.app.state.otp_sink[-1]["otp_code"]
    ver = (
        await client.post(
            "/api/v1/patients/verification/verify",
            headers=headers,
            json={"call_id": call["call_id"], "verification_id": start["verification_id"], "otp_code": otp},
        )
    ).json()
    return call, ver


@pytest.mark.asyncio
async def test_availability_booking_safeguards_reschedule_and_cancel(client, test_settings, db_session):
    headers = make_voice_headers(test_settings)
    target_day = (date.today() + timedelta(days=1)).isoformat()

    r_avail = await client.get(
        "/api/v1/appointments/availability",
        headers=headers,
        params={"date_from": target_day, "date_to": target_day},
    )
    assert r_avail.status_code == 200
    avail_body = r_avail.json()
    assert len(avail_body["slots"]) >= 2
    assert all(s["available"] is True for s in avail_body["slots"])
    assert_matches_openapi("GET", "/appointments/availability", 200, avail_body)

    call, ver = await _verify_returning_patient(client, headers)
    v_headers = {**headers, "X-Verification-Token": ver["verification_token"]}

    # Returning patient can list existing appointments (Demo 2)
    r_list = await client.get(
        "/api/v1/appointments",
        headers=v_headers,
        params={"patient_id": str(PATIENT_RETURNING_ID)},
    )
    assert r_list.status_code == 200
    assert len(r_list.json()["appointments"]) >= 1
    assert_matches_openapi("GET", "/appointments", 200, r_list.json())

    # Reject booking without explicit_confirmation: true -> 422 CONFIRMATION_REQUIRED
    r_no_conf = await client.post(
        "/api/v1/appointments",
        headers={**v_headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={
            "call_id": call["call_id"],
            "journey_id": ver["journey_id"],
            "patient_id": str(PATIENT_RETURNING_ID),
            "slot_id": str(SLOT_RAO_1_ID),
            "consultation_type": "IN_PERSON",
            "explicit_confirmation": False,
        },
    )
    assert r_no_conf.status_code == 422
    assert r_no_conf.json()["error"]["code"] == "CONFIRMATION_REQUIRED"

    # Valid booking with Idempotency-Key
    idem_book = f"idem-{uuid4().hex}"
    book_payload = {
        "call_id": call["call_id"],
        "journey_id": ver["journey_id"],
        "patient_id": str(PATIENT_RETURNING_ID),
        "slot_id": str(SLOT_RAO_1_ID),
        "consultation_type": "IN_PERSON",
        "visit_reason": "Chest checkup",
        "explicit_confirmation": True,
    }
    r_book1 = await client.post("/api/v1/appointments", headers={**v_headers, "Idempotency-Key": idem_book}, json=book_payload)
    assert r_book1.status_code == 201
    appt = r_book1.json()
    assert appt["status"] == "CONFIRMED"
    assert appt["journey_state"] == "APPOINTMENT_CONFIRMED"
    assert_matches_openapi("POST", "/appointments", 201, appt)

    # Idempotent retry replays exact booking
    r_book2 = await client.post("/api/v1/appointments", headers={**v_headers, "Idempotency-Key": idem_book}, json=book_payload)
    assert r_book2.status_code == 201
    assert r_book2.json()["appointment_id"] == appt["appointment_id"]

    # A branch-BGR appointment cannot be rescheduled into a branch-WFD slot.
    r_cross_branch = await client.post(
        f"/api/v1/appointments/{appt['appointment_id']}/reschedule",
        headers={**v_headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={
            "call_id": call["call_id"],
            "journey_id": ver["journey_id"],
            "new_slot_id": str(SLOT_IYER_1_ID),
            "reason": "Cross-branch slot must be rejected",
            "explicit_confirmation": True,
        },
    )
    assert r_cross_branch.status_code == 404
    assert r_cross_branch.json()["error"]["code"] == "RESOURCE_NOT_FOUND"

    # Reschedule to SLOT_RAO_2_ID
    r_resched = await client.post(
        f"/api/v1/appointments/{appt['appointment_id']}/reschedule",
        headers={**v_headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={
            "call_id": call["call_id"],
            "journey_id": ver["journey_id"],
            "new_slot_id": str(SLOT_RAO_2_ID),
            "reason": "Prefer 10:30 AM",
            "explicit_confirmation": True,
        },
    )
    assert r_resched.status_code == 200
    assert r_resched.json()["status"] == "RESCHEDULED"
    assert r_resched.json()["slot_id"] == str(SLOT_RAO_2_ID)
    assert_matches_openapi("POST", "/appointments/{appointment_id}/reschedule", 200, r_resched.json())

    # Old slot SLOT_RAO_1_ID is available again
    r_avail2 = await client.get(
        "/api/v1/appointments/availability",
        headers=headers,
        params={"date_from": target_day, "date_to": target_day},
    )
    avail_ids = {s["slot_id"] for s in r_avail2.json()["slots"]}
    assert str(SLOT_RAO_1_ID) in avail_ids
    assert str(SLOT_RAO_2_ID) not in avail_ids

    # Cancel appointment releases SLOT_RAO_2_ID
    r_cancel = await client.post(
        f"/api/v1/appointments/{appt['appointment_id']}/cancel",
        headers={**v_headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={
            "call_id": call["call_id"],
            "journey_id": ver["journey_id"],
            "explicit_confirmation": True,
            "reason": "Travel conflict",
        },
    )
    assert r_cancel.status_code == 200
    assert r_cancel.json()["status"] == "CANCELLED"
    assert_matches_openapi("POST", "/appointments/{appointment_id}/cancel", 200, r_cancel.json())

    # Audit trail has BOOKED, RESCHEDULED, CANCELLED
    actions = {
        a.action
        for a in (
            await db_session.execute(
                select(AuditLog).where(AuditLog.resource_id == appt["appointment_id"])
            )
        ).scalars().all()
    }
    assert {"APPOINTMENT_BOOKED", "APPOINTMENT_RESCHEDULED", "APPOINTMENT_CANCELLED"}.issubset(actions)
    appointment_events = (
        await db_session.execute(
            select(RealtimeEventRecord).where(
                RealtimeEventRecord.event_type.in_(
                    {"appointment.booked", "appointment.rescheduled", "appointment.cancelled"}
                )
            )
        )
    ).scalars().all()
    event_call_ids = {
        event.payload["call_id"]
        for event in appointment_events
        if event.payload.get("appointment_id") == appt["appointment_id"]
    }
    assert event_call_ids == {call["call_id"]}


@pytest.mark.asyncio
async def test_concurrent_slot_booking_allows_only_one_winner(client, test_settings):
    headers = make_voice_headers(test_settings)
    call1, ver1 = await _verify_returning_patient(client, headers)

    # Register a second patient for concurrent race on the same slot
    call2 = (
        await client.post(
            "/api/v1/calls",
            headers=headers,
            json={"external_call_sid": f"lk-{uuid4().hex}", "channel": "WEBRTC"},
        )
    ).json()
    reg2 = (
        await client.post(
            "/api/v1/patients",
            headers={**headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
            json={
                "call_id": call2["call_id"],
                "full_name": "Concurrent Caller",
                "date_of_birth": "1991-01-05",
                "gender": "FEMALE",
                "phone_number": "+919876544444",
                "consent_recorded": True,
            },
        )
    ).json()

    req1 = client.post(
        "/api/v1/appointments",
        headers={
            **headers,
            "X-Verification-Token": ver1["verification_token"],
            "Idempotency-Key": f"idem-{uuid4().hex}",
        },
        json={
            "call_id": call1["call_id"],
            "journey_id": ver1["journey_id"],
            "patient_id": str(PATIENT_RETURNING_ID),
            "slot_id": str(SLOT_RAO_1_ID),
            "consultation_type": "IN_PERSON",
            "explicit_confirmation": True,
        },
    )
    req2 = client.post(
        "/api/v1/appointments",
        headers={
            **headers,
            "X-Verification-Token": reg2["verification_token"],
            "Idempotency-Key": f"idem-{uuid4().hex}",
        },
        json={
            "call_id": call2["call_id"],
            "journey_id": reg2["journey_id"],
            "patient_id": reg2["patient"]["patient_id"],
            "slot_id": str(SLOT_RAO_1_ID),
            "consultation_type": "IN_PERSON",
            "explicit_confirmation": True,
        },
    )
    r1, r2 = await asyncio.gather(req1, req2)
    statuses = sorted([r1.status_code, r2.status_code])
    assert statuses == [201, 409]
