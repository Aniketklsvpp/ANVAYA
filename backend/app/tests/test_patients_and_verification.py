"""Tests for patient lookup, OTP verification, PHI gating, registration idempotency, and audit."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, update

from app.database.base import utcnow
from app.models.patient import VerificationChallenge
from app.models.reliability import AuditLog
from app.seed import PATIENT_RETURNING_ID
from app.tests.conftest import assert_matches_openapi, make_voice_headers


@pytest.mark.asyncio
async def test_caller_id_not_verification_and_phi_blocked_until_verified(client, test_settings):
    headers = make_voice_headers(test_settings)

    # Start call with caller_number matching returning patient — MUST NOT be verified!
    r_call = await client.post(
        "/api/v1/calls",
        headers=headers,
        json={
            "external_call_sid": f"lk-{uuid4().hex}",
            "channel": "PSTN",
            "caller_number": "+919876500001",
            "language": "en",
        },
    )
    assert r_call.status_code == 201
    call_body = r_call.json()
    assert call_body["is_patient_verified"] is False
    assert call_body["verified_patient_id"] is None
    assert_matches_openapi("POST", "/calls", 201, call_body)

    # Attempt to read PHI without X-Verification-Token -> 403 PATIENT_NOT_VERIFIED
    r_phi = await client.get(f"/api/v1/patients/{PATIENT_RETURNING_ID}", headers=headers)
    assert r_phi.status_code == 403
    assert r_phi.json()["error"]["code"] == "PATIENT_NOT_VERIFIED"
    assert_matches_openapi("GET", "/patients/{patient_id}", 403, r_phi.json())

    # Lookup returns ZERO PHI
    r_lookup = await client.post(
        "/api/v1/patients/lookup",
        headers=headers,
        json={"call_id": call_body["call_id"], "phone_number": "+919876500001"},
    )
    assert r_lookup.status_code == 200
    lookup = r_lookup.json()
    assert lookup["match_found"] is True
    assert "full_name" not in lookup
    assert "patient_id" not in lookup
    assert lookup["masked_contact_hint"].startswith("+91")
    assert_matches_openapi("POST", "/patients/lookup", 200, lookup)


@pytest.mark.asyncio
async def test_otp_verify_single_use_and_phi_unlock(client, test_settings, db_session):
    headers = make_voice_headers(test_settings)
    call = (
        await client.post(
            "/api/v1/calls",
            headers=headers,
            json={"external_call_sid": f"lk-{uuid4().hex}", "channel": "WEBRTC"},
        )
    ).json()

    lookup = (
        await client.post(
            "/api/v1/patients/lookup",
            headers=headers,
            json={"call_id": call["call_id"], "phone_number": "+919876500001"},
        )
    ).json()

    r_start = await client.post(
        "/api/v1/patients/verification/start",
        headers=headers,
        json={
            "call_id": call["call_id"],
            "candidate_ref": lookup["candidate_ref"],
            "method": "SMS_OTP",
        },
    )
    assert r_start.status_code == 200
    start_body = r_start.json()
    assert_matches_openapi("POST", "/patients/verification/start", 200, start_body)

    otp_code = client.app.state.otp_sink[-1]["otp_code"]

    # Confirm raw OTP is NOT stored in database
    ch = (
        await db_session.execute(
            select(VerificationChallenge).where(VerificationChallenge.call_id == UUID(call["call_id"]))
        )
    ).scalar_one()
    assert otp_code not in ch.otp_hash
    assert otp_code not in ch.otp_salt

    # Wrong OTP fails and decrements attempts
    r_wrong = await client.post(
        "/api/v1/patients/verification/verify",
        headers=headers,
        json={
            "call_id": call["call_id"],
            "verification_id": start_body["verification_id"],
            "otp_code": "000000",
        },
    )
    assert r_wrong.status_code == 403
    assert r_wrong.json()["error"]["code"] == "INVALID_OTP"

    # Correct OTP succeeds
    r_ok = await client.post(
        "/api/v1/patients/verification/verify",
        headers=headers,
        json={
            "call_id": call["call_id"],
            "verification_id": start_body["verification_id"],
            "otp_code": otp_code,
        },
    )
    assert r_ok.status_code == 200
    ver_body = r_ok.json()
    assert ver_body["verified"] is True
    assert_matches_openapi("POST", "/patients/verification/verify", 200, ver_body)

    # Single-use: reusing the same OTP fails
    r_reuse = await client.post(
        "/api/v1/patients/verification/verify",
        headers=headers,
        json={
            "call_id": call["call_id"],
            "verification_id": start_body["verification_id"],
            "otp_code": otp_code,
        },
    )
    assert r_reuse.status_code == 403
    assert r_reuse.json()["error"]["code"] == "OTP_ALREADY_USED"

    # Now PHI endpoint succeeds with X-Verification-Token
    r_profile = await client.get(
        f"/api/v1/patients/{ver_body['patient_id']}",
        headers={**headers, "X-Verification-Token": ver_body["verification_token"]},
    )
    assert r_profile.status_code == 200
    assert r_profile.json()["full_name"] == "Priya Nair"
    assert_matches_openapi("GET", "/patients/{patient_id}", 200, r_profile.json())

    # Audit log written
    audits = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.action == "PATIENT_VERIFIED", AuditLog.call_id == UUID(call["call_id"]))
        )
    ).scalars().all()
    assert len(audits) == 1


@pytest.mark.asyncio
async def test_otp_expiry_and_registration_idempotency(client, test_settings, db_session):
    headers = make_voice_headers(test_settings)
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
    otp_code = client.app.state.otp_sink[-1]["otp_code"]

    # Force expiry in DB
    await db_session.execute(
        update(VerificationChallenge)
        .where(VerificationChallenge.id == UUID(start["verification_id"]))
        .values(expires_at=utcnow() - timedelta(minutes=1))
    )
    await db_session.commit()

    r_exp = await client.post(
        "/api/v1/patients/verification/verify",
        headers=headers,
        json={"call_id": call["call_id"], "verification_id": start["verification_id"], "otp_code": otp_code},
    )
    assert r_exp.status_code == 403
    assert r_exp.json()["error"]["code"] == "OTP_EXPIRED"

    # Patient registration idempotency
    call2 = (
        await client.post(
            "/api/v1/calls",
            headers=headers,
            json={"external_call_sid": f"lk-{uuid4().hex}", "channel": "WEBRTC"},
        )
    ).json()
    idem_key = f"idem-{uuid4().hex}"
    reg_payload = {
        "call_id": call2["call_id"],
        "full_name": "Rhea Sen",
        "date_of_birth": "1992-03-11",
        "gender": "FEMALE",
        "phone_number": "+919876599999",
        "preferred_language": "en",
        "consent_recorded": True,
    }
    r_reg1 = await client.post("/api/v1/patients", headers={**headers, "Idempotency-Key": idem_key}, json=reg_payload)
    assert r_reg1.status_code == 201
    assert_matches_openapi("POST", "/patients", 201, r_reg1.json())

    # Retry with same Idempotency-Key + same payload returns exact same patient_id
    r_reg2 = await client.post("/api/v1/patients", headers={**headers, "Idempotency-Key": idem_key}, json=reg_payload)
    assert r_reg2.status_code == 201
    assert r_reg2.json()["patient"]["patient_id"] == r_reg1.json()["patient"]["patient_id"]

    # Reuse same Idempotency-Key with conflicting payload -> 409 IDEMPOTENCY_KEY_CONFLICT
    r_conflict = await client.post(
        "/api/v1/patients",
        headers={**headers, "Idempotency-Key": idem_key},
        json={**reg_payload, "full_name": "Different Name"},
    )
    assert r_conflict.status_code == 409
    assert r_conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"
