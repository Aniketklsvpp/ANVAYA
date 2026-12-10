"""Regression tests for Phase 2.2: consultation-type preservation & call-bound verification."""

import asyncio
import json
from uuid import UUID

import httpx2
import pytest
from anvaya_voice.backend.interface import AvailableSlot, SlotAvailabilityQuery
from anvaya_voice.backend.openapi_adapter import OpenAPIBackendAdapter
from anvaya_voice.config import BackendConfig
from anvaya_voice.conversation import ConversationContext, ConversationManager, PendingAction
from anvaya_voice.journey import JourneyState
from anvaya_voice.providers.llm import MockLLMProvider

HOSPITAL_ID = "11111111-1111-1111-1111-111111111111"
BRANCH_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
CALL_1 = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
CALL_2 = "3fa85f64-5717-4562-b3fc-2c963f66afa7"
JOURNEY_ID = "44444444-4444-4444-4444-444444444444"
PATIENT_ID = "77777777-7777-4444-4444-777777777777"
SLOT_ID = "88888888-8888-8888-8888-888888888888"
APPT_ID = "99999999-9999-9999-9999-999999999999"
VERIF_ID = "55555555-5555-5555-5555-555555555555"
TEST_SECRET = "test-only-ephemeral-secret-at-least-32-bytes"


def _json_resp(status: int, payload: dict) -> httpx2.Response:
    return httpx2.Response(
        status_code=status,
        headers={"Content-Type": "application/json"},
        content=json.dumps(payload).encode("utf-8"),
    )


def _make_adapter(handler) -> OpenAPIBackendAdapter:
    adapter = OpenAPIBackendAdapter(
        BackendConfig(
            mode="live",
            base_url="http://127.0.0.1:8000/api/v1",
            service_jwt_secret=TEST_SECRET,
            hospital_id=HOSPITAL_ID,
            branch_id=BRANCH_ID,
        ),
        async_httpx_client=httpx2.AsyncClient(
            base_url="http://127.0.0.1:8000/api/v1",
            transport=httpx2.MockTransport(handler),
        ),
    )
    adapter.call_id = UUID(CALL_1)
    adapter.journey_id = UUID(JOURNEY_ID)
    adapter.patient_id = UUID(PATIENT_ID)
    adapter.verification_token = "vt_call_1"
    adapter.verified_call_id = UUID(CALL_1)
    return adapter


@pytest.mark.parametrize(
    "consultation_type",
    ["IN_PERSON", "DIAGNOSTIC_LAB", "TELECONSULTATION"],
)
def test_consultation_type_preserved_from_availability_to_booking(consultation_type: str) -> None:
    captured_booking_body: dict = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/appointments/availability"):
            return _json_resp(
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
                            "doctor_name": "Dr. Rao",
                            "department_id": "33333333-3333-3333-3333-333333333333",
                            "department_name": "Cardiology",
                            "branch_id": BRANCH_ID,
                            "start_time": "2026-12-01T10:30:00Z",
                            "end_time": "2026-12-01T10:45:00Z",
                            "consultation_type": consultation_type,
                            "available": True,
                        }
                    ],
                },
            )
        if request.url.path.endswith("/appointments") and request.method == "POST":
            captured_booking_body.update(json.loads(request.content.decode("utf-8")))
            return _json_resp(
                201,
                {
                    "appointment_id": APPT_ID,
                    "booking_reference": "ANV-2001",
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": BRANCH_ID,
                    "patient_id": PATIENT_ID,
                    "doctor_id": "44444444-1111-1111-1111-111111111111",
                    "doctor_name": "Dr. Rao",
                    "department_id": "33333333-3333-3333-3333-333333333333",
                    "department_name": "Cardiology",
                    "slot_id": SLOT_ID,
                    "start_time": "2026-12-01T10:30:00Z",
                    "end_time": "2026-12-01T10:45:00Z",
                    "status": "CONFIRMED",
                    "consultation_type": consultation_type,
                    "preparation_required": False,
                    "journey_state": "APPOINTMENT_CONFIRMED",
                },
            )
        return _json_resp(404, {})

    adapter = _make_adapter(handler)
    avail = asyncio.run(
        adapter.check_availability(SlotAvailabilityQuery(department="Cardiology", preferred_date="2026-12-01"))
    )
    assert avail.accepted
    slots: list[AvailableSlot] = avail.details["available_slots"]
    assert len(slots) == 1
    assert slots[0].consultation_type == consultation_type

    # Preserve through ConversationManager -> PendingAction -> booking
    mgr = ConversationManager(llm=MockLLMProvider(), context=ConversationContext(session_id="ct-1"))
    mgr.select_slot(slots[0])
    pending = PendingAction(
        action_type="book_appointment",
        summary=f"Book {consultation_type}",
        payload={
            "call_id": CALL_1,
            "journey_id": JOURNEY_ID,
            "patient_id": PATIENT_ID,
            "slot_id": slots[0].slot_id,
        },
    )
    mgr.set_pending_action(pending)
    assert pending.payload["consultation_type"] == consultation_type

    book_res = asyncio.run(adapter.submit_confirmed_action("book_appointment", pending.payload))
    assert book_res.accepted
    assert captured_booking_body["consultation_type"] == consultation_type


def test_missing_consultation_metadata_never_defaults_to_in_person() -> None:
    adapter = _make_adapter(lambda req: _json_resp(500, {}))
    res = asyncio.run(
        adapter.submit_confirmed_action(
            "book_appointment",
            {
                "call_id": CALL_1,
                "journey_id": JOURNEY_ID,
                "patient_id": PATIENT_ID,
                "slot_id": SLOT_ID,
            },
        )
    )
    assert res.accepted is False
    assert res.status_label == "MISSING_CONSULTATION_TYPE"


def test_backend_consultation_mismatch_returns_clear_error() -> None:
    def handler(_req: httpx2.Request) -> httpx2.Response:
        return _json_resp(
            409,
            {
                "error": {
                    "code": "SLOT_TYPE_MISMATCH",
                    "message": "Slot requires DIAGNOSTIC_LAB, received IN_PERSON.",
                    "request_id": CALL_1,
                    "timestamp": "2026-12-01T00:00:00Z",
                }
            },
        )

    adapter = _make_adapter(handler)
    res = asyncio.run(
        adapter.submit_confirmed_action(
            "book_appointment",
            {
                "call_id": CALL_1,
                "journey_id": JOURNEY_ID,
                "patient_id": PATIENT_ID,
                "slot_id": SLOT_ID,
                "consultation_type": "IN_PERSON",
            },
        )
    )
    assert res.accepted is False
    assert res.status_label == "SLOT_TYPE_MISMATCH"


def test_verification_revoked_on_end_call_and_blocked_across_calls() -> None:
    active_call = CALL_1

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.endswith("/end"):
            return _json_resp(
                200,
                {
                    "call_id": CALL_1,
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": BRANCH_ID,
                    "external_call_sid": "lk-1",
                    "status": "ENDED",
                    "journey_id": JOURNEY_ID,
                    "journey_state": "APPOINTMENT_SELECTION",
                    "is_patient_verified": False,
                    "language": "en",
                    "started_at": "2026-12-01T09:00:00Z",
                },
            )
        if path.endswith("/calls"):
            return _json_resp(
                201,
                {
                    "call_id": active_call,
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": BRANCH_ID,
                    "external_call_sid": "lk-2",
                    "status": "ACTIVE",
                    "journey_id": JOURNEY_ID,
                    "journey_state": "CALL_STARTED",
                    "is_patient_verified": False,
                    "language": "en",
                    "started_at": "2026-12-01T09:10:00Z",
                },
            )
        if path.endswith("/patients/verification/verify"):
            return _json_resp(
                200,
                {
                    "verified": True,
                    "patient_id": PATIENT_ID,
                    "journey_id": JOURNEY_ID,
                    "journey_state": "VERIFIED",
                    "resumed_existing_journey": True,
                    "verification_token": "vt_call_2_fresh",
                    "expires_at": "2026-12-01T09:40:00Z",
                },
            )
        if request.method == "GET" and path.endswith(f"/patients/{PATIENT_ID}"):
            return _json_resp(
                200,
                {
                    "patient_id": PATIENT_ID,
                    "hospital_id": HOSPITAL_ID,
                    "mrn": "SYNTHETIC-MRN-2002",
                    "full_name": "Synthetic Patient",
                    "phone_number": "+910000000002",
                    "preferred_language": "en",
                },
            )
        if path.endswith("/appointments") and request.method == "POST":
            return _json_resp(
                201,
                {
                    "appointment_id": APPT_ID,
                    "booking_reference": "ANV-2002",
                    "hospital_id": HOSPITAL_ID,
                    "branch_id": BRANCH_ID,
                    "patient_id": PATIENT_ID,
                    "doctor_id": "44444444-1111-1111-1111-111111111111",
                    "doctor_name": "Dr. Rao",
                    "department_id": "33333333-3333-3333-3333-333333333333",
                    "department_name": "Cardiology",
                    "slot_id": SLOT_ID,
                    "start_time": "2026-12-01T10:30:00Z",
                    "end_time": "2026-12-01T10:45:00Z",
                    "status": "CONFIRMED",
                    "consultation_type": "TELECONSULTATION",
                    "preparation_required": False,
                    "journey_state": "APPOINTMENT_CONFIRMED",
                },
            )
        return _json_resp(404, {})

    adapter = _make_adapter(handler)
    # End call 1 -> clears verification_token and verified_call_id
    asyncio.run(adapter.end_call())
    assert adapter.verification_token is None
    assert adapter.verified_call_id is None

    # Simulate cross-call token replay attempt on call 2
    active_call = CALL_2
    asyncio.run(adapter.start_call(external_call_sid="lk-2", dialed_number="+918040001100"))
    adapter.verification_token = "vt_call_1"
    adapter.verified_call_id = UUID(CALL_1)
    with pytest.raises(PermissionError, match="previous call"):
        asyncio.run(
            adapter.submit_confirmed_action(
                "book_appointment",
                {
                    "call_id": CALL_2,
                    "journey_id": JOURNEY_ID,
                    "patient_id": PATIENT_ID,
                    "slot_id": SLOT_ID,
                    "consultation_type": "TELECONSULTATION",
                },
            )
        )
    assert adapter.verification_token is None

    # Reconnection checkpoint restoration preserves journey state without bypassing verification
    mgr = ConversationManager(llm=MockLLMProvider(), context=ConversationContext(session_id="recon-1"))
    mgr.restore_from_backend_checkpoint(
        journey_id=JOURNEY_ID,
        journey_state=JourneyState.APPOINTMENT_SELECTION,
        is_patient_verified_this_call=False,
    )
    assert mgr.context.patient_verified is False
    assert mgr.context.journey_state == JourneyState.APPOINTMENT_SELECTION

    # Fresh verification on call 2 -> booking succeeds
    v_res = asyncio.run(adapter.verify_patient(verification_id=VERIF_ID, otp_code="654321"))
    assert v_res.accepted and adapter.verified_call_id == UUID(CALL_2)
    book_res = asyncio.run(
        adapter.submit_confirmed_action(
            "book_appointment",
            {
                "call_id": CALL_2,
                "journey_id": JOURNEY_ID,
                "patient_id": PATIENT_ID,
                "slot_id": SLOT_ID,
                "consultation_type": "TELECONSULTATION",
            },
        )
    )
    assert book_res.accepted


def test_expired_token_response_clears_verification_for_recovery() -> None:
    def handler(_req: httpx2.Request) -> httpx2.Response:
        return _json_resp(
            403,
            {
                "error": {
                    "code": "PATIENT_NOT_VERIFIED",
                    "message": "Verification token expired or revoked; please re-verify.",
                    "request_id": CALL_1,
                    "timestamp": "2026-12-01T00:00:00Z",
                }
            },
        )

    adapter = _make_adapter(handler)
    res = asyncio.run(
        adapter.submit_confirmed_action(
            "book_appointment",
            {
                "call_id": CALL_1,
                "journey_id": JOURNEY_ID,
                "patient_id": PATIENT_ID,
                "slot_id": SLOT_ID,
                "consultation_type": "IN_PERSON",
            },
        )
    )
    assert res.accepted is False
    assert res.status_label == "PATIENT_NOT_VERIFIED"
    assert adapter.verification_token is None
    assert adapter.verified_call_id is None


def test_voice_service_jwt_has_required_backend_scopes() -> None:
    import jwt
    from anvaya_voice.backend.auth import DEFAULT_VOICE_SCOPES, mint_service_jwt

    for required in ("calls:write", "patients:verify", "patients:write", "appointments:write"):
        assert required in DEFAULT_VOICE_SCOPES

    tok = mint_service_jwt(
        secret=TEST_SECRET,
        hospital_id=HOSPITAL_ID,
        branch_id=BRANCH_ID,
        call_id=CALL_1,
    )
    claims = jwt.decode(
        tok,
        TEST_SECRET,
        algorithms=["HS256"],
        audience="anvaya-backend-api",
        issuer="anvaya-voice-agent",
    )
    assert claims["role"] == "voice_agent"
    assert claims["exp"] - claims["iat"] == 600
    assert set(DEFAULT_VOICE_SCOPES).issubset(set(claims["scopes"]))

