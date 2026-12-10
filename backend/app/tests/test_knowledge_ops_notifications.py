"""Tests for approved hospital knowledge, operations (queues/billing/reports), and notifications."""

from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models.communication import NotificationAttempt
from app.models.patient import Patient
from app.seed import BRANCH_BGR_ID, BRANCH_WFD_ID, PATIENT_PROVISIONAL_ID, PATIENT_RETURNING_ID
from app.tests.conftest import assert_matches_openapi, make_voice_headers
from app.tests.test_appointments_and_concurrency import _verify_returning_patient


class _FlakyProvider:
    provider_name = "mock_flaky"

    def __init__(self, fail_times: int) -> None:
        self.fail_times = fail_times
        self.calls = 0

    async def deliver(self, **kwargs):
        self.calls += 1
        if self.calls <= self.fail_times:
            return False, "Simulated transient gateway timeout"
        return True, None


@pytest.mark.asyncio
async def test_approved_knowledge_retrieval_and_do_not_fabricate(client, test_settings):
    headers = make_voice_headers(test_settings)

    # Approved document match
    r_hit = await client.post(
        "/api/v1/knowledge/query",
        headers=headers,
        json={"query": "What are ICU visiting hours?", "category": "VISITING_HOURS"},
    )
    assert r_hit.status_code == 200
    hit = r_hit.json()
    assert hit["found"] is True
    assert hit["answer_policy"] == "USE_ONLY_APPROVED_SNIPPETS"
    assert len(hit["snippets"]) >= 1
    assert "11:00 AM" in hit["snippets"][0]["content"]
    assert_matches_openapi("POST", "/knowledge/query", 200, hit)

    # Unapproved document must be excluded
    r_unapproved = await client.post(
        "/api/v1/knowledge/query",
        headers=headers,
        json={"query": "Draft Unapproved Tariff experimental pricing schedule"},
    )
    assert r_unapproved.status_code == 200
    assert r_unapproved.json()["found"] is False
    assert r_unapproved.json()["answer_policy"] == "DO_NOT_FABRICATE"

    # Unknown topic -> explicit DO_NOT_FABRICATE
    r_unk = await client.post(
        "/api/v1/knowledge/query",
        headers=headers,
        json={"query": "Can I bring my pet parrot into the MRI room?"},
    )
    assert r_unk.status_code == 200
    unk = r_unk.json()
    assert unk["found"] is False
    assert unk["answer_policy"] == "DO_NOT_FABRICATE"
    assert unk["snippets"] == []
    assert_matches_openapi("POST", "/knowledge/query", 200, unk)


@pytest.mark.asyncio
async def test_hospital_operations_queues_billing_and_reports(client, test_settings):
    headers = make_voice_headers(test_settings, branch_id=BRANCH_BGR_ID)

    # Anonymous queue lookup succeeds without personal patient token
    r_q_anon = await client.get("/api/v1/operations/queues", headers=headers)
    assert r_q_anon.status_code == 200
    q_body = r_q_anon.json()
    assert q_body["branch_id"] == str(BRANCH_BGR_ID)
    assert len(q_body["queues"]) == 1
    assert q_body["queues"][0]["patient_token"] is None
    assert_matches_openapi("GET", "/operations/queues", 200, q_body)

    # Branch isolation on queues (Whitefield has its own queue)
    r_q_wfd = await client.get(
        "/api/v1/operations/queues",
        headers=make_voice_headers(test_settings, branch_id=BRANCH_WFD_ID),
    )
    assert r_q_wfd.status_code == 200
    assert r_q_wfd.json()["queues"][0]["current_token"] == "ORTHO-007"

    # Personal queue token, billing, and reports strictly blocked without verification
    assert (
        await client.get(
            "/api/v1/operations/queues",
            headers=headers,
            params={"patient_id": str(PATIENT_RETURNING_ID)},
        )
    ).status_code == 403
    assert (
        await client.get(
            "/api/v1/operations/billing",
            headers=headers,
            params={"patient_id": str(PATIENT_RETURNING_ID)},
        )
    ).status_code == 403
    assert (
        await client.get(
            "/api/v1/operations/reports",
            headers=headers,
            params={"patient_id": str(PATIENT_RETURNING_ID)},
        )
    ).status_code == 403

    # Verify returning patient
    _, ver = await _verify_returning_patient(client, headers)
    v_headers = {**headers, "X-Verification-Token": ver["verification_token"]}

    # Verified queue lookup includes patient_token
    r_q_ver = await client.get(
        "/api/v1/operations/queues",
        headers=v_headers,
        params={"patient_id": str(PATIENT_RETURNING_ID)},
    )
    assert r_q_ver.status_code == 200
    assert r_q_ver.json()["queues"][0]["patient_token"] is not None

    # Verified billing succeeds; another patient's billing is blocked
    r_bill = await client.get(
        "/api/v1/operations/billing",
        headers=v_headers,
        params={"patient_id": str(PATIENT_RETURNING_ID)},
    )
    assert r_bill.status_code == 200
    assert r_bill.json()["total_outstanding"] == 450.0
    assert_matches_openapi("GET", "/operations/billing", 200, r_bill.json())

    r_other_bill = await client.get(
        "/api/v1/operations/billing",
        headers=v_headers,
        params={"patient_id": str(PATIENT_PROVISIONAL_ID)},
    )
    assert r_other_bill.status_code == 403

    # Verified report status returns status + non-diagnostic disclaimer
    r_rep = await client.get(
        "/api/v1/operations/reports",
        headers=v_headers,
        params={"patient_id": str(PATIENT_RETURNING_ID)},
    )
    assert r_rep.status_code == 200
    rep_body = r_rep.json()
    assert rep_body["reports"][0]["status"] == "READY_FOR_PICKUP"
    assert "physician" in rep_body["disclaimer"].lower()
    assert_matches_openapi("GET", "/operations/reports", 200, rep_body)


@pytest.mark.asyncio
async def test_notifications_retries_failures_and_consent(client, test_settings, db_session):
    headers = make_voice_headers(test_settings)

    # 1. Default mock provider is truthful: no external gateway was configured
    idem_ok = f"idem-{uuid4().hex}"
    r_ok = await client.post(
        "/api/v1/notifications",
        headers={**headers, "Idempotency-Key": idem_ok},
        json={
            "patient_id": str(PATIENT_RETURNING_ID),
            "channel": "WHATSAPP",
            "template_code": "APPOINTMENT_CONFIRMED",
            "template_variables": {"booking_reference": "ANV-2026-SEED01"},
        },
    )
    assert r_ok.status_code == 202
    assert r_ok.json()["status"] == "FAILED"
    assert_matches_openapi("POST", "/notifications", 202, r_ok.json())

    # 2. Retry tracking: 1 transient failure then success -> 2 NotificationAttempt rows
    client.app.state.notification_provider = _FlakyProvider(fail_times=1)
    r_retry = await client.post(
        "/api/v1/notifications",
        headers={**headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={
            "patient_id": str(PATIENT_RETURNING_ID),
            "channel": "SMS",
            "template_code": "PREP_REMINDER",
            "template_variables": {"instruction": "Fast 10 hours"},
        },
    )
    assert r_retry.status_code == 202
    assert r_retry.json()["status"] == "SENT"
    attempts = (
        await db_session.execute(
            select(NotificationAttempt).where(
                NotificationAttempt.notification_id == r_retry.json()["notification_id"]
                if False
                else True
            )
        )
    ).scalars().all()
    retry_attempts = [a for a in attempts if str(a.notification_id) == r_retry.json()["notification_id"]]
    assert [a.provider_status for a in retry_attempts] == ["FAILED", "SENT"]

    # 3. Exhausted retries -> truthful FAILED status
    client.app.state.notification_provider = _FlakyProvider(fail_times=10)
    r_fail = await client.post(
        "/api/v1/notifications",
        headers={**headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={
            "patient_id": str(PATIENT_RETURNING_ID),
            "channel": "SMS",
            "template_code": "QUEUE_ALERT",
        },
    )
    assert r_fail.status_code == 202
    assert r_fail.json()["status"] == "FAILED"
    client.app.state.notification_provider = None

    # 4. Consent enforcement
    patient = (
        await db_session.execute(select(Patient).where(Patient.id == PATIENT_PROVISIONAL_ID))
    ).scalar_one()
    patient.consent_recorded = False
    await db_session.commit()
    r_no_consent = await client.post(
        "/api/v1/notifications",
        headers={**headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={
            "patient_id": str(PATIENT_PROVISIONAL_ID),
            "channel": "SMS",
            "template_code": "PREP_REMINDER",
        },
    )
    assert r_no_consent.status_code == 403
    assert r_no_consent.json()["error"]["code"] == "CONSENT_REQUIRED"
