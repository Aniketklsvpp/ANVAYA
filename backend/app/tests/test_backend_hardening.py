"""Regression tests for backend hardening: token revocation, call binding, SSE cursor isolation, and demo reset."""

import asyncio
from datetime import date, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from sqlalchemy import select

from app.api.v1.dashboard import stream_dashboard_events
from app.core.dependencies import TenantContext
from app.core.security import create_service_jwt
from app.models.appointment import Appointment, AppointmentSlot
from app.seed import (
    BRANCH_BGR_ID,
    HOSPITAL_ID,
    PATIENT_RETURNING_ID,
    SLOT_RAO_1_ID,
    SLOT_RAO_2_ID,
    SLOT_RAO_BOOKED_ID,
    seed_demo_hospital,
)
from app.tests.conftest import make_voice_headers


async def _register_patient_for_call(client, headers, phone_suffix: str) -> tuple[dict, dict]:
    call = (
        await client.post(
            "/api/v1/calls",
            headers=headers,
            json={"external_call_sid": f"lk-hard-{uuid4().hex}", "channel": "WEBRTC"},
        )
    ).json()
    reg = (
        await client.post(
            "/api/v1/patients",
            headers={**headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
            json={
                "call_id": call["call_id"],
                "full_name": "Hardening Test Patient",
                "date_of_birth": "1991-04-12",
                "gender": "FEMALE",
                "phone_number": f"+919877{phone_suffix}",
                "consent_recorded": True,
            },
        )
    ).json()
    return call, reg


@pytest.mark.asyncio
async def test_ending_call_revokes_verification_token_immediately(client, test_settings):
    headers = make_voice_headers(test_settings)
    call, reg = await _register_patient_for_call(client, headers, "000101")
    patient_id = reg["patient"]["patient_id"]
    v_headers = {**headers, "X-Verification-Token": reg["verification_token"]}

    # Works while call is active
    assert (await client.get(f"/api/v1/patients/{patient_id}", headers=v_headers)).status_code == 200

    # End the call
    r_end = await client.post(
        f"/api/v1/calls/{call['call_id']}/end",
        headers=headers,
        json={"end_reason": "COMPLETED", "duration_seconds": 30},
    )
    assert r_end.status_code == 200

    # Verification token issued for ended call is immediately revoked
    r_after = await client.get(f"/api/v1/patients/{patient_id}", headers=v_headers)
    assert r_after.status_code == 403
    assert r_after.json()["error"]["code"] == "PATIENT_NOT_VERIFIED"


@pytest.mark.asyncio
async def test_cross_call_verification_token_replay_blocked_on_appointment_mutations(
    client, test_settings
):
    headers = make_voice_headers(test_settings)
    call_a, reg_a = await _register_patient_for_call(client, headers, "000202")
    call_b = (
        await client.post(
            "/api/v1/calls",
            headers=headers,
            json={"external_call_sid": f"lk-call-b-{uuid4().hex}", "channel": "PSTN"},
        )
    ).json()

    # Attempt booking under call_b using verification token minted for call_a -> 403
    r_cross = await client.post(
        "/api/v1/appointments",
        headers={
            **headers,
            "X-Verification-Token": reg_a["verification_token"],
            "Idempotency-Key": f"idem-{uuid4().hex}",
        },
        json={
            "call_id": call_b["call_id"],
            "journey_id": reg_a["journey_id"],
            "patient_id": reg_a["patient"]["patient_id"],
            "slot_id": str(SLOT_RAO_1_ID),
            "consultation_type": "IN_PERSON",
            "explicit_confirmation": True,
        },
    )
    assert r_cross.status_code == 403
    assert r_cross.json()["error"]["code"] == "PATIENT_NOT_VERIFIED"

    # Valid booking under call_a succeeds, then cross-call reschedule using call_b fails
    r_book = await client.post(
        "/api/v1/appointments",
        headers={
            **headers,
            "X-Verification-Token": reg_a["verification_token"],
            "Idempotency-Key": f"idem-{uuid4().hex}",
        },
        json={
            "call_id": call_a["call_id"],
            "journey_id": reg_a["journey_id"],
            "patient_id": reg_a["patient"]["patient_id"],
            "slot_id": str(SLOT_RAO_1_ID),
            "consultation_type": "IN_PERSON",
            "explicit_confirmation": True,
        },
    )
    assert r_book.status_code == 201
    appt_id = r_book.json()["appointment_id"]

    r_resched_cross = await client.post(
        f"/api/v1/appointments/{appt_id}/reschedule",
        headers={
            **headers,
            "X-Verification-Token": reg_a["verification_token"],
            "Idempotency-Key": f"idem-{uuid4().hex}",
        },
        json={
            "call_id": call_b["call_id"],
            "journey_id": reg_a["journey_id"],
            "new_slot_id": str(SLOT_RAO_2_ID),
            "explicit_confirmation": True,
        },
    )
    assert r_resched_cross.status_code == 403
    assert r_resched_cross.json()["error"]["code"] == "PATIENT_NOT_VERIFIED"


@pytest.mark.asyncio
async def test_unknown_last_event_id_does_not_dump_historical_sse_events(client, test_settings):
    headers = make_voice_headers(test_settings)
    await client.post(
        "/api/v1/calls",
        headers=headers,
        json={"external_call_sid": f"lk-sse-cur-{uuid4().hex}", "channel": "WEBRTC"},
    )

    class _FakeRequest:
        def __init__(self, app):
            self.app = app
            self._checks = 0

        async def is_disconnected(self) -> bool:
            self._checks += 1
            return self._checks > 1

    fast_settings = test_settings.model_copy(update={"sse_heartbeat_seconds": 0.05})
    resp = await stream_dashboard_events(
        request=_FakeRequest(client.app),  # type: ignore[arg-type]
        last_event_id="evt_unknown_or_foreign_tenant",
        tenant=TenantContext(hospital_id=HOSPITAL_ID, branch_id=BRANCH_BGR_ID),
        _=None,  # type: ignore[arg-type]
        settings=fast_settings,
    )
    chunks: list[str] = []
    async for chunk in resp.body_iterator:
        chunks.append(chunk if isinstance(chunk, str) else chunk.decode("utf-8"))
    stream_text = "".join(chunks)
    assert ": connected" in stream_text
    assert "data: " not in stream_text


@pytest.mark.asyncio
async def test_concurrent_reschedule_and_cancel_leaves_consistent_slot_state(client, test_settings):
    headers = make_voice_headers(test_settings)
    call, reg = await _register_patient_for_call(client, headers, "000303")
    v_headers = {**headers, "X-Verification-Token": reg["verification_token"]}

    appt = (
        await client.post(
            "/api/v1/appointments",
            headers={**v_headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
            json={
                "call_id": call["call_id"],
                "journey_id": reg["journey_id"],
                "patient_id": reg["patient"]["patient_id"],
                "slot_id": str(SLOT_RAO_1_ID),
                "consultation_type": "IN_PERSON",
                "explicit_confirmation": True,
            },
        )
    ).json()
    appt_id = appt["appointment_id"]

    r_resched, r_cancel = await asyncio.gather(
        client.post(
            f"/api/v1/appointments/{appt_id}/reschedule",
            headers={**v_headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
            json={
                "call_id": call["call_id"],
                "journey_id": reg["journey_id"],
                "new_slot_id": str(SLOT_RAO_2_ID),
                "explicit_confirmation": True,
            },
        ),
        client.post(
            f"/api/v1/appointments/{appt_id}/cancel",
            headers={**v_headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
            json={
                "call_id": call["call_id"],
                "journey_id": reg["journey_id"],
                "explicit_confirmation": True,
                "reason": "Concurrent test cancel",
            },
        ),
    )
    assert 200 in (r_resched.status_code, r_cancel.status_code)
    assert all(code in (200, 409) for code in (r_resched.status_code, r_cancel.status_code))


@pytest.mark.asyncio
async def test_seed_reset_demo_restores_slots_and_returning_appointment(
    client, test_settings, db_session
):
    headers = make_voice_headers(test_settings)
    call, reg = await _register_patient_for_call(client, headers, "000404")
    v_headers = {**headers, "X-Verification-Token": reg["verification_token"]}

    # Consume SLOT_RAO_1_ID
    r_book = await client.post(
        "/api/v1/appointments",
        headers={**v_headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={
            "call_id": call["call_id"],
            "journey_id": reg["journey_id"],
            "patient_id": reg["patient"]["patient_id"],
            "slot_id": str(SLOT_RAO_1_ID),
            "consultation_type": "IN_PERSON",
            "explicit_confirmation": True,
        },
    )
    assert r_book.status_code == 201

    # Reset demo baseline
    await seed_demo_hospital(
        db_session,
        base_date=date.today() + timedelta(days=1),
        reset_demo=True,
    )

    slot1 = (
        await db_session.execute(select(AppointmentSlot).where(AppointmentSlot.id == SLOT_RAO_1_ID))
    ).scalar_one()
    slot_booked = (
        await db_session.execute(
            select(AppointmentSlot).where(AppointmentSlot.id == SLOT_RAO_BOOKED_ID)
        )
    ).scalar_one()
    seed_appt = (
        await db_session.execute(
            select(Appointment).where(
                Appointment.id == UUID("99999999-9999-9999-9999-999999999901")
            )
        )
    ).scalar_one()

    assert slot1.is_available is True
    assert slot_booked.is_available is False
    assert seed_appt.status == "CONFIRMED"
    assert seed_appt.patient_id == PATIENT_RETURNING_ID


@pytest.mark.asyncio
async def test_scope_enforcement_rejects_missing_empty_and_insufficient_scopes(
    client, test_settings
):
    # 1. Missing 'scopes' claim in JWT -> 403 INSUFFICIENT_ROLE
    tok_missing_scopes = jwt.encode(
        {
            "iss": test_settings.voice_agent_jwt_issuer,
            "aud": test_settings.voice_agent_jwt_audience,
            "sub": "missing-scopes",
            "role": "voice_agent",
            "hospital_id": str(HOSPITAL_ID),
            "iat": 1700000000,
            "exp": 9999999999,
        },
        test_settings.jwt_secret_key,
        algorithm="HS256",
    )
    r_missing = await client.post(
        "/api/v1/calls",
        headers={"Authorization": f"Bearer {tok_missing_scopes}", "X-Hospital-ID": str(HOSPITAL_ID)},
        json={"external_call_sid": f"lk-no-scope-{uuid4().hex}", "channel": "PSTN"},
    )
    assert r_missing.status_code == 403
    assert r_missing.json()["error"]["code"] == "INSUFFICIENT_ROLE"

    # 2. Explicit empty scopes: [] -> MUST NOT bypass require_scopes -> 403 INSUFFICIENT_ROLE
    tok_empty_sup = create_service_jwt(
        settings=test_settings,
        subject="sup-empty",
        role="supervisor",
        hospital_id=HOSPITAL_ID,
        scopes=[],
    )
    r_empty_dash = await client.get(
        "/api/v1/dashboard/overview",
        headers={"Authorization": f"Bearer {tok_empty_sup}", "X-Hospital-ID": str(HOSPITAL_ID)},
    )
    assert r_empty_dash.status_code == 403
    assert r_empty_dash.json()["error"]["code"] == "INSUFFICIENT_ROLE"

    # 3. Insufficient scopes: supervisor with read-only scope cannot resolve escalations
    tok_sup_ro = create_service_jwt(
        settings=test_settings,
        subject="sup-ro",
        role="supervisor",
        hospital_id=HOSPITAL_ID,
        scopes=["supervisor:read"],
    )
    assert (
        await client.get(
            "/api/v1/dashboard/overview",
            headers={"Authorization": f"Bearer {tok_sup_ro}", "X-Hospital-ID": str(HOSPITAL_ID)},
        )
    ).status_code == 200
    r_sup_write_denied = await client.post(
        f"/api/v1/escalations/{uuid4()}/resolve",
        headers={"Authorization": f"Bearer {tok_sup_ro}", "X-Hospital-ID": str(HOSPITAL_ID)},
        json={"action": "CLAIM", "staff_id": "sup-ro"},
    )
    assert r_sup_write_denied.status_code == 403
    assert r_sup_write_denied.json()["error"]["code"] == "INSUFFICIENT_ROLE"

    # 4. Insufficient scopes: voice_agent with calls:write only cannot register patients
    tok_va_calls_only = create_service_jwt(
        settings=test_settings,
        subject="va-calls-only",
        role="voice_agent",
        hospital_id=HOSPITAL_ID,
        scopes=["calls:write"],
    )
    r_va_reg_denied = await client.post(
        "/api/v1/patients",
        headers={
            "Authorization": f"Bearer {tok_va_calls_only}",
            "X-Hospital-ID": str(HOSPITAL_ID),
            "Idempotency-Key": f"idem-{uuid4().hex}",
        },
        json={
            "call_id": str(uuid4()),
            "full_name": "Scope Blocked",
            "date_of_birth": "1990-01-01",
            "gender": "OTHER",
            "phone_number": "+919877999999",
            "consent_recorded": True,
        },
    )
    assert r_va_reg_denied.status_code == 403
    assert r_va_reg_denied.json()["error"]["code"] == "INSUFFICIENT_ROLE"

    # 5. Empty scopes on voice write routes and SSE also return 403 INSUFFICIENT_ROLE
    tok_empty_va = create_service_jwt(
        settings=test_settings,
        subject="va-empty",
        role="voice_agent",
        hospital_id=HOSPITAL_ID,
        scopes=[],
    )
    assert (
        await client.post(
            "/api/v1/calls",
            headers={"Authorization": f"Bearer {tok_empty_va}", "X-Hospital-ID": str(HOSPITAL_ID)},
            json={"external_call_sid": f"lk-empty-va-{uuid4().hex}", "channel": "PSTN"},
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/patients/verification/start",
            headers={"Authorization": f"Bearer {tok_empty_va}", "X-Hospital-ID": str(HOSPITAL_ID)},
            json={"call_id": str(uuid4()), "candidate_ref": "x", "method": "SMS_OTP"},
        )
    ).status_code == 403
    assert (
        await client.get(
            "/api/v1/events/stream",
            headers={"Authorization": f"Bearer {tok_empty_sup}", "X-Hospital-ID": str(HOSPITAL_ID)},
        )
    ).status_code == 403

    # 5b. Missing least-privilege scopes on escalations, safety, notifications, and patient lookup return 403
    for method, path, body in (
        ("POST", "/api/v1/safety/evaluate", {"call_id": str(uuid4()), "text": "hello"}),
        (
            "POST",
            "/api/v1/escalations",
            {
                "call_id": str(uuid4()),
                "journey_id": str(uuid4()),
                "is_patient_verified": False,
                "reason_code": "CLINICAL_RED_FLAG",
                "severity": "HIGH",
                "summary": "Scope test",
                "recommended_next_action": "Triage",
            },
        ),
        (
            "POST",
            "/api/v1/notifications",
            {"patient_id": str(uuid4()), "channel": "SMS", "template_code": "QUEUE_ALERT"},
        ),
        ("POST", "/api/v1/patients/lookup", {"phone_number": "+919876500001"}),
    ):
        resp = await client.request(
            method,
            path,
            headers={
                "Authorization": f"Bearer {tok_va_calls_only}",
                "X-Hospital-ID": str(HOSPITAL_ID),
                "Idempotency-Key": f"idem-{uuid4().hex}",
            },
            json=body,
        )
        assert resp.status_code == 403, f"Expected 403 on {method} {path}, got {resp.status_code}"
        assert resp.json()["error"]["code"] == "INSUFFICIENT_ROLE"

    assert (
        await client.get(
            f"/api/v1/escalations/{uuid4()}",
            headers={"Authorization": f"Bearer {tok_va_calls_only}", "X-Hospital-ID": str(HOSPITAL_ID)},
        )
    ).status_code == 403
    # Supervisor with supervisor:read CAN retrieve an escalation ID (or gets 404 if missing, never 403)
    assert (
        await client.get(
            f"/api/v1/escalations/{uuid4()}",
            headers={"Authorization": f"Bearer {tok_sup_ro}", "X-Hospital-ID": str(HOSPITAL_ID)},
        )
    ).status_code == 404

    # 6. Public health endpoint remains accessible without Authorization
    assert (await client.get("/api/v1/health")).status_code == 200

