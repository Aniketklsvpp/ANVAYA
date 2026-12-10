"""Transport-level integration tests for the 3 official demos and failure modes.

NOTE: These tests exercise `OpenAPIBackendAdapter` + generated OpenAPI models
against an in-process `httpx2.MockTransport` because the live PostgreSQL-backed
FastAPI server (127.0.0.1:8000) is not running in this environment.
"""

import asyncio
import json
from uuid import UUID

import httpx2
from anvaya_voice.backend.interface import SlotAvailabilityQuery
from anvaya_voice.backend.openapi_adapter import OpenAPIBackendAdapter
from anvaya_voice.config import BackendConfig

HOSPITAL_ID = "11111111-1111-1111-1111-111111111111"
BRANCH_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
CALL_ID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
JOURNEY_ID = "44444444-4444-4444-4444-444444444444"
PATIENT_ID = "77777777-7777-4444-4444-777777777777"
SLOT_ID = "88888888-8888-8888-8888-888888888888"
APPT_ID = "99999999-9999-9999-9999-999999999999"
VERIF_ID = "55555555-5555-5555-5555-555555555555"
ESC_ID = "66666666-6666-6666-6666-666666666666"
NOTIF_ID = "12121212-1212-1212-1212-121212121212"

TEST_SECRET = "test-only-ephemeral-secret-at-least-32-bytes"


def _make_adapter(handler) -> OpenAPIBackendAdapter:
    async_client = httpx2.AsyncClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx2.MockTransport(handler),
    )
    return OpenAPIBackendAdapter(
        BackendConfig(
            mode="live",
            base_url="http://127.0.0.1:8000/api/v1",
            service_jwt_secret=TEST_SECRET,
        ),
        async_httpx_client=async_client,
    )


def _json_response(status: int, payload: dict) -> httpx2.Response:
    return httpx2.Response(
        status_code=status,
        headers={"Content-Type": "application/json"},
        content=json.dumps(payload).encode("utf-8"),
    )


def test_demo_1_new_patient_registration_and_booking() -> None:
    seen_paths: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen_paths.append(f"{request.method} {request.url.path}")
        path = request.url.path
        if path.endswith("/hospitals/resolve"):
            return _json_response(
                200,
                {
                    "hospital_id": HOSPITAL_ID,
                    "hospital_name": "Anvaya Multispecialty Hospital",
                    "hospital_code": "anvaya-blr",
                    "branch": {
                        "branch_id": BRANCH_ID,
                        "hospital_id": HOSPITAL_ID,
                        "name": "Bannerghatta Road Campus",
                        "code": "BLR-BGR",
                        "address": "154 Bannerghatta Main Rd",
                        "phone": "+918040001100",
                        "timezone": "Asia/Kolkata",
                        "supported_languages": ["en", "hi"],
                        "is_active": True,
                    },
                    "default_timezone": "Asia/Kolkata",
                    "supported_languages": ["en", "hi"],
                    "emergency_number": "108",
                },
            )
        if path.endswith("/calls"):
            return _json_response(
                201,
                {
                    "call_id": CALL_ID,
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": BRANCH_ID,
                    "external_call_sid": "lk-room-1",
                    "status": "ACTIVE",
                    "journey_id": JOURNEY_ID,
                    "journey_state": "CALL_STARTED",
                    "is_patient_verified": False,
                    "language": "en",
                    "started_at": "2026-12-01T09:00:00Z",
                },
            )
        if path.endswith("/safety/evaluate"):
            return _json_response(
                200,
                {
                    "evaluation_id": "22222222-2222-2222-2222-222222222222",
                    "risk_level": "NONE",
                    "requires_escalation": False,
                    "recommended_action": "CONTINUE",
                    "triggered_rules": [],
                    "safe_response_guidance": "",
                    "evaluated_by": "DETERMINISTIC_RULES_ENGINE",
                },
            )
        if path.endswith("/patients/lookup"):
            return _json_response(200, {"match_found": False, "available_methods": []})
        if path.endswith("/patients"):
            return _json_response(
                201,
                {
                    "patient": {
                        "patient_id": PATIENT_ID,
                        "hospital_id": HOSPITAL_ID,
                        "mrn": "MRN-2026-00914",
                        "full_name": "Aarav Sharma",
                        "date_of_birth": "1990-05-14",
                        "gender": "MALE",
                        "phone_number": "+919876543210",
                        "preferred_language": "en",
                    },
                    "journey_id": JOURNEY_ID,
                    "journey_state": "VERIFIED",
                    "verification_token": "vt_demo_1",
                },
            )
        if path.endswith("/departments"):
            return _json_response(
                200,
                {
                    "hospital_id": HOSPITAL_ID,
                    "departments": [
                        {
                            "department_id": "33333333-3333-3333-3333-333333333333",
                            "hospital_id": HOSPITAL_ID,
                            "name": "Cardiology",
                            "code": "CARD",
                            "is_active": True,
                        }
                    ]
                },
            )
        if path.endswith("/appointments/availability"):
            return _json_response(
                200,
                {
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": BRANCH_ID,
                    "timezone": "Asia/Kolkata",
                    "date_from": "2026-12-01",
                    "date_to": "2026-12-01",
                    "slots": [
                        {
                            "slot_id": SLOT_ID,
                            "doctor_id": "44444444-1111-1111-1111-111111111111",
                            "doctor_name": "Dr. Meenakshi Rao",
                            "department_id": "33333333-3333-3333-3333-333333333333",
                            "department_name": "Cardiology",
                            "branch_id": BRANCH_ID,
                            "start_time": "2026-12-01T10:30:00Z",
                            "end_time": "2026-12-01T10:45:00Z",
                            "consultation_type": "IN_PERSON",
                            "available": True,
                        }
                    ],
                },
            )
        if path.endswith("/appointments"):
            return _json_response(
                201,
                {
                    "appointment_id": APPT_ID,
                    "booking_reference": "ANV-1001",
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": BRANCH_ID,
                    "patient_id": PATIENT_ID,
                    "doctor_id": "44444444-1111-1111-1111-111111111111",
                    "doctor_name": "Dr. Meenakshi Rao",
                    "department_id": "33333333-3333-3333-3333-333333333333",
                    "department_name": "Cardiology",
                    "slot_id": SLOT_ID,
                    "start_time": "2026-12-01T10:30:00Z",
                    "end_time": "2026-12-01T10:45:00Z",
                    "status": "CONFIRMED",
                    "consultation_type": "IN_PERSON",
                    "preparation_required": False,
                    "journey_state": "APPOINTMENT_CONFIRMED",
                },
            )
        if path.endswith("/notifications"):
            return _json_response(
                202,
                {
                    "notification_id": NOTIF_ID,
                    "hospital_id": HOSPITAL_ID,
                    "patient_id": PATIENT_ID,
                    "status": "QUEUED",
                    "channel": "SMS",
                    "template_code": "APPOINTMENT_CONFIRMED",
                    "provider_name": "mock",
                    "created_at": "2026-12-01T09:05:00Z",
                },
            )
        return _json_response(404, {"error": {"code": "NOT_FOUND", "message": path, "request_id": CALL_ID, "timestamp": "2026-12-01T00:00:00Z"}})

    adapter = _make_adapter(handler)

    async def run_flow() -> None:
        assert (await adapter.resolve_hospital_context(did_number="+918040001100")).accepted
        assert (await adapter.start_call(external_call_sid="lk-room-1", dialed_number="+918040001100")).accepted
        assert (await adapter.evaluate_safety(CALL_ID, "I want to book Cardiology")).decision == "ALLOW"
        assert (await adapter.lookup_patient(phone_number="+919876543210")).details["match_found"] is False
        reg = await adapter.register_patient(
            full_name="Aarav Sharma",
            date_of_birth="1990-05-14",
            gender="MALE",
            phone_number="+919876543210",
        )
        assert reg.accepted
        assert (await adapter.discover_departments(query="Cardiology")).accepted
        avail = await adapter.check_availability(SlotAvailabilityQuery(department="Cardiology", preferred_date="2026-12-01"))
        assert avail.accepted and avail.details["slot_count"] == 1
        book = await adapter.submit_confirmed_action(
            "book_appointment",
            {
                "call_id": CALL_ID,
                "journey_id": JOURNEY_ID,
                "patient_id": PATIENT_ID,
                "slot_id": SLOT_ID,
            },
        )
        assert book.accepted and book.status_label == "appointment_confirmed"
        notif = await adapter.send_appointment_notification(patient_id=PATIENT_ID)
        assert notif.accepted

    asyncio.run(run_flow())
    assert len(seen_paths) == 9


def test_demo_2_returning_patient_reschedule_and_prep() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.endswith("/patients/lookup"):
            return _json_response(
                200,
                {
                    "match_found": True,
                    "candidate_ref": "cand_123",
                    "masked_contact_hint": "+91******0001",
                    "available_methods": ["SMS_OTP"],
                },
            )
        if path.endswith("/patients/verification/start"):
            return _json_response(
                200,
                {
                    "verification_id": VERIF_ID,
                    "method": "SMS_OTP",
                    "status": "CHALLENGE_SENT",
                    "masked_destination": "+91******0001",
                    "expires_at": "2026-12-01T09:10:00Z",
                    "attempts_remaining": 3,
                },
            )
        if path.endswith("/patients/verification/verify"):
            return _json_response(
                200,
                {
                    "verified": True,
                    "patient_id": PATIENT_ID,
                    "journey_id": JOURNEY_ID,
                    "journey_state": "VERIFIED",
                    "resumed_existing_journey": True,
                    "verification_token": "vt_demo_2",
                    "expires_at": "2026-12-01T09:30:00Z",
                },
            )
        if request.method == "GET" and path.endswith(f"/patients/{PATIENT_ID}"):
            return _json_response(
                200,
                {
                    "patient_id": PATIENT_ID,
                    "hospital_id": HOSPITAL_ID,
                    "mrn": "SYNTHETIC-MRN-1002",
                    "full_name": "Synthetic Patient",
                    "phone_number": "+910000000002",
                    "preferred_language": "en",
                },
            )
        if path.endswith("/appointments"):
            return _json_response(
                200,
                {
                    "hospital_id": HOSPITAL_ID,
                    "patient_id": PATIENT_ID,
                    "appointments": [
                        {
                            "appointment_id": APPT_ID,
                            "booking_reference": "ANV-1002",
                            "hospital_id": HOSPITAL_ID,
                            "branch_id": BRANCH_ID,
                            "patient_id": PATIENT_ID,
                            "doctor_id": "44444444-1111-1111-1111-111111111111",
                            "doctor_name": "Dr. Meenakshi Rao",
                            "department_id": "33333333-3333-3333-3333-333333333333",
                            "department_name": "Cardiology",
                            "slot_id": SLOT_ID,
                            "start_time": "2026-12-01T10:30:00Z",
                            "end_time": "2026-12-01T10:45:00Z",
                            "status": "CONFIRMED",
                            "consultation_type": "IN_PERSON",
                            "preparation_required": True,
                            "preparation_instructions": "Fast for 10 hours before lipid profile.",
                            "journey_state": "PREPARATION_PENDING",
                        }
                    ]
                },
            )
        if path.endswith("/reschedule"):
            return _json_response(
                200,
                {
                    "appointment_id": APPT_ID,
                    "booking_reference": "ANV-1001",
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": BRANCH_ID,
                    "patient_id": PATIENT_ID,
                    "doctor_id": "44444444-1111-1111-1111-111111111111",
                    "doctor_name": "Dr. Meenakshi Rao",
                    "department_id": "33333333-3333-3333-3333-333333333333",
                    "department_name": "Cardiology",
                    "slot_id": SLOT_ID,
                    "start_time": "2026-12-02T11:00:00Z",
                    "end_time": "2026-12-02T11:15:00Z",
                    "status": "RESCHEDULED",
                    "consultation_type": "IN_PERSON",
                    "preparation_required": True,
                    "preparation_instructions": "Fast for 10 hours before lipid profile.",
                    "journey_state": "APPOINTMENT_CONFIRMED",
                },
            )
        if path.endswith("/transitions"):
            return _json_response(
                200,
                {
                    "journey_id": JOURNEY_ID,
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": BRANCH_ID,
                    "current_state": "PREPARATION_PENDING",
                    "allowed_next_states": ["PREPARATION_COMPLETED", "ESCALATION"],
                    "checkpoint": {},
                    "updated_at": "2026-12-01T09:15:00Z",
                },
            )
        return _json_response(404, {})

    adapter = _make_adapter(handler)
    adapter.hospital_id = UUID(HOSPITAL_ID)
    adapter.branch_id = UUID(BRANCH_ID)
    adapter.call_id = UUID(CALL_ID)

    async def run_flow() -> None:
        assert (await adapter.lookup_patient(phone_number="+919876500001")).details["match_found"] is True
        assert (await adapter.start_verification(candidate_ref="cand_123")).accepted
        assert (await adapter.verify_patient(verification_id=VERIF_ID, otp_code="123456")).accepted
        appts = await adapter.list_verified_appointments()
        assert appts.accepted
        assert appts.details["appointments"][0]["preparation_required"] is True
        assert appts.details["appointments"][0]["booking_reference"] == "ANV-1002"
        assert appts.details["appointments"][0]["doctor_name"] == "Dr. Meenakshi Rao"
        assert appts.details["appointments"][0]["department_name"] == "Cardiology"
        assert appts.details["appointments"][0]["start_time"] == "2026-12-01T10:30:00+00:00"
        resched = await adapter.submit_confirmed_action(
            "reschedule_appointment",
            {
                "appointment_id": APPT_ID,
                "call_id": CALL_ID,
                "journey_id": JOURNEY_ID,
                "new_slot_id": SLOT_ID,
            },
        )
        assert resched.accepted
        tr = await adapter.transition_journey(target_state="PREPARATION_PENDING", reason="Prep shared")
        assert tr.accepted and tr.status_label == "PREPARATION_PENDING"

    asyncio.run(run_flow())


def test_demo_3_urgent_safety_and_escalation() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/safety/evaluate"):
            return _json_response(
                200,
                {
                    "evaluation_id": "22222222-2222-2222-2222-222222222222",
                    "risk_level": "CRITICAL",
                    "requires_escalation": True,
                    "recommended_action": "IMMEDIATE_ESCALATION",
                    "triggered_rules": [
                        {
                            "rule_id": "CARDIAC_RED_FLAG",
                            "category": "CARDIAC",
                            "severity": "CRITICAL",
                            "matched_signal": "chest pain",
                            "description": "Chest pain red flag",
                        }
                    ],
                    "safe_response_guidance": (
                        "A triage escalation request has been recorded. This does not connect the call to staff."
                    ),
                    "evaluated_by": "DETERMINISTIC_RULES_ENGINE",
                },
            )
        if request.url.path.endswith("/escalations"):
            return _json_response(
                201,
                {
                    "escalation_id": ESC_ID,
                    "hospital_id": HOSPITAL_ID,
                    "call_id": CALL_ID,
                    "journey_id": JOURNEY_ID,
                    "is_patient_verified": False,
                    "status": "OPEN",
                    "reason_code": "CLINICAL_RED_FLAG",
                    "severity": "CRITICAL",
                    "summary": "Chest pain reported",
                    "recommended_next_action": "Review promptly through the approved hospital escalation process.",
                    "created_at": "2026-12-01T09:05:00Z",
                },
            )
        return _json_response(404, {})

    adapter = _make_adapter(handler)
    adapter.hospital_id = UUID(HOSPITAL_ID)
    adapter.call_id = UUID(CALL_ID)
    adapter.journey_id = UUID(JOURNEY_ID)

    safety = asyncio.run(adapter.evaluate_safety(CALL_ID, "Severe chest pain"))
    assert safety.decision == "ESCALATE"
    assert safety.urgency_classification == "CRITICAL"

    esc = asyncio.run(adapter.request_human_handoff(CALL_ID, "Severe chest pain"))
    assert esc.accepted and esc.details["escalation_id"] == ESC_ID


def test_failure_modes_handled_safely() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.endswith("/appointments") and request.method == "POST":
            return _json_response(
                409,
                {
                    "error": {
                        "code": "SLOT_UNAVAILABLE",
                        "message": "Selected slot is already booked.",
                        "request_id": CALL_ID,
                        "timestamp": "2026-12-01T00:00:00Z",
                    }
                },
            )
        if path.endswith("/knowledge/query"):
            return _json_response(
                200,
                {
                    "found": False,
                    "answer_policy": "DO_NOT_FABRICATE",
                    "snippets": [],
                    "fallback_message": "Verified hospital information is unavailable.",
                },
            )
        if path.endswith("/notifications"):
            return _json_response(
                503,
                {
                    "error": {
                        "code": "HIS_UNAVAILABLE",
                        "message": "Notification gateway unreachable.",
                        "request_id": CALL_ID,
                        "timestamp": "2026-12-01T00:00:00Z",
                    }
                },
            )
        if path.endswith("/hospitals/resolve"):
            return _json_response(
                401,
                {
                    "error": {
                        "code": "UNAUTHORIZED",
                        "message": "Expired or invalid JWT.",
                        "request_id": CALL_ID,
                        "timestamp": "2026-12-01T00:00:00Z",
                    }
                },
            )
        return _json_response(403, {"error": {"code": "TENANT_MISMATCH", "message": "Wrong hospital", "request_id": CALL_ID, "timestamp": "2026-12-01T00:00:00Z"}})

    adapter = _make_adapter(handler)
    adapter.hospital_id = UUID(HOSPITAL_ID)
    adapter.branch_id = UUID(BRANCH_ID)
    adapter.call_id = UUID(CALL_ID)
    adapter.verification_token = "vt_test"
    adapter.verified_call_id = UUID(CALL_ID)

    # 1. Invalid/Expired JWT
    jwt_err = asyncio.run(adapter.resolve_hospital_context(did_number="+918040001100"))
    assert not jwt_err.accepted and jwt_err.status_label == "UNAUTHORIZED"

    # 2. Slot unavailable (409)
    slot_err = asyncio.run(
        adapter.submit_confirmed_action(
            "book_appointment",
            {
                "call_id": CALL_ID,
                "journey_id": JOURNEY_ID,
                "patient_id": PATIENT_ID,
                "slot_id": SLOT_ID,
                "consultation_type": "IN_PERSON",
            },
        )
    )
    assert not slot_err.accepted and slot_err.status_label == "SLOT_UNAVAILABLE"

    # 3. Knowledge unavailable (DO_NOT_FABRICATE)
    know_res = asyncio.run(adapter.lookup_knowledge("What is the secret parking fee?"))
    assert not know_res.accepted and know_res.status_label == "DO_NOT_FABRICATE"

    # 4. Notification failure (503)
    notif_err = asyncio.run(adapter.send_appointment_notification(patient_id=PATIENT_ID))
    assert not notif_err.accepted and notif_err.status_label == "http_503"
