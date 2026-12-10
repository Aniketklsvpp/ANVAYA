"""Tests for 15-state journey machine, cross-call recovery, and escalation interruption."""

from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.common.enums import JourneyState
from app.journey.state_machine import get_allowed_next_states, is_valid_transition
from app.models.reliability import AuditLog
from app.tests.conftest import assert_matches_openapi, make_supervisor_headers, make_voice_headers


def test_pure_state_machine_invariants():
    assert len(JourneyState) == 15
    assert is_valid_transition(JourneyState.CALL_STARTED, JourneyState.INTENT_IDENTIFIED)
    assert is_valid_transition(JourneyState.CALL_STARTED, JourneyState.ESCALATION)
    assert not is_valid_transition(JourneyState.CALL_STARTED, JourneyState.APPOINTMENT_CONFIRMED)
    assert not is_valid_transition(JourneyState.IDENTIFICATION_REQUIRED, JourneyState.VERIFIED)
    assert get_allowed_next_states(JourneyState.COMPLETED) == []


@pytest.mark.asyncio
async def test_journey_transitions_disconnection_recovery_and_escalation(client, test_settings, db_session):
    headers = make_voice_headers(test_settings)
    sup_headers = make_supervisor_headers(test_settings)

    # 1. Start call 1 -> register patient -> advance to APPOINTMENT_SELECTION -> drop call
    call1 = (
        await client.post(
            "/api/v1/calls",
            headers=headers,
            json={"external_call_sid": f"lk-{uuid4().hex}", "channel": "PSTN"},
        )
    ).json()
    jid = call1["journey_id"]

    # Reject invalid jump CALL_STARTED -> APPOINTMENT_CONFIRMED
    r_bad_jump = await client.post(
        f"/api/v1/journeys/{jid}/transitions",
        headers=headers,
        json={"call_id": call1["call_id"], "target_state": "APPOINTMENT_CONFIRMED"},
    )
    assert r_bad_jump.status_code == 409
    assert r_bad_jump.json()["error"]["code"] == "INVALID_STATE_TRANSITION"

    # Register new patient (lands in VERIFIED)
    reg = (
        await client.post(
            "/api/v1/patients",
            headers={**headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
            json={
                "call_id": call1["call_id"],
                "full_name": "Vikram Rao",
                "date_of_birth": "1985-08-19",
                "gender": "MALE",
                "phone_number": "+919876512345",
                "consent_recorded": True,
            },
        )
    ).json()

    # Transition VERIFIED -> APPOINTMENT_SELECTION
    r_sel = await client.post(
        f"/api/v1/journeys/{jid}/transitions",
        headers={**headers, "X-Verification-Token": reg["verification_token"]},
        json={"call_id": call1["call_id"], "target_state": "APPOINTMENT_SELECTION", "intent": "BOOK_APPOINTMENT"},
    )
    assert r_sel.status_code == 200
    assert r_sel.json()["current_state"] == "APPOINTMENT_SELECTION"
    assert_matches_openapi("POST", "/journeys/{journey_id}/transitions", 200, r_sel.json())

    # End call 1 due to drop
    r_end = await client.post(
        f"/api/v1/calls/{call1['call_id']}/end",
        headers=headers,
        json={"end_reason": "CALL_DROPPED", "duration_seconds": 55, "summary_note": "Dropped at slot selection"},
    )
    assert r_end.status_code == 200
    assert r_end.json()["status"] == "DROPPED"

    r_end_replay = await client.post(
        f"/api/v1/calls/{call1['call_id']}/end",
        headers=headers,
        json={
            "end_reason": "CALL_DROPPED",
            "duration_seconds": 55,
            "summary_note": "Dropped at slot selection",
        },
    )
    assert r_end_replay.status_code == 200
    assert r_end_replay.json()["ended_at"] == r_end.json()["ended_at"]

    r_end_conflict = await client.post(
        f"/api/v1/calls/{call1['call_id']}/end",
        headers=headers,
        json={
            "end_reason": "CALLER_HANGUP",
            "duration_seconds": 55,
            "summary_note": "Dropped at slot selection",
        },
    )
    assert r_end_conflict.status_code == 409
    end_audit_count = await db_session.scalar(
        select(func.count()).select_from(AuditLog).where(
            AuditLog.resource_id == call1["call_id"],
            AuditLog.action == "CALL_ENDED",
        )
    )
    assert end_audit_count == 1

    # 2. Returning call 2: lookup & OTP verify -> resumes persisted APPOINTMENT_SELECTION journey!
    call2 = (
        await client.post(
            "/api/v1/calls",
            headers=headers,
            json={"external_call_sid": f"lk-{uuid4().hex}", "channel": "PSTN"},
        )
    ).json()
    lookup2 = (
        await client.post(
            "/api/v1/patients/lookup",
            headers=headers,
            json={"call_id": call2["call_id"], "phone_number": "+919876512345"},
        )
    ).json()
    start2 = (
        await client.post(
            "/api/v1/patients/verification/start",
            headers=headers,
            json={"call_id": call2["call_id"], "candidate_ref": lookup2["candidate_ref"], "method": "SMS_OTP"},
        )
    ).json()
    otp2 = client.app.state.otp_sink[-1]["otp_code"]
    ver2 = (
        await client.post(
            "/api/v1/patients/verification/verify",
            headers=headers,
            json={"call_id": call2["call_id"], "verification_id": start2["verification_id"], "otp_code": otp2},
        )
    ).json()
    assert ver2["resumed_existing_journey"] is True
    assert ver2["journey_id"] == jid
    assert ver2["journey_state"] == "APPOINTMENT_SELECTION"

    # 3. Urgent escalation interruption from APPOINTMENT_SELECTION
    r_esc = await client.post(
        f"/api/v1/journeys/{jid}/transitions",
        headers={**headers, "X-Verification-Token": ver2["verification_token"]},
        json={"call_id": call2["call_id"], "target_state": "ESCALATION", "reason": "Caller reported dizziness"},
    )
    assert r_esc.status_code == 200
    assert r_esc.json()["current_state"] == "ESCALATION"

    # Voice agent CANNOT resolve ESCALATION -> 403 INSUFFICIENT_ROLE
    r_va_resume = await client.post(
        f"/api/v1/journeys/{jid}/transitions",
        headers={**headers, "X-Verification-Token": ver2["verification_token"]},
        json={"call_id": call2["call_id"], "target_state": "COMPLETED", "reason": "Attempted override"},
    )
    assert r_va_resume.status_code == 403
    assert r_va_resume.json()["error"]["code"] == "INSUFFICIENT_ROLE"

    # Supervisor CAN resolve ESCALATION -> COMPLETED
    r_sup_done = await client.post(
        f"/api/v1/journeys/{jid}/transitions",
        headers=sup_headers,
        json={"call_id": call2["call_id"], "target_state": "COMPLETED", "reason": "Handled by triage nurse"},
    )
    assert r_sup_done.status_code == 200
    assert r_sup_done.json()["current_state"] == "COMPLETED"
    assert r_sup_done.json()["allowed_next_states"] == []

    # History recorded chronologically
    r_hist = await client.get(f"/api/v1/journeys/{jid}/history", headers=headers)
    assert r_hist.status_code == 200
    assert len(r_hist.json()["transitions"]) >= 5
    assert_matches_openapi("GET", "/journeys/{journey_id}/history", 200, r_hist.json())
