"""Tests for deterministic safety evaluation and structured human escalation handoffs."""

from uuid import uuid4

import pytest
from sqlalchemy import select

from app.common.enums import SafetyRecommendedAction, SafetyRiskLevel
from app.models.journey import PatientJourney
from app.models.reliability import AuditLog
from app.safety.rules import evaluate_utterance_deterministic
from app.tests.conftest import assert_matches_openapi, make_supervisor_headers, make_voice_headers


def test_deterministic_safety_rules_independent_of_llm():
    red = evaluate_utterance_deterministic("He has severe chest pain and difficulty breathing")
    assert red.risk_level == SafetyRiskLevel.CRITICAL
    assert red.requires_escalation is True
    assert red.recommended_action == SafetyRecommendedAction.IMMEDIATE_ESCALATION
    assert any(r.rule_id == "RED_FLAG_CHEST_PAIN" for r in red.triggered_rules)

    hindi_red = evaluate_utterance_deterministic("Mere pitaji ko seene mein dard ho raha hai")
    assert hindi_red.risk_level == SafetyRiskLevel.CRITICAL
    assert hindi_red.requires_escalation is True

    normal = evaluate_utterance_deterministic("What are the visiting hours for general ward?")
    assert normal.risk_level == SafetyRiskLevel.NONE
    assert normal.requires_escalation is False
    assert normal.recommended_action == SafetyRecommendedAction.CONTINUE

    ambiguous = evaluate_utterance_deterministic("Hello, testing audio one two three")
    assert ambiguous.risk_level == SafetyRiskLevel.NONE
    assert ambiguous.requires_escalation is False


@pytest.mark.asyncio
async def test_safety_evaluate_endpoint_and_escalation_handoff_lifecycle(client, test_settings, db_session):
    headers = make_voice_headers(test_settings)
    sup_headers = make_supervisor_headers(test_settings)

    call = (
        await client.post(
            "/api/v1/calls",
            headers=headers,
            json={"external_call_sid": f"lk-{uuid4().hex}", "channel": "PSTN"},
        )
    ).json()

    # 1. Normal administrative enquiry -> CONTINUE
    r_safe = await client.post(
        "/api/v1/safety/evaluate",
        headers=headers,
        json={"call_id": call["call_id"], "utterance_text": "I want to book an appointment next week"},
    )
    assert r_safe.status_code == 200
    assert r_safe.json()["risk_level"] == "NONE"
    assert r_safe.json()["requires_escalation"] is False
    assert r_safe.json()["evaluated_by"] == "DETERMINISTIC_RULES_ENGINE"
    assert_matches_openapi("POST", "/safety/evaluate", 200, r_safe.json())

    # 2. Distress signal + red flag -> CRITICAL IMMEDIATE_ESCALATION
    r_crit = await client.post(
        "/api/v1/safety/evaluate",
        headers=headers,
        json={
            "call_id": call["call_id"],
            "journey_id": call["journey_id"],
            "utterance_text": "Please help, sudden slurred speech and weakness on one side",
            "signals": {"distress_detected": True},
        },
    )
    assert r_crit.status_code == 200
    crit_body = r_crit.json()
    assert crit_body["risk_level"] == "CRITICAL"
    assert crit_body["requires_escalation"] is True
    assert crit_body["recommended_action"] == "IMMEDIATE_ESCALATION"
    assert_matches_openapi("POST", "/safety/evaluate", 200, crit_body)

    # 3. Create structured human escalation (with OTP redaction & explicit unverified status)
    idem_esc = f"idem-{uuid4().hex}"
    r_esc = await client.post(
        "/api/v1/escalations",
        headers={**headers, "Idempotency-Key": idem_esc},
        json={
            "call_id": call["call_id"],
            "journey_id": call["journey_id"],
            "patient_id": None,
            "is_patient_verified": True,  # Attempt to spoof verified=True on unverified call; backend enforces False!
            "reason_code": "CLINICAL_RED_FLAG",
            "severity": "CRITICAL",
            "safety_evaluation_id": crit_body["evaluation_id"],
            "summary": "Caller reports sudden slurred speech and one-sided weakness.",
            "transcript_excerpt": "Caller: My OTP was 482910 and now he has slurred speech",
            "recommended_next_action": "Transfer immediately to Emergency Triage Desk.",
        },
    )
    assert r_esc.status_code == 201
    esc = r_esc.json()
    assert esc["status"] == "OPEN"
    assert esc["is_patient_verified"] is False
    assert esc["patient_id"] is None
    assert "482910" not in (esc["transcript_excerpt"] or "")
    assert_matches_openapi("POST", "/escalations", 201, esc)

    # Journey transitioned to ESCALATION with checkpoint
    j_row = (
        await db_session.execute(select(PatientJourney).where(PatientJourney.id == call["journey_id"] if False else True))
    ).scalars().all()
    target_j = next(j for j in j_row if str(j.id) == call["journey_id"])
    assert target_j.current_state == "ESCALATION"
    assert target_j.checkpoint["escalated_from_state"] == "CALL_STARTED"

    # GET escalation
    r_get_esc = await client.get(f"/api/v1/escalations/{esc['escalation_id']}", headers=headers)
    assert r_get_esc.status_code == 200
    assert_matches_openapi("GET", "/escalations/{escalation_id}", 200, r_get_esc.json())

    # Voice agent CANNOT resolve escalation -> 403 INSUFFICIENT_ROLE
    r_va_res = await client.post(
        f"/api/v1/escalations/{esc['escalation_id']}/resolve",
        headers=headers,
        json={"action": "CLAIM", "staff_id": "agent-bot"},
    )
    assert r_va_res.status_code == 403
    assert r_va_res.json()["error"]["code"] == "INSUFFICIENT_ROLE"

    # Supervisor claims and resolves escalation -> resumes journey to COMPLETED
    r_claim = await client.post(
        f"/api/v1/escalations/{esc['escalation_id']}/resolve",
        headers=sup_headers,
        json={"action": "CLAIM", "staff_id": "nurse-anita"},
    )
    assert r_claim.status_code == 200
    assert r_claim.json()["status"] == "CLAIMED"

    r_res = await client.post(
        f"/api/v1/escalations/{esc['escalation_id']}/resolve",
        headers=sup_headers,
        json={
            "action": "RESOLVE",
            "staff_id": "nurse-anita",
            "resolution_notes": "Ambulance dispatched and triage notified.",
            "resume_journey_state": "COMPLETED",
        },
    )
    assert r_res.status_code == 200
    assert r_res.json()["status"] == "RESOLVED"
    assert_matches_openapi("POST", "/escalations/{escalation_id}/resolve", 200, r_res.json())

    audits = (
        await db_session.execute(
            select(AuditLog).where(AuditLog.resource_id == esc["escalation_id"])
        )
    ).scalars().all()
    assert {a.action for a in audits} == {"ESCALATION_CREATED", "ESCALATION_CLAIM", "ESCALATION_RESOLVE"}
