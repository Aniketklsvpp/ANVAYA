import json
from datetime import date, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import func, select

from app.common.enums import CommunicationConsentSource, Gender
from app.core.exceptions import AppError
from app.models.appointment import Appointment, AppointmentSlot
from app.models.communication import Notification
from app.models.events import RealtimeEventRecord
from app.models.journey import CallSession, PatientJourney
from app.models.patient import Patient
from app.models.safety import EscalationRecord
from app.receptionist.intent import (
    IntentClassification,
    classify_intent,
    classify_without_llm,
)
from app.seed import (
    BRANCH_BGR_ID,
    BRANCH_WFD_ID,
    DEPT_CARD_ID,
    HOSPITAL_ID,
    PATIENT_RETURNING_ID,
)


async def _start_session(
    client, *, branch_id: UUID = BRANCH_BGR_ID
) -> tuple[dict, dict[str, str]]:
    response = await client.post(
        "/api/v1/receptionist/sessions",
        json={
            "hospital_id": str(HOSPITAL_ID),
            "branch_id": str(branch_id),
            "language": "en",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    headers = {"Authorization": f"Bearer {body['session_token']}"}
    return body, headers


async def _verify_patient_by_phone(client, headers, phone_number: str) -> dict:
    lookup = await client.post(
        "/api/v1/receptionist/patients/lookup",
        headers=headers,
        json={"phone_number": phone_number},
    )
    assert lookup.status_code == 200
    assert lookup.json()["match_found"] is True
    start = await client.post(
        "/api/v1/receptionist/patients/verification/start",
        headers=headers,
        json={"method": "SMS_OTP"},
    )
    assert start.status_code == 200
    verification_id = start.json()["verification_id"]
    inbox = await client.get(
        f"/api/v1/receptionist/patients/verification/{verification_id}/demo-code",
        headers=headers,
    )
    assert inbox.status_code == 200
    verified = await client.post(
        "/api/v1/receptionist/patients/verification/verify",
        headers=headers,
        json={"otp_code": inbox.json()["code"]},
    )
    assert verified.status_code == 200, verified.text
    return verified.json()


def _use_deterministic_receptionist_intents(monkeypatch):
    async def classify_deterministically(text, *, departments, settings):
        return (
            classify_without_llm(text, departments=departments, settings=settings),
            "RULE_BASED_FALLBACK",
        )

    monkeypatch.setattr(
        "app.api.v1.receptionist.classify_intent",
        classify_deterministically,
    )


@pytest.mark.asyncio
async def test_receptionist_session_requires_scoped_session_token(client):
    missing = await client.get("/api/v1/receptionist/departments")
    assert missing.status_code == 401

    session, headers = await _start_session(client)
    departments = await client.get("/api/v1/receptionist/departments", headers=headers)
    assert departments.status_code == 200
    assert {item["name"] for item in departments.json()["departments"]} >= {
        "Cardiology",
        "General Medicine",
    }

    unverified_records = await client.get(
        "/api/v1/receptionist/patients/appointments",
        headers=headers,
    )
    assert unverified_records.status_code == 403
    assert "session_token" in session


@pytest.mark.asyncio
async def test_returning_patient_verification_unlocks_appointments(client, db_session, monkeypatch):
    async def classify_deterministically(text, *, departments, settings):
        return (
            classify_without_llm(text, departments=departments, settings=settings),
            "RULE_BASED_FALLBACK",
        )

    monkeypatch.setattr(
        "app.api.v1.receptionist.classify_intent",
        classify_deterministically,
    )
    session, headers = await _start_session(client)
    lookup = await client.post(
        "/api/v1/receptionist/patients/lookup",
        headers=headers,
        json={"phone_number": "+919876500001"},
    )
    assert lookup.status_code == 200
    assert lookup.json()["match_found"] is True
    assert "+919876500001" not in lookup.text
    assert "candidate_ref" not in lookup.json()

    start = await client.post(
        "/api/v1/receptionist/patients/verification/start",
        headers=headers,
        json={"method": "SMS_OTP"},
    )
    assert start.status_code == 200
    assert "no SMS" in start.json()["message"]
    verification_id = start.json()["verification_id"]

    inbox = await client.get(
        f"/api/v1/receptionist/patients/verification/{verification_id}/demo-code",
        headers=headers,
    )
    assert inbox.status_code == 200
    assert "not sent" in inbox.json()["warning"]

    verified = await client.post(
        "/api/v1/receptionist/patients/verification/verify",
        headers=headers,
        json={"otp_code": inbox.json()["code"]},
    )
    assert verified.status_code == 200
    assert verified.json()["verified"] is True
    assert verified.json()["display_name"] == "Priya Nair"
    assert "verification_token" not in verified.json()
    assert "appointments" in verified.json()

    appointments = await client.get(
        "/api/v1/receptionist/patients/appointments",
        headers=headers,
    )
    assert appointments.status_code == 200
    assert appointments.json()["patient_id"] == str(PATIENT_RETURNING_ID)
    appointment_fields = {
        "booking_reference",
        "doctor_name",
        "department_name",
        "start_time",
        "status",
    }
    expected_summaries = [
        {field: appointment[field] for field in appointment_fields}
        for appointment in appointments.json()["appointments"][:5]
    ]
    assert verified.json()["appointments"] == expected_summaries
    assert len(verified.json()["appointments"]) <= 5
    assert all(set(summary) == appointment_fields for summary in verified.json()["appointments"])
    verification_event = (
        await db_session.execute(
            select(RealtimeEventRecord)
            .where(RealtimeEventRecord.event_type == "patient.verified")
            .order_by(RealtimeEventRecord.seq.desc())
            .limit(1)
        )
    ).scalar_one()
    call = (
        await db_session.execute(
            select(CallSession).where(CallSession.id == UUID(session["call_id"]))
        )
    ).scalar_one()
    journey = (
        await db_session.execute(
            select(PatientJourney).where(PatientJourney.id == call.journey_id)
        )
    ).scalar_one()
    assert verification_event.payload == {
        "call_id": session["call_id"],
        "journey_id": str(call.journey_id),
        "journey_state": journey.current_state,
    }

    booking_turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "I've called before. I need help booking another appointment."},
    )
    assert booking_turn.status_code == 200
    assert "welcome back" in booking_turn.json()["assistant_reply"].casefold()
    assert "Cardiology" in booking_turn.json()["assistant_reply"]

    async def unexpected_history_read(*args, **kwargs):
        raise AssertionError("verified appointment summaries should be reused from the session")

    with monkeypatch.context() as scoped:
        scoped.setattr(
            "app.api.v1.receptionist.appointment_service.list_patient_appointments",
            unexpected_history_read,
        )
        history_turn = await client.post(
            "/api/v1/receptionist/turns",
            headers=headers,
            json={"text": "List my appointments"},
        )
    assert history_turn.status_code == 200
    assert verified.json()["appointments"][0]["booking_reference"] in history_turn.json()["assistant_reply"]
    assert verified.json()["appointments"][0]["doctor_name"] in history_turn.json()["assistant_reply"]
    assert verified.json()["appointments"][0]["status"] in history_turn.json()["assistant_reply"]

    appointment_date = date.today() + timedelta(days=1)
    availability = await client.get(
        "/api/v1/receptionist/availability",
        headers=headers,
        params={
            "date_from": appointment_date.isoformat(),
            "date_to": appointment_date.isoformat(),
            "department_id": str(DEPT_CARD_ID),
        },
    )
    assert availability.status_code == 200
    slot = availability.json()["slots"][0]
    booked = await client.post(
        "/api/v1/receptionist/appointments",
        headers=headers,
        json={
            "slot_id": slot["slot_id"],
            "consultation_type": slot["consultation_type"],
            "explicit_confirmation": True,
        },
    )
    assert booked.status_code == 201, booked.text
    refreshed_history_turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "List my appointments"},
    )
    assert refreshed_history_turn.status_code == 200
    assert booked.json()["booking_reference"] in refreshed_history_turn.json()["assistant_reply"]


@pytest.mark.asyncio
async def test_verified_patient_with_no_appointments_returns_empty_list(client):
    _, headers = await _start_session(client, branch_id=BRANCH_WFD_ID)
    lookup = await client.post(
        "/api/v1/receptionist/patients/lookup",
        headers=headers,
        json={"phone_number": "+919876500002"},
    )
    assert lookup.status_code == 200
    assert lookup.json()["match_found"] is True

    start = await client.post(
        "/api/v1/receptionist/patients/verification/start",
        headers=headers,
        json={"method": "SMS_OTP"},
    )
    assert start.status_code == 200
    verification_id = start.json()["verification_id"]
    inbox = await client.get(
        f"/api/v1/receptionist/patients/verification/{verification_id}/demo-code",
        headers=headers,
    )
    assert inbox.status_code == 200

    verified = await client.post(
        "/api/v1/receptionist/patients/verification/verify",
        headers=headers,
        json={"otp_code": inbox.json()["code"]},
    )
    assert verified.status_code == 200
    assert verified.json()["appointments"] == []

    history = await client.get(
        "/api/v1/receptionist/patients/appointments",
        headers=headers,
    )
    assert history.status_code == 200
    assert history.json()["appointments"] == []

    history_turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "List my appointments"},
    )
    assert history_turn.status_code == 200
    reply = history_turn.json()["assistant_reply"].casefold()
    assert "no appointments" in reply or "ಅಪಾಯಿಂಟ್" in reply
    assert "welcome back" not in reply


@pytest.mark.asyncio
async def test_appointment_context_is_isolated_between_reception_sessions(client):
    _, returning_headers = await _start_session(client, branch_id=BRANCH_BGR_ID)
    _, empty_headers = await _start_session(client, branch_id=BRANCH_WFD_ID)
    returning_patient = await _verify_patient_by_phone(
        client,
        returning_headers,
        "+919876500001",
    )
    empty_patient = await _verify_patient_by_phone(
        client,
        empty_headers,
        "+919876500002",
    )
    assert returning_patient["appointments"]
    assert empty_patient["appointments"] == []

    returning_turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=returning_headers,
        json={"text": "List my appointments"},
    )
    empty_turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=empty_headers,
        json={"text": "List my appointments"},
    )
    assert returning_turn.status_code == 200
    assert empty_turn.status_code == 200
    reference = returning_patient["appointments"][0]["booking_reference"]
    assert reference in returning_turn.json()["assistant_reply"]
    assert reference not in empty_turn.json()["assistant_reply"]
    assert "welcome back" not in empty_turn.json()["assistant_reply"].casefold()


@pytest.mark.asyncio
async def test_new_patient_booking_requires_confirmation_and_records_local_notifications(
    client,
    db_session,
):
    session, headers = await _start_session(client)
    unique = uuid4().hex[:8]
    registration = await client.post(
        "/api/v1/receptionist/patients/register",
        headers=headers,
        json={
            "full_name": f"Demo Patient {unique}",
            "date_of_birth": "1994-06-15",
            "gender": Gender.UNDISCLOSED.value,
            "phone_number": f"+91{uuid4().int % 10**10:010d}",
            "email": f"demo-{unique}@example.org",
            "consent_recorded": True,
            "explicit_confirmation": True,
        },
    )
    assert registration.status_code == 201, registration.text
    assert registration.json()["registered"] is True

    appointment_date = date.today() + timedelta(days=1)
    availability = await client.get(
        "/api/v1/receptionist/availability",
        headers=headers,
        params={
            "date_from": appointment_date.isoformat(),
            "date_to": appointment_date.isoformat(),
            "department_id": str(DEPT_CARD_ID),
        },
    )
    assert availability.status_code == 200
    slot = availability.json()["slots"][0]

    not_confirmed = await client.post(
        "/api/v1/receptionist/appointments",
        headers=headers,
        json={
            "slot_id": slot["slot_id"],
            "consultation_type": slot["consultation_type"],
            "explicit_confirmation": False,
        },
    )
    assert not_confirmed.status_code == 422
    assert not_confirmed.json()["error"]["code"] == "CONFIRMATION_REQUIRED"

    confirmed_payload = {
        "slot_id": slot["slot_id"],
        "consultation_type": slot["consultation_type"],
        "explicit_confirmation": True,
    }
    booked = await client.post(
        "/api/v1/receptionist/appointments",
        headers=headers,
        json=confirmed_payload,
    )
    assert booked.status_code == 201, booked.text
    body = booked.json()
    assert body["status"] == "CONFIRMED"
    assert body["booking_reference"].startswith("ANV-")
    assert body["notifications"]
    assert all(item["status"] == "FAILED" for item in body["notifications"])
    assert all(
        "no external sms was sent" in item["message"].casefold()
        for item in body["notifications"]
    )
    appointment_notifications = (
        await db_session.execute(
            select(Notification).where(
                Notification.appointment_id == UUID(body["appointment_id"])
            )
        )
    ).scalars().all()
    assert len(appointment_notifications) == len(body["notifications"])
    assert all(item.trigger_event == "APPOINTMENT_BOOKED" for item in appointment_notifications)

    replay = await client.post(
        "/api/v1/receptionist/appointments",
        headers=headers,
        json=confirmed_payload,
    )
    assert replay.status_code == 201
    assert replay.json()["appointment_id"] == body["appointment_id"]
    appointment_count = await db_session.scalar(
        select(func.count()).select_from(Appointment).where(
            Appointment.patient_id != PATIENT_RETURNING_ID,
            Appointment.booking_reference == body["booking_reference"],
        )
    )
    assert appointment_count == 1
    notification_count = await db_session.scalar(
        select(func.count()).select_from(Notification).where(
            Notification.call_id == UUID(session["call_id"]),
        )
    )
    assert notification_count >= 1


@pytest.mark.asyncio
async def test_booking_succeeds_when_sms_notifications_are_opted_out(client, db_session):
    _, headers = await _start_session(client)
    await _verify_patient_by_phone(client, headers, "+919876500001")

    patient = (
        await db_session.execute(
            select(Patient).where(Patient.id == PATIENT_RETURNING_ID)
        )
    ).scalar_one()
    patient.consent_source = CommunicationConsentSource.SUPERVISOR_UPDATE.value
    patient.sms_opt_in = False
    await db_session.commit()

    appointment_date = date.today() + timedelta(days=1)
    availability = await client.get(
        "/api/v1/receptionist/availability",
        headers=headers,
        params={
            "date_from": appointment_date.isoformat(),
            "date_to": appointment_date.isoformat(),
            "department_id": str(DEPT_CARD_ID),
        },
    )
    assert availability.status_code == 200
    slot = availability.json()["slots"][0]
    booked = await client.post(
        "/api/v1/receptionist/appointments",
        headers=headers,
        json={
            "slot_id": slot["slot_id"],
            "consultation_type": slot["consultation_type"],
            "explicit_confirmation": True,
        },
    )
    assert booked.status_code == 201, booked.text
    assert booked.json()["status"] == "CONFIRMED"
    assert booked.json()["notifications"]
    assert all(item["status"] == "FAILED" for item in booked.json()["notifications"])
    assert all("not opted in" in item["message"].casefold() for item in booked.json()["notifications"])

    appointment = (
        await db_session.execute(
            select(Appointment).where(Appointment.id == UUID(booked.json()["appointment_id"]))
        )
    ).scalar_one()
    assert appointment.status == "CONFIRMED"


@pytest.mark.asyncio
async def test_emergency_turn_creates_dashboard_escalation_and_pauses_tools(client, db_session):
    _, headers = await _start_session(client)
    turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "I have severe chest pain and difficulty breathing."},
    )
    assert turn.status_code == 200
    assert turn.json()["escalated"] is True
    assert turn.json()["escalation_id"]
    assistant_reply = turn.json()["assistant_reply"].casefold()
    assert "diagnose" in assistant_reply
    assert "recorded" in assistant_reply
    assert "does not connect" in assistant_reply

    blocked = await client.get("/api/v1/receptionist/availability", headers=headers, params={
        "date_from": date.today().isoformat(),
        "date_to": date.today().isoformat(),
    })
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "SAFETY_ESCALATED"

    escalations = (
        await db_session.execute(
            select(EscalationRecord).where(
                EscalationRecord.id == UUID(turn.json()["escalation_id"])
            )
        )
    ).scalars().all()
    assert len(escalations) == 1
    assert escalations[0].status == "OPEN"

    repeated = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "I still need help."},
    )
    assert repeated.status_code == 200
    assert repeated.json()["escalation_id"] == turn.json()["escalation_id"]
    assert "does not connect" in repeated.json()["assistant_reply"].casefold()


@pytest.mark.asyncio
async def test_human_assistance_response_does_not_claim_staff_contact(client, db_session):
    session, headers = await _start_session(client)
    assistance = await client.post("/api/v1/receptionist/assistance", headers=headers)
    assert assistance.status_code == 201
    assert assistance.json()["escalated"] is True
    assert "recorded" in assistance.json()["message"].casefold()
    assert "does not connect" in assistance.json()["message"].casefold()

    repeated = await client.post("/api/v1/receptionist/assistance", headers=headers)
    assert repeated.status_code == 201
    assert repeated.json()["escalation_id"] == assistance.json()["escalation_id"]
    assert "does not connect" in repeated.json()["message"].casefold()
    ended = await client.post("/api/v1/receptionist/sessions/end", headers=headers)
    assert ended.status_code == 200
    call = (
        await db_session.execute(
            select(CallSession).where(CallSession.id == UUID(session["call_id"]))
        )
    ).scalar_one()
    assert call.status == "ENDED"
    assert call.end_reason == "COMPLETED"


@pytest.mark.asyncio
async def test_booking_conversation_checks_real_availability_but_does_not_book(
    client,
    db_session,
    monkeypatch,
):
    async def classify_booking(text, *, departments, settings):
        return (
            IntentClassification(
                intent="BOOK_APPOINTMENT",
                patient_type="NEW",
                department="Cardiology",
                preferred_date=date.today() + timedelta(days=1),
            ),
            "RULE_BASED_FALLBACK",
        )

    monkeypatch.setattr("app.api.v1.receptionist.classify_intent", classify_booking)
    _, headers = await _start_session(client)
    first_turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "I want a cardiology appointment tomorrow"},
    )
    assert first_turn.status_code == 200, first_turn.text
    assert first_turn.json()["availability_slots"] == []
    assert "registration" in first_turn.json()["assistant_reply"]

    registration = await client.post(
        "/api/v1/receptionist/patients/register",
        headers=headers,
        json={
            "full_name": f"Conversation Patient {uuid4().hex[:8]}",
            "date_of_birth": "1994-06-15",
            "gender": Gender.UNDISCLOSED.value,
            "phone_number": f"+91{uuid4().int % 10**10:010d}",
            "consent_recorded": True,
            "explicit_confirmation": True,
        },
    )
    assert registration.status_code == 201

    turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "Book me a cardiology appointment tomorrow"},
    )
    assert turn.status_code == 200, turn.text
    response = turn.json()
    assert response["intent"] == "BOOK_APPOINTMENT"
    assert len(response["availability_slots"]) > 0
    assert "Select a slot and confirm" in response["assistant_reply"]
    assert await db_session.scalar(
        select(func.count()).select_from(Appointment).where(
            Appointment.patient_id != PATIENT_RETURNING_ID,
        )
    ) == 0


@pytest.mark.asyncio
async def test_reschedule_revalidates_slot_preserves_original_and_refreshes_context(
    client,
    db_session,
    monkeypatch,
):
    _use_deterministic_receptionist_intents(monkeypatch)
    _, headers = await _start_session(client)
    await _verify_patient_by_phone(client, headers, "+919876500001")

    original_response = await client.get(
        "/api/v1/receptionist/patients/appointments",
        headers=headers,
    )
    assert original_response.status_code == 200
    original = original_response.json()["appointments"][0]
    original_id = UUID(original["appointment_id"])
    original_slot_id = UUID(original["slot_id"])
    original_record = await db_session.get(Appointment, original_id)
    assert original_record is not None

    reschedule = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "Please reschedule my appointment for tomorrow"},
    )
    assert reschedule.status_code == 200
    assert len(reschedule.json()["availability_slots"]) >= 2
    unavailable_slot_id = UUID(reschedule.json()["availability_slots"][0]["slot_id"])

    select_slot = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "1"},
    )
    assert select_slot.status_code == 200
    assert "confirm" in select_slot.json()["assistant_reply"].casefold()

    unavailable_slot = await db_session.get(AppointmentSlot, unavailable_slot_id)
    assert unavailable_slot is not None
    unavailable_slot.is_available = False
    await db_session.commit()

    rejected_slot = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "yes"},
    )
    assert rejected_slot.status_code == 200
    assert "no longer available" in rejected_slot.json()["assistant_reply"].casefold()
    await db_session.refresh(original_record)
    assert original_record.status == "CONFIRMED"
    assert original_record.slot_id == original_slot_id
    assert len(rejected_slot.json()["availability_slots"]) == 1

    choose_alternative = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "1"},
    )
    assert choose_alternative.status_code == 200
    confirmed = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "yes"},
    )
    assert confirmed.status_code == 200
    assert "rescheduled" in confirmed.json()["assistant_reply"].casefold()

    refreshed = await client.get(
        "/api/v1/receptionist/patients/appointments",
        headers=headers,
    )
    assert refreshed.status_code == 200
    updated = next(
        item
        for item in refreshed.json()["appointments"]
        if item["appointment_id"] == str(original_id)
    )
    assert updated["status"] == "RESCHEDULED"
    assert updated["slot_id"] != str(original_slot_id)

    repeated_confirmation = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "yes"},
    )
    assert repeated_confirmation.status_code == 200
    await db_session.refresh(original_record)
    assert original_record.status == "RESCHEDULED"


@pytest.mark.asyncio
async def test_cancellation_requires_selection_and_explicit_confirmation_and_refreshes_history(
    client,
    db_session,
    monkeypatch,
):
    _use_deterministic_receptionist_intents(monkeypatch)
    _, headers = await _start_session(client)
    await _verify_patient_by_phone(client, headers, "+919876500001")

    availability = await client.get(
        "/api/v1/receptionist/availability",
        headers=headers,
        params={
            "date_from": (date.today() + timedelta(days=1)).isoformat(),
            "date_to": (date.today() + timedelta(days=1)).isoformat(),
            "department_id": str(DEPT_CARD_ID),
        },
    )
    assert availability.status_code == 200
    slot = availability.json()["slots"][0]
    booked = await client.post(
        "/api/v1/receptionist/appointments",
        headers=headers,
        json={
            "slot_id": slot["slot_id"],
            "consultation_type": slot["consultation_type"],
            "explicit_confirmation": True,
        },
    )
    assert booked.status_code == 201, booked.text
    booking_reference = booked.json()["booking_reference"]

    ask_which = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "Cancel my appointment"},
    )
    assert ask_which.status_code == 200
    assert "which one" in ask_which.json()["assistant_reply"].casefold()
    assert "ANV-2026-SEED01" in ask_which.json()["assistant_reply"]
    assert booking_reference in ask_which.json()["assistant_reply"]

    selected = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "second"},
    )
    assert selected.status_code == 200
    assert "confirm cancellation" in selected.json()["assistant_reply"].casefold()
    rejected = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "no"},
    )
    assert rejected.status_code == 200
    assert "no appointment changes" in rejected.json()["assistant_reply"].casefold()

    current_booked = await db_session.scalar(
        select(Appointment).where(Appointment.booking_reference == booking_reference)
    )
    assert current_booked is not None
    assert current_booked.status == "CONFIRMED"

    ask_which_again = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": f"Cancel my appointment {booking_reference}"},
    )
    assert ask_which_again.status_code == 200
    selected_again = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": booking_reference},
    )
    assert selected_again.status_code == 200
    assert "confirm cancellation" in selected_again.json()["assistant_reply"].casefold()
    cancelled = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "yes"},
    )
    assert cancelled.status_code == 200
    assert "has been cancelled" in cancelled.json()["assistant_reply"].casefold()
    await db_session.refresh(current_booked)
    assert current_booked.status == "CANCELLED"

    refreshed_history = await client.get(
        "/api/v1/receptionist/patients/appointments",
        headers=headers,
    )
    assert refreshed_history.status_code == 200
    updated = next(
        item
        for item in refreshed_history.json()["appointments"]
        if item["booking_reference"] == booking_reference
    )
    assert updated["status"] == "CANCELLED"


@pytest.mark.asyncio
async def test_unverified_caller_cannot_start_appointment_change_or_read_history(client):
    _, headers = await _start_session(client)
    turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "Cancel my appointment"},
    )
    assert turn.status_code == 200
    assert "verify your identity" in turn.json()["assistant_reply"].casefold()

    history = await client.get(
        "/api/v1/receptionist/patients/appointments",
        headers=headers,
    )
    assert history.status_code == 403
    assert history.json()["error"]["code"] == "PATIENT_NOT_VERIFIED"


@pytest.mark.asyncio
async def test_appointment_change_context_cannot_cross_patients_or_branches(client, db_session, monkeypatch):
    _use_deterministic_receptionist_intents(monkeypatch)
    _, returning_headers = await _start_session(client, branch_id=BRANCH_BGR_ID)
    _, empty_headers = await _start_session(client, branch_id=BRANCH_WFD_ID)
    await _verify_patient_by_phone(client, returning_headers, "+919876500001")
    empty_verified = await _verify_patient_by_phone(
        client,
        empty_headers,
        "+919876500002",
    )
    assert empty_verified["appointments"] == []

    attempt = await client.post(
        "/api/v1/receptionist/turns",
        headers=empty_headers,
        json={"text": "Cancel my appointment ANV-2026-SEED01"},
    )
    assert attempt.status_code == 200
    reply = attempt.json()["assistant_reply"].casefold()
    assert "active appointment" in reply
    assert "couldn't find" in reply
    assert "anv-2026-seed01" not in reply

    source_appointment = await db_session.scalar(
        select(Appointment).where(Appointment.booking_reference == "ANV-2026-SEED01")
    )
    assert source_appointment is not None
    assert source_appointment.status == "CONFIRMED"


@pytest.mark.asyncio
async def test_reschedule_backend_failure_escalates_without_claiming_success(
    client,
    db_session,
    monkeypatch,
):
    _use_deterministic_receptionist_intents(monkeypatch)
    _, headers = await _start_session(client)
    await _verify_patient_by_phone(client, headers, "+919876500001")
    original = await db_session.scalar(
        select(Appointment).where(Appointment.patient_id == PATIENT_RETURNING_ID)
    )
    assert original is not None
    original_slot_id = original.slot_id

    async def fail_reschedule(*args, **kwargs):
        raise AppError(503, "SYSTEM_UNAVAILABLE", "Simulated appointment-service failure.")

    monkeypatch.setattr(
        "app.api.v1.receptionist.appointment_service.reschedule_appointment",
        fail_reschedule,
    )
    offered = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "Reschedule my appointment tomorrow"},
    )
    assert offered.status_code == 200
    selected = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "1"},
    )
    assert selected.status_code == 200
    failed = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "yes"},
    )
    assert failed.status_code == 200
    assert failed.json()["escalated"] is True
    assert failed.json()["intent"] == "HUMAN_HELP"
    assert "couldn't complete" in failed.json()["assistant_reply"].casefold()
    assert "rescheduled" not in failed.json()["assistant_reply"].casefold()
    await db_session.refresh(original)
    assert original.status == "CONFIRMED"
    assert original.slot_id == original_slot_id


@pytest.mark.asyncio
async def test_unavailable_local_speech_adapters_return_clear_fallback_errors(client, monkeypatch):
    _, headers = await _start_session(client)

    def unavailable(*_args, **_kwargs):
        raise RuntimeError("local speech adapter unavailable")

    monkeypatch.setattr("app.api.v1.receptionist.transcribe_local_audio", unavailable)
    transcription = await client.post(
        "/api/v1/receptionist/speech/transcribe",
        headers=headers,
        files={"audio": ("recording.wav", b"wave-data", "audio/wav")},
    )
    assert transcription.status_code == 503
    assert transcription.json()["error"]["code"] == "STT_UNAVAILABLE"
    assert "typing" in transcription.json()["error"]["message"]

    monkeypatch.setattr("app.api.v1.receptionist.synthesize_local_speech", unavailable)
    speech = await client.post(
        "/api/v1/receptionist/speech/synthesize",
        headers=headers,
        json={"text": "Your appointment is confirmed."},
    )
    assert speech.status_code == 503
    assert speech.json()["error"]["code"] == "TTS_UNAVAILABLE"
    assert "written response" in speech.json()["error"]["message"]


def test_deterministic_local_intent_routes_specialty_and_date(test_settings):
    result = classify_without_llm(
        "I am a new patient and want to book a cardiology appointment tomorrow",
        departments=["Cardiology", "General Medicine"],
        settings=test_settings,
    )
    assert result.intent == "BOOK_APPOINTMENT"
    assert result.patient_type == "NEW"
    assert result.department == "Cardiology"
    today = datetime.now(ZoneInfo(test_settings.hospital_default_timezone)).date()
    assert result.preferred_date == today + timedelta(days=1)


@pytest.mark.asyncio
async def test_llm_human_help_does_not_override_a_booking_request(monkeypatch, test_settings):
    async def classify_as_human_help(*args, **kwargs):
        return IntentClassification(
            intent="HUMAN_HELP",
            patient_type="UNKNOWN",
            department=None,
            preferred_date=None,
        )

    monkeypatch.setattr(
        "app.receptionist.intent.classify_with_local_llm",
        classify_as_human_help,
    )
    result, _ = await classify_intent(
        "I need help booking another appointment",
        departments=["Cardiology"],
        settings=test_settings,
    )
    assert result.intent == "BOOK_APPOINTMENT"


@pytest.mark.asyncio
async def test_local_llm_unavailable_uses_rules_and_remote_endpoint_is_rejected(test_settings):
    settings = test_settings.model_copy(
        update={
            "local_llm_base_url": "http://example.invalid:11434",
            "local_llm_timeout_seconds": 0.1,
        }
    )
    result, mode = await classify_intent(
        "Please book a cardiology appointment tomorrow.",
        departments=["Cardiology"],
        settings=settings,
    )
    assert mode == "RULE_BASED_FALLBACK"
    assert result.intent == "BOOK_APPOINTMENT"
    assert result.department == "Cardiology"


@pytest.mark.asyncio
async def test_local_llm_uses_loopback_and_validated_json(monkeypatch, test_settings):
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "127.0.0.1"
        request_body = json.loads(request.content)
        assert request_body["model"] == test_settings.local_llm_model
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps(
                        {
                            "intent": "BOOK_APPOINTMENT",
                            "patient_type": "UNKNOWN",
                            "department": "General Medicine",
                            "preferred_date": "2023-04-01",
                        }
                    )
                }
            },
        )

    original_client = httpx.AsyncClient

    def fake_client(*args, **kwargs):
        return original_client(*args, transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr("app.receptionist.intent.httpx.AsyncClient", fake_client)
    settings = test_settings.model_copy(
        update={"local_llm_base_url": "http://127.0.0.1:11434"}
    )
    result, mode = await classify_intent(
        "I am a new patient and need a cardiology appointment tomorrow",
        departments=["Cardiology"],
        settings=settings,
    )
    assert mode == "LOCAL_OLLAMA"
    assert result.patient_type == "NEW"
    assert result.department == "Cardiology"
    assert result.preferred_date == date.today() + timedelta(days=1)


@pytest.mark.asyncio
async def test_intent_preserves_valid_llm_fields_and_rejects_malformed(monkeypatch, test_settings):
    real_async_client = httpx.AsyncClient

    def patch_ollama_handler(handler):
        def fake_client(*args, **kwargs):
            kwargs.pop("transport", None)
            return real_async_client(*args, transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr("app.receptionist.intent.httpx.AsyncClient", fake_client)

    async def mock_ollama_json(payload: dict):
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        patch_ollama_handler(handler)

    settings = test_settings.model_copy(update={"local_llm_base_url": "http://127.0.0.1:11434"})
    depts = ["Cardiology", "General Medicine", "Orthopedics"]
    tomorrow = datetime.now(ZoneInfo(settings.hospital_default_timezone)).date() + timedelta(days=1)

    # 1. Valid LLM department & patient_type survive when regex cannot match them
    await mock_ollama_json({
        "intent": "BOOK_APPOINTMENT",
        "patient_type": "RETURNING",
        "department": "Orthopedics",
        "preferred_date": tomorrow.isoformat(),
    })
    res, mode = await classify_intent(
        "I visited before and my joint aches tomorrow",
        departments=depts,
        settings=settings,
    )
    assert mode == "LOCAL_OLLAMA"
    assert res.department == "Orthopedics"
    assert res.patient_type == "RETURNING"
    assert res.preferred_date == tomorrow

    # 2. Invalid/unsupported LLM department is rejected safely; valid deterministic fills or leaves None
    await mock_ollama_json({
        "intent": "BOOK_APPOINTMENT",
        "patient_type": "UNKNOWN",
        "department": "Cosmic Astrology",
        "preferred_date": None,
    })
    res_bad_dept, mode = await classify_intent(
        "Need an appointment",
        departments=depts,
        settings=settings,
    )
    assert mode == "LOCAL_OLLAMA"
    assert res_bad_dept.department is None

    # 3. Malformed non-JSON LLM output safely triggers deterministic fallback without crashing
    async def bad_json_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": "NOT_VALID_JSON"}})

    patch_ollama_handler(bad_json_handler)
    res_malformed, mode = await classify_intent(
        "Mujhe kal heart doctor dekhna hai",
        departments=depts,
        settings=settings,
    )
    assert mode == "RULE_BASED_FALLBACK"
    assert res_malformed.department == "Cardiology"
    assert res_malformed.preferred_date == tomorrow


    # 4. Ollama timeout invokes deterministic fallback without blocking conversation
    async def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("simulated CPU timeout")

    patch_ollama_handler(timeout_handler)
    res_timeout, mode = await classify_intent(
        "I want a cardiology appointment tomorrow",
        departments=depts,
        settings=settings,
    )
    assert mode == "RULE_BASED_FALLBACK"
    assert res_timeout.intent == "BOOK_APPOINTMENT"
    assert res_timeout.department == "Cardiology"
    assert res_timeout.preferred_date == tomorrow

    # 5. Direct unit test of valid EN SAPI voice detection vs missing HI/KN voices
    from app.receptionist import speech as speech_mod

    monkeypatch.setattr(
        speech_mod,
        "inspect_installed_sapi_voices",
        lambda: [
            speech_mod.InstalledVoice(
                voice_id="david",
                name="Microsoft David Desktop - English",
                language_codes=("en",),
            )
        ],
    )
    assert speech_mod.get_tts_language_availability() == {"en": True, "hi": False, "kn": False}


def test_multilingual_deterministic_extraction_and_ambiguity(test_settings):
    depts = ["Cardiology", "General Medicine", "Orthopedics", "Diagnostics & Lab"]
    tomorrow = datetime.now(ZoneInfo(test_settings.hospital_default_timezone)).date() + timedelta(days=1)

    hi = classify_without_llm(
        "मुझे कल कार्डियोलॉजी का अपॉइंटमेंट चाहिए",
        departments=depts,
        settings=test_settings,
    )
    assert hi.intent == "BOOK_APPOINTMENT"
    assert hi.department == "Cardiology"
    assert hi.preferred_date == tomorrow

    kn_mix = classify_without_llm(
        "ನನಗೆ ನಾಳೆ ಹೃದಯ ವಿಭಾಗದ appointment ಬೇಕು",
        departments=depts,
        settings=test_settings,
    )
    assert kn_mix.intent == "BOOK_APPOINTMENT"
    assert kn_mix.department == "Cardiology"
    assert kn_mix.preferred_date == tomorrow

    kanglish = classify_without_llm(
        "Nange cardiology doctor appointment beku naale.",
        departments=depts,
        settings=test_settings,
    )
    assert kanglish.intent == "BOOK_APPOINTMENT"
    assert kanglish.department == "Cardiology"
    assert kanglish.preferred_date == tomorrow

    # Ambiguous multi-department utterance must NOT guess a single department
    ambiguous = classify_without_llm(
        "Maybe heart or bone appointment next week",
        departments=depts,
        settings=test_settings,
    )
    assert ambiguous.department is None
    assert ambiguous.preferred_date is None


@pytest.mark.asyncio
async def test_saved_patient_language_is_call_scoped_and_not_overwritten(
    client,
    db_session,
    monkeypatch,
):
    _use_deterministic_receptionist_intents(monkeypatch)
    patient = await db_session.get(Patient, PATIENT_RETURNING_ID)
    assert patient is not None
    patient.preferred_language = "kn"
    await db_session.commit()

    _, headers = await _start_session(client)
    await _verify_patient_by_phone(client, headers, "+919876500001")

    brief_english_ack = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "Okay", "language": "en"},
    )
    assert brief_english_ack.status_code == 200
    assert brief_english_ack.json()["session_language"] == "kn"

    explicit_switch = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "Please speak in English", "language": "en"},
    )
    assert explicit_switch.status_code == 200
    assert explicit_switch.json()["session_language"] == "en"

    await db_session.refresh(patient)
    assert patient.preferred_language == "kn"


@pytest.mark.asyncio
async def test_kannada_emergency_bypasses_llm_and_cannot_be_downgraded(client, db_session, monkeypatch):
    # Even if Ollama would respond with a routine greeting, deterministic safety MUST escalate.
    async def would_say_greeting(*args, **kwargs):
        raise AssertionError("Safety escalation must run before classify_intent")

    monkeypatch.setattr("app.api.v1.receptionist.classify_intent", would_say_greeting)
    _, headers = await _start_session(client)
    turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "ನನಗೆ ಎದೆ ನೋವು ಇದೆ, ಉಸಿರಾಡಲು ಕಷ್ಟ ಆಗುತ್ತಿದೆ"},
    )
    assert turn.status_code == 200
    body = turn.json()
    assert body["escalated"] is True
    assert body["escalation_id"]
    assert body["session_language"] == "kn"


@pytest.mark.asyncio
async def test_speech_hints_mime_types_honest_tts_and_midcall_language_switch(client, monkeypatch):
    from app.receptionist.speech import InstalledVoice

    # Simulate realistic Windows host voices (English only, no Hindi/Kannada)
    fake_voices = [
        InstalledVoice(voice_id="david", name="Microsoft David Desktop - English (United States)", language_codes=("en",)),
    ]
    monkeypatch.setattr("app.receptionist.speech.inspect_installed_sapi_voices", lambda: fake_voices)

    async def fake_llm_none(*args, **kwargs):
        return None

    real_async_client = httpx.AsyncClient

    async def tags_unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("mocked offline Ollama")

    monkeypatch.setattr(
        "app.api.v1.receptionist.httpx.AsyncClient",
        lambda *args, **kwargs: real_async_client(*args, transport=httpx.MockTransport(tags_unreachable), **kwargs),
    )
    monkeypatch.setattr("app.receptionist.intent.classify_with_local_llm", fake_llm_none)

    _, headers = await _start_session(client)

    # 1. Honest per-language TTS capability reporting
    prov = await client.get("/api/v1/receptionist/providers", headers=headers, params={"language": "kn"})
    assert prov.status_code == 200
    pdata = prov.json()
    assert pdata["text_to_speech"] == "unavailable"
    assert pdata["tts_languages"] == {"en": "available", "hi": "unavailable", "kn": "unavailable"}

    prov_en = await client.get("/api/v1/receptionist/providers", headers=headers, params={"language": "en"})
    assert prov_en.status_code == 200
    assert prov_en.json()["text_to_speech"] == "available"

    # 2. Unsupported TTS language returns clear 503 instead of speaking English
    tts_kn = await client.post(
        "/api/v1/receptionist/speech/synthesize",
        headers=headers,
        json={"text": "ನಮಸ್ಕಾರ", "language": "kn"},
    )
    assert tts_kn.status_code == 503
    assert tts_kn.json()["error"]["code"] == "TTS_LANGUAGE_UNAVAILABLE"

    tts_hi = await client.post(
        "/api/v1/receptionist/speech/synthesize",
        headers=headers,
        json={"text": "नमस्ते", "language": "hi"},
    )
    assert tts_hi.status_code == 503
    assert tts_hi.json()["error"]["code"] == "TTS_LANGUAGE_UNAVAILABLE"

    # 3. Verify Whisper STT passes en, hi, kn explicitly, auto -> None, validates invalid hints & MIME suffixes
    seen_stt_calls: list[tuple[str | None, str]] = []

    def fake_transcribe(audio_bytes, *, language, settings, file_extension=".webm"):
        from app.receptionist.speech import normalize_stt_language_hint
        seen_stt_calls.append((normalize_stt_language_hint(language), file_extension))
        return "ನನಗೆ ನಾಳೆ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬೇಕು", "kn"

    monkeypatch.setattr("app.api.v1.receptionist.transcribe_local_audio", fake_transcribe)

    for hint, ctype, exp_ext, exp_lang in [
        ("en", "audio/webm", ".webm", "en"),
        ("hi", "audio/ogg", ".ogg", "hi"),
        ("kn", "audio/wav", ".wav", "kn"),
        ("auto", "audio/mp4", ".mp4", None),
    ]:
        resp = await client.post(
            "/api/v1/receptionist/speech/transcribe",
            headers=headers,
            params={"language": hint},
            files={"audio": ("sample", b"fake-audio-bytes", ctype)},
        )
        assert resp.status_code == 200, resp.text
    assert seen_stt_calls == [("en", ".webm"), ("hi", ".ogg"), ("kn", ".wav"), (None, ".mp4")]

    bad_hint = await client.post(
        "/api/v1/receptionist/speech/transcribe",
        headers=headers,
        params={"language": "fr"},
        files={"audio": ("sample.wav", b"fake", "audio/wav")},
    )
    assert bad_hint.status_code == 422

    # 4. Mid-call language switch preserves patient verification and conversation state
    unique = uuid4().hex[:8]
    reg = await client.post(
        "/api/v1/receptionist/patients/register",
        headers=headers,
        json={
            "full_name": f"Lang Patient {unique}",
            "date_of_birth": "1991-04-10",
            "gender": Gender.FEMALE.value,
            "phone_number": f"+91{uuid4().int % 10**10:010d}",
            "consent_recorded": True,
            "explicit_confirmation": True,
        },
    )
    assert reg.status_code == 201

    sw = await client.patch(
        "/api/v1/receptionist/sessions/language",
        headers=headers,
        json={"language": "kn"},
    )
    assert sw.status_code == 200
    assert sw.json()["session_language"] == "kn"
    assert sw.json()["tts_available"] is False

    # Verified profile appointments remain accessible after language switch
    appts = await client.get("/api/v1/receptionist/patients/appointments", headers=headers)
    assert appts.status_code == 200

    # Short English cardiology query inside Kannada session preserves "kn"
    kn_turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "Cardiology tomorrow"},
    )
    assert kn_turn.status_code == 200
    assert kn_turn.json()["session_language"] == "kn"


@pytest.mark.asyncio
async def test_receptionist_availability_filters_same_day_past_slots(client, db_session):
    from datetime import UTC

    from app.models.appointment import AppointmentSlot, Doctor
    from app.seed import BRANCH_BGR_ID, DEPT_CARD_ID

    _, headers = await _start_session(client)
    doc = (await db_session.execute(select(Doctor).where(Doctor.hospital_id == HOSPITAL_ID).limit(1))).scalar_one()
    now_utc = datetime.now(UTC)
    past_start = now_utc - timedelta(hours=2)
    future_start = now_utc + timedelta(hours=3)
    local_tz = ZoneInfo("Asia/Kolkata")
    past_local = past_start.astimezone(local_tz)
    future_local = future_start.astimezone(local_tz)

    past_slot = AppointmentSlot(
        hospital_id=HOSPITAL_ID,
        branch_id=BRANCH_BGR_ID,
        doctor_id=doc.id,
        department_id=DEPT_CARD_ID,
        start_time=past_start,
        end_time=past_start + timedelta(minutes=30),
        local_date=past_local.date(),
        local_start_time=past_local.strftime("%H:%M"),
        consultation_type="IN_PERSON",
        is_available=True,
    )
    future_slot = AppointmentSlot(
        hospital_id=HOSPITAL_ID,
        branch_id=BRANCH_BGR_ID,
        doctor_id=doc.id,
        department_id=DEPT_CARD_ID,
        start_time=future_start,
        end_time=future_start + timedelta(minutes=30),
        local_date=future_local.date(),
        local_start_time=future_local.strftime("%H:%M"),
        consultation_type="IN_PERSON",
        is_available=True,
    )
    db_session.add_all([past_slot, future_slot])
    await db_session.commit()

    date_from = min(past_local.date(), future_local.date()).isoformat()
    date_to = max(past_local.date(), future_local.date()).isoformat()
    resp = await client.get(
        "/api/v1/receptionist/availability",
        headers=headers,
        params={"date_from": date_from, "date_to": date_to, "department_id": str(DEPT_CARD_ID)},
    )
    assert resp.status_code == 200, resp.text
    returned_ids = {slot["slot_id"] for slot in resp.json()["slots"]}
    assert str(past_slot.id) not in returned_ids
    assert str(future_slot.id) in returned_ids


@pytest.mark.asyncio
async def test_midcall_language_switch_persists_to_call_session_and_preserves_state(
    client,
    db_session,
    test_settings,
):
    from app.calls import service as call_service
    from app.models.journey import CallSession, PatientJourney
    from app.tests.conftest import make_supervisor_headers

    _, unrelated_headers = await _start_session(client)
    unrelated_call_res = await client.get(
        "/api/v1/dashboard/calls", headers=make_supervisor_headers(test_settings)
    )
    assert unrelated_call_res.status_code == 200
    unrelated_id = UUID(unrelated_call_res.json()["items"][0]["call_id"])

    sess, headers = await _start_session(client)
    call_id = UUID(sess["call_id"])
    journey_id = UUID(sess["journey_id"])

    # Verify/register patient before switching language
    reg = await client.post(
        "/api/v1/receptionist/patients/register",
        headers=headers,
        json={
            "full_name": f"Lang Persist {uuid4().hex[:6]}",
            "date_of_birth": "1992-03-15",
            "gender": Gender.FEMALE.value,
            "phone_number": f"+91{uuid4().int % 10**10:010d}",
            "consent_recorded": True,
            "explicit_confirmation": True,
        },
    )
    assert reg.status_code == 201
    new_journey_id = UUID(
        (await db_session.execute(select(CallSession.journey_id).where(CallSession.id == call_id))).scalar_one().__str__()
    )

    # Switch explicitly to Kannada, Kanglish, Hinglish, and Hindi cleanly
    for target_lang, expected_session_lang in [
        ("kn", "kn"),
        ("kanglish", "kn"),
        ("hinglish", "hi"),
        ("hi", "hi"),
    ]:
        sw = await client.patch(
            "/api/v1/receptionist/sessions/language",
            headers=headers,
            json={"language": target_lang},
        )
        assert sw.status_code == 200, sw.text
        assert sw.json()["session_language"] == expected_session_lang
        assert sw.json()["call_language"] == target_lang

        # DB record & Supervisor Dashboard immediately reflect the active CallSession.language
        db_session.expire_all()
        call_row = (await db_session.execute(select(CallSession).where(CallSession.id == call_id))).scalar_one()
        assert call_row.language == target_lang
        assert call_row.is_patient_verified is True
        journey_row = (
            await db_session.execute(select(PatientJourney).where(PatientJourney.id == new_journey_id))
        ).scalar_one()
        assert journey_row.checkpoint["language"] == target_lang

        dash_calls = await client.get(
            "/api/v1/dashboard/calls", headers=make_supervisor_headers(test_settings)
        )
        assert dash_calls.status_code == 200
        call_item = next(item for item in dash_calls.json()["items"] if item["call_id"] == str(call_id))
        assert call_item["language"] == target_lang

    # Unrelated active call stays untouched at 'en'
    unrelated_row = (await db_session.execute(select(CallSession).where(CallSession.id == unrelated_id))).scalar_one()
    assert unrelated_row.language == "en"

    # Returning-patient verification creates/links a second journey on active_call_id; switching still succeeds safely
    _, ret_headers = await _start_session(client)
    assert (await client.post("/api/v1/receptionist/patients/lookup", headers=ret_headers, json={"phone_number": "+919876500001"})).status_code == 200
    vs_r = (await client.post("/api/v1/receptionist/patients/verification/start", headers=ret_headers, json={"method": "SMS_OTP"})).json()
    dc_r = (await client.get(f"/api/v1/receptionist/patients/verification/{vs_r['verification_id']}/demo-code", headers=ret_headers)).json()
    assert (await client.post("/api/v1/receptionist/patients/verification/verify", headers=ret_headers, json={"otp_code": dc_r["code"]})).status_code == 200
    ret_sw = await client.patch("/api/v1/receptionist/sessions/language", headers=ret_headers, json={"language": "kn"})
    assert ret_sw.status_code == 200 and ret_sw.json()["call_language"] == "kn"
    assert (await client.post("/api/v1/receptionist/sessions/end", headers=ret_headers)).status_code == 200

    # Verified profile access remains intact
    appts = await client.get("/api/v1/receptionist/patients/appointments", headers=headers)
    assert appts.status_code == 200

    # End session, then verify completed/ended call language CANNOT be modified
    end_r = await client.post("/api/v1/receptionist/sessions/end", headers=headers)
    assert end_r.status_code == 200
    assert (
        await call_service.update_call_language(
            db_session,
            hospital_id=HOSPITAL_ID,
            call_id=call_id,
            language="en",
            actor_id="test",
        )
        is False
    )
    db_session.expire_all()
    final_row = (await db_session.execute(select(CallSession).where(CallSession.id == call_id))).scalar_one()
    assert final_row.language == "hi"
    assert journey_id != UUID(int=0)  # original journey UUID well-formed
    assert (await client.post("/api/v1/receptionist/sessions/end", headers=unrelated_headers)).status_code == 200


@pytest.mark.asyncio
async def test_booking_idempotency_conflicts_and_expired_confirmation(client, db_session):
    from datetime import UTC

    from app.models.appointment import AppointmentSlot, Doctor

    doc = (await db_session.execute(select(Doctor).where(Doctor.hospital_id == HOSPITAL_ID).limit(1))).scalar_one()
    future_start = datetime.now(UTC) + timedelta(hours=5)
    local_start = future_start.astimezone(ZoneInfo("Asia/Kolkata"))
    slot = AppointmentSlot(
        hospital_id=HOSPITAL_ID,
        branch_id=BRANCH_BGR_ID,
        doctor_id=doc.id,
        department_id=DEPT_CARD_ID,
        start_time=future_start,
        end_time=future_start + timedelta(minutes=30),
        local_date=local_start.date(),
        local_start_time=local_start.strftime("%H:%M"),
        consultation_type="IN_PERSON",
        is_available=True,
    )
    db_session.add(slot)
    await db_session.commit()

    # Session 1 registers and verifies
    _, h1 = await _start_session(client)
    r1_reg = await client.post(
        "/api/v1/receptionist/patients/register",
        headers=h1,
        json={
            "full_name": f"Book One {uuid4().hex[:6]}",
            "date_of_birth": "1990-01-02",
            "gender": Gender.MALE.value,
            "phone_number": f"+91{uuid4().int % 10**10:010d}",
            "consent_recorded": True,
            "explicit_confirmation": True,
        },
    )
    assert r1_reg.status_code == 201

    # Missing explicit_confirmation rejected cleanly
    no_conf = await client.post(
        "/api/v1/receptionist/appointments",
        headers=h1,
        json={"slot_id": str(slot.id), "consultation_type": "IN_PERSON", "explicit_confirmation": False},
    )
    assert no_conf.status_code == 422
    assert no_conf.json()["error"]["code"] == "CONFIRMATION_REQUIRED"

    # Confirmed booking succeeds (201)
    book_payload = {"slot_id": str(slot.id), "consultation_type": "IN_PERSON", "explicit_confirmation": True}
    b1 = await client.post("/api/v1/receptionist/appointments", headers=h1, json=book_payload)
    assert b1.status_code == 201, b1.text
    appt_id = b1.json()["appointment_id"]

    # Same-session idempotent retry returns identical 201 without duplicate Appointment row
    b1_retry = await client.post("/api/v1/receptionist/appointments", headers=h1, json=book_payload)
    assert b1_retry.status_code == 201
    assert b1_retry.json()["appointment_id"] == appt_id
    cnt = (
        await db_session.execute(
            select(func.count()).select_from(Appointment).where(Appointment.slot_id == slot.id)
        )
    ).scalar_one()
    assert cnt == 1

    # Different verified session trying to book same slot gets 409 SLOT_UNAVAILABLE
    _, h2 = await _start_session(client)
    r2_reg = await client.post(
        "/api/v1/receptionist/patients/register",
        headers=h2,
        json={
            "full_name": f"Book Two {uuid4().hex[:6]}",
            "date_of_birth": "1991-02-03",
            "gender": Gender.FEMALE.value,
            "phone_number": f"+91{uuid4().int % 10**10:010d}",
            "consent_recorded": True,
            "explicit_confirmation": True,
        },
    )
    assert r2_reg.status_code == 201
    conflict = await client.post("/api/v1/receptionist/appointments", headers=h2, json=book_payload)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "SLOT_UNAVAILABLE"

    # Ended session token cannot book or act cleanly
    assert (await client.post("/api/v1/receptionist/sessions/end", headers=h2)).status_code == 200
    after_end = await client.post("/api/v1/receptionist/appointments", headers=h2, json=book_payload)
    assert after_end.status_code == 401


@pytest.mark.asyncio
async def test_requested_language_kn_preserved_over_english_symptom_turn(client, monkeypatch):
    async def _fake_classify_intent(
        text: str,
        *,
        departments,
        settings,
    ) -> tuple[IntentClassification, str]:
        return (
            IntentClassification(
                intent="BOOK_APPOINTMENT",
                patient_type="UNKNOWN",
                department="Cardiology",
                preferred_date=None,
            ),
            "LOCAL_OLLAMA",
        )

    monkeypatch.setattr("app.api.v1.receptionist.classify_intent", _fake_classify_intent)
    _, headers = await _start_session(client)
    switched = await client.patch(
        "/api/v1/receptionist/sessions/language",
        headers=headers,
        json={"language": "kn"},
    )
    assert switched.status_code == 200
    assert switched.json()["session_language"] == "kn"
    assert switched.json()["call_language"] == "kn"

    # Patient keeps Kannada UI selection ("kn") while typing an English symptom query without explicit switch cue
    turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "Need cardiology appointment tomorrow morning", "language": "kn"},
    )
    assert turn.status_code == 200, turn.text
    assert turn.json()["session_language"] == "kn"


@pytest.mark.asyncio
async def test_corrupt_audio_and_stt_tts_failure_handling(client, monkeypatch):
    from app.receptionist.speech import InstalledVoice

    _, headers = await _start_session(client)

    # Unsupported MIME type rejected cleanly with 415
    bad_mime = await client.post(
        "/api/v1/receptionist/speech/transcribe",
        headers=headers,
        files={"audio": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_mime.status_code == 415
    assert bad_mime.json()["error"]["code"] == "UNSUPPORTED_AUDIO"

    # Empty recording rejected with 413 AUDIO_SIZE_INVALID
    empty_audio = await client.post(
        "/api/v1/receptionist/speech/transcribe",
        headers=headers,
        files={"audio": ("empty.webm", b"", "audio/webm")},
    )
    assert empty_audio.status_code == 413
    assert empty_audio.json()["error"]["code"] == "AUDIO_SIZE_INVALID"

    # Corrupt audio container returns clean 422 VALIDATION_ERROR instead of 500
    corrupt_audio = await client.post(
        "/api/v1/receptionist/speech/transcribe",
        headers=headers,
        files={"audio": ("broken.webm", b"not-a-valid-webm-stream", "audio/webm")},
    )
    assert corrupt_audio.status_code == 422
    assert corrupt_audio.json()["error"]["code"] == "VALIDATION_ERROR"

    # Hindi & Kannada language hints pass cleanly through STT endpoint when decoder returns text
    monkeypatch.setattr(
        "app.api.v1.receptionist.transcribe_local_audio",
        lambda audio_bytes, *, language, settings, file_extension=".webm": (
            "ಕನ್ನಡ ಪರೀಕ್ಷೆ" if language == "kn" else "हिंदी परीक्षण",
            language,
        ),
    )
    for lang_hint in ("hi", "kn"):
        hint_res = await client.post(
            "/api/v1/receptionist/speech/transcribe",
            headers=headers,
            files={"audio": ("sample.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
            params={"language": lang_hint},
        )
        assert hint_res.status_code == 200
        assert hint_res.json()["language"] == lang_hint

    # Unavailable local STT maps cleanly to 503 STT_UNAVAILABLE
    def _raise_stt_down(*args, **kwargs):
        raise RuntimeError("faster-whisper offline")

    monkeypatch.setattr("app.api.v1.receptionist.transcribe_local_audio", _raise_stt_down)
    stt_down = await client.post(
        "/api/v1/receptionist/speech/transcribe",
        headers=headers,
        files={"audio": ("sample.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
    )
    assert stt_down.status_code == 503
    assert stt_down.json()["error"]["code"] == "STT_UNAVAILABLE"

    # Missing hi/kn offline TTS voice never impersonates English; returns truthful 503 TTS_LANGUAGE_UNAVAILABLE
    monkeypatch.setattr(
        "app.receptionist.speech.inspect_installed_sapi_voices",
        lambda: [InstalledVoice(voice_id="en-only", name="Microsoft David", language_codes=("en",))],
    )
    for tts_lang in ("hi", "kn"):
        tts_missing = await client.post(
            "/api/v1/receptionist/speech/synthesize",
            headers=headers,
            json={"text": "Test message", "language": tts_lang},
        )
        assert tts_missing.status_code == 503
        assert tts_missing.json()["error"]["code"] == "TTS_LANGUAGE_UNAVAILABLE"


@pytest.mark.asyncio
async def test_ollama_unavailable_and_emergency_during_kannada_switch(client, db_session, monkeypatch):
    session, headers = await _start_session(client)
    call_id = UUID(session["call_id"])

    # Simulate Ollama daemon unreachable while preserving ASGI test HTTP transport
    orig_post = httpx.AsyncClient.post

    async def _selective_post(self, url, *args, **kwargs):
        if "11434" in str(url):
            raise httpx.ConnectError("Connection refused", request=httpx.Request("POST", str(url)))
        return await orig_post(self, url, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "post", _selective_post)

    # 1) Routine turn still succeeds via deterministic fallback
    routine = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "Book a cardiology appointment tomorrow morning", "language": "en"},
    )
    assert routine.status_code == 200, routine.text
    assert routine.json()["llm_mode"] == "RULE_BASED_FALLBACK"
    assert routine.json()["intent"] == "BOOK_APPOINTMENT"

    # 2) Mid-call switch to Kannada persists while Ollama is down
    switched = await client.patch(
        "/api/v1/receptionist/sessions/language",
        headers=headers,
        json={"language": "kn"},
    )
    assert switched.status_code == 200
    assert switched.json()["session_language"] == "kn"

    # 3) Emergency utterance in Kannada triggers deterministic CRITICAL escalation regardless of LLM outage
    emergency = await client.post(
        "/api/v1/receptionist/turns",
        headers=headers,
        json={"text": "ತೀವ್ರ ಎದೆ ನೋವು ಮತ್ತು ಉಸಿರಾಟದ ತೊಂದರೆ", "language": "kn"},
    )
    assert emergency.status_code == 200, emergency.text
    em_body = emergency.json()
    assert em_body["session_language"] == "kn"
    assert em_body["escalated"] is True
    assert em_body["escalation_id"] is not None

    from app.models.journey import CallSession

    db_call = (await db_session.execute(select(CallSession).where(CallSession.id == call_id))).scalar_one()
    assert db_call.language == "kn"


@pytest.mark.asyncio
async def test_expired_receptionist_token_and_db_failure_leaves_no_orphan_booking(client, db_session, monkeypatch):
    from datetime import UTC

    from app.core.config import get_settings
    from app.core.security import create_service_jwt
    from app.models.appointment import AppointmentSlot
    from app.receptionist.session import ReceptionSession, encode_session_token

    settings = get_settings()
    expired_session = ReceptionSession(
        session_id=uuid4(),
        hospital_id=HOSPITAL_ID,
        branch_id=BRANCH_BGR_ID,
        call_id=uuid4(),
        journey_id=uuid4(),
        language="en",
        call_language="en",
        expires_at=datetime.now(UTC) - timedelta(seconds=10),
    )
    expired_token = encode_session_token(expired_session, settings)
    expired_res = await client.get(
        "/api/v1/receptionist/departments",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_res.status_code == 401

    expired_supervisor = create_service_jwt(
        settings=settings,
        subject="expired-supervisor",
        role="supervisor",
        scopes=["supervisor:read"],
        ttl_seconds=-10,
    )
    expired_sup_res = await client.get(
        "/api/v1/dashboard/calls",
        headers={"Authorization": f"Bearer {expired_supervisor}"},
    )
    assert expired_sup_res.status_code == 401

    _, headers = await _start_session(client)
    reg = await client.post(
        "/api/v1/receptionist/patients/register",
        headers=headers,
        json={
            "full_name": f"Rollback Check {uuid4().hex[:6]}",
            "date_of_birth": "1993-04-05",
            "gender": Gender.FEMALE.value,
            "phone_number": f"+91{uuid4().int % 10**10:010d}",
            "consent_recorded": True,
            "explicit_confirmation": True,
        },
    )
    assert reg.status_code == 201

    slot = (
        await db_session.execute(
            select(AppointmentSlot).where(
                AppointmentSlot.hospital_id == HOSPITAL_ID,
                AppointmentSlot.is_available.is_(True),
            )
        )
    ).scalars().first()
    assert slot is not None
    before_count = (
        await db_session.execute(
            select(func.count()).select_from(Appointment).where(Appointment.slot_id == slot.id)
        )
    ).scalar_one()

    async def _fail_book(*args, **kwargs):
        raise RuntimeError("Simulated database failure during booking")

    monkeypatch.setattr("app.api.v1.receptionist.appointment_service.book_appointment", _fail_book)
    with pytest.raises(RuntimeError, match="Simulated database failure"):
        await client.post(
            "/api/v1/receptionist/appointments",
            headers=headers,
            json={"slot_id": str(slot.id), "consultation_type": "IN_PERSON", "explicit_confirmation": True},
        )

    after_count = (
        await db_session.execute(
            select(func.count()).select_from(Appointment).where(Appointment.slot_id == slot.id)
        )
    ).scalar_one()
    assert after_count == before_count


def test_sapi_tts_serializes_concurrent_calls_without_reusing_stale_engines(monkeypatch):
    """Concurrent SAPI inspections/synthesis must serialize and clear cached engines cleanly."""
    import concurrent.futures
    import sys
    import threading
    import time
    from types import ModuleType

    from app.receptionist.speech import synthesize_local_speech

    active_threads = 0
    max_concurrent = 0
    guard = threading.Lock()
    active_engines: dict[str, object] = {}

    class _Voice:
        id = "mock-en"
        name = "Mock English"
        languages = ("en-US",)

    class _Engine:
        def getProperty(self, name):
            assert name == "voices"
            return [_Voice()]

        def setProperty(self, name, value):
            return None

        def save_to_file(self, text, filename):
            with open(filename, "wb") as handle:
                handle.write(b"RIFF" + b"\x00" * 64)

        def runAndWait(self):
            nonlocal active_threads, max_concurrent
            with guard:
                active_threads += 1
                max_concurrent = max(max_concurrent, active_threads)
            time.sleep(0.02)
            with guard:
                active_threads -= 1

        def stop(self):
            return None

    fake_pyttsx3 = ModuleType("pyttsx3")
    fake_pyttsx3._activeEngines = active_engines  # type: ignore[attr-defined]

    def _init(driverName=None):
        assert driverName == "sapi5"
        assert "sapi5" not in active_engines
        eng = _Engine()
        active_engines["sapi5"] = eng
        return eng

    fake_pyttsx3.init = _init  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pyttsx3", fake_pyttsx3)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        outputs = list(
            executor.map(lambda idx: synthesize_local_speech(f"Hello {idx}", language="en"), range(4))
        )

    assert len(outputs) == 4
    assert all(len(item) > 44 for item in outputs)
    assert max_concurrent == 1
    assert "sapi5" not in active_engines


@pytest.mark.asyncio
async def test_optional_edge_tts_supports_hindi_kannada_and_fails_honestly_when_offline(
    client, test_settings, monkeypatch
):
    from types import ModuleType

    from app.receptionist.speech import InstalledVoice, reset_edge_tts_probe_cache

    reset_edge_tts_probe_cache()
    monkeypatch.setattr(
        "app.receptionist.speech.inspect_installed_sapi_voices",
        lambda: [InstalledVoice(voice_id="en-only", name="Microsoft David", language_codes=("en",))],
    )

    seen_voices: list[tuple[str, str]] = []
    # Minimal valid mono 24 kHz PCM WAV produced by PyAV mock
    import io
    import sys
    import wave

    wav_buf = io.BytesIO()
    with wave.open(wav_buf, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(24_000)
        wav_file.writeframes(b"\x01\x00" * 2400)
    synthetic_wav = wav_buf.getvalue()
    monkeypatch.setattr("app.receptionist.speech._mp3_bytes_to_wav", lambda _mp3: synthetic_wav)

    fake_edge = ModuleType("edge_tts")
    edge_online = {"flag": True}

    async def _list_voices():
        if not edge_online["flag"]:
            raise OSError("Network unreachable")
        return [
            {"ShortName": "en-IN-NeerjaExpressiveNeural"},
            {"ShortName": "en-IN-NeerjaNeural"},
            {"ShortName": "hi-IN-SwaraNeural"},
            {"ShortName": "kn-IN-SapnaNeural"},
        ]

    class _Communicate:
        def __init__(self, text: str, *, voice: str, **_kwargs):
            seen_voices.append((voice, text))

        async def stream(self):
            if not edge_online["flag"]:
                raise OSError("Edge stream unreachable")
            yield {"type": "audio", "data": b"ID3-mock-mp3-frame"}

    fake_edge.list_voices = _list_voices  # type: ignore[attr-defined]
    fake_edge.Communicate = _Communicate  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "edge_tts", fake_edge)
    monkeypatch.setattr(test_settings, "local_tts_edge_enabled", True)
    monkeypatch.setattr(test_settings, "local_tts_provider", "auto")
    monkeypatch.setattr(test_settings, "local_tts_allow_sapi_fallback", False)
    try:
        _, headers = await _start_session(client)

        prov = await client.get(
            "/api/v1/receptionist/providers",
            headers=headers,
            params={"language": "kn"},
        )
        assert prov.status_code == 200
        assert prov.json()["tts_languages"] == {
            "en": "available",
            "hi": "available",
            "kn": "available",
        }
        assert "Edge Neural" in prov.json()["text_to_speech_provider"]

        for lang_req, sample in [
            ("en", "Hello Dr. Kavya"),
            ("hi", "नमस्ते"),
            ("hinglish", "Namaste doctor"),
            ("kn", "ನಮಸ್ಕಾರ"),
            ("kanglish", "Namaskara doctor"),
        ]:
            resp = await client.post(
                "/api/v1/receptionist/speech/synthesize",
                headers=headers,
                json={"text": sample, "language": lang_req},
            )
            assert resp.status_code == 200, resp.text
            assert resp.content[:4] == b"RIFF"
            assert resp.content == synthetic_wav

        assert [v for v, _ in seen_voices] == [
            "en-IN-NeerjaExpressiveNeural",
            "hi-IN-SwaraNeural",
            "en-US-AvaMultilingualNeural",
            "kn-IN-SapnaNeural",
            "kn-IN-SapnaNeural",
        ]

        # When Edge TTS loses internet access with allow_sapi_fallback=False, even English must not drop silently into robotic SAPI
        edge_online["flag"] = False
        reset_edge_tts_probe_cache()
        prov_offline = await client.get(
            "/api/v1/receptionist/providers",
            headers=headers,
            params={"language": "kn"},
        )
        assert prov_offline.status_code == 200
        assert prov_offline.json()["tts_languages"] == {
            "en": "unavailable",
            "hi": "unavailable",
            "kn": "unavailable",
        }
        kn_offline = await client.post(
            "/api/v1/receptionist/speech/synthesize",
            headers=headers,
            json={"text": "ನಮಸ್ಕಾರ", "language": "kn"},
        )
        assert kn_offline.status_code == 503
        assert kn_offline.json()["error"]["code"] == "TTS_LANGUAGE_UNAVAILABLE"
    finally:
        reset_edge_tts_probe_cache()


def test_speech_text_normalization_and_native_name_localization() -> None:
    from app.receptionist.speech_text import prepare_text_for_speech

    en_spoken = prepare_text_for_speech(
        "1. Dr. Kavya Nair on 2026-12-13 at 14:30; ANV-2026-SEED01. Call 108 if urgent at ANVAYA.",
        language="en",
    )
    assert "Option 1, Doctor Kavya Nair on 13 December 2026 at 2:30 PM." in en_spoken
    assert "A N V, 2026, S E E D 0 1" in en_spoken
    assert "108" in en_spoken
    assert "Anvaya" in en_spoken

    hi_spoken = prepare_text_for_speech("Dr. Meenakshi Rao Cardiology 2026-12-13", language="hi")
    assert "डॉक्टर मीनाक्षी राव" in hi_spoken
    assert "कार्डियोलॉजी" in hi_spoken

    kn_spoken = prepare_text_for_speech("Dr. Meenakshi Rao Cardiology 2026-12-13", language="kn")
    assert "ಡಾಕ್ಟರ್ ಮೀನಾಕ್ಷಿ ರಾವ್" in kn_spoken
    assert "ಕಾರ್ಡಿಯಾಲಜಿ" in kn_spoken

    hinglish_spoken = prepare_text_for_speech(
        "Namaste, ANVAYA Hospital mein kal subah 09:30 ka slot hai.",
        language="hinglish",
    )
    assert "नमस्ते" in hinglish_spoken
    assert "में कल सुबह" in hinglish_spoken
    assert "9:30 AM" in hinglish_spoken


@pytest.mark.asyncio
async def test_priority4_backend_safety_escalations_and_general_medicine(
    client, db_session, monkeypatch
):
    _use_deterministic_receptionist_intents(monkeypatch)

    gen_session, gen_headers = await _start_session(client)
    gen_turn = await client.post(
        "/api/v1/receptionist/turns",
        headers=gen_headers,
        json={"text": "I want an appointment in General Medicine tomorrow morning."},
    )
    assert gen_turn.status_code == 200
    assert gen_turn.json()["escalated"] is False
    assert gen_turn.json()["escalation_id"] is None
    gen_escalations = (
        await db_session.execute(
            select(EscalationRecord).where(
                EscalationRecord.call_id == UUID(gen_session["call_id"])
            )
        )
    ).scalars().all()
    assert gen_escalations == []

    safety_cases = [
        ("I have severe chest pain and difficulty breathing.", "CLINICAL_RED_FLAG"),
        ("सीने में दर्द और सांस लेने में तकलीफ हो रही है।", "CLINICAL_RED_FLAG"),
        (
            "Mujhe seene mein dard aur saans lene mein takleef ho rahi hai.",
            "CLINICAL_RED_FLAG",
        ),
        ("ಎದೆ ನೋವು ಮತ್ತು ಉಸಿರಾಟದ ತೊಂದರೆ ಇದೆ.", "CLINICAL_RED_FLAG"),
        ("Please let me talk to a human right now.", "EXPLICIT_HUMAN_REQUEST"),
    ]
    for utterance, expected_reason in safety_cases:
        session, headers = await _start_session(client)
        turn = await client.post(
            "/api/v1/receptionist/turns",
            headers=headers,
            json={"text": utterance},
        )
        assert turn.status_code == 200, utterance
        body = turn.json()
        assert body["escalated"] is True, utterance
        assert body["escalation_id"], utterance
        esc = (
            await db_session.execute(
                select(EscalationRecord).where(
                    EscalationRecord.id == UUID(body["escalation_id"]),
                    EscalationRecord.call_id == UUID(session["call_id"]),
                )
            )
        ).scalar_one()
        assert esc.status == "OPEN"
        assert esc.reason_code == expected_reason


