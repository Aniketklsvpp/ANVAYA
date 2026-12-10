"""Phase 16 HIS/EMR port, LocalDatabaseHISAdapter, and FhirR4HISAdapter MockTransport tests."""

from __future__ import annotations

import json
from datetime import date, timedelta
from uuid import uuid4

import httpx
import pytest

from app.core.config import Settings
from app.his.factory import build_his_adapter
from app.his.fhir_r4_adapter import FhirR4HISAdapter
from app.his.models import HISConflictError, HISPatient, HISUnauthorizedError, HISUnavailableError
from app.seed import BRANCH_BGR_ID, HOSPITAL_ID, PATIENT_RETURNING_ID, SLOT_RAO_1_ID
from app.tests.conftest import assert_matches_openapi, make_supervisor_headers

HOSPITAL_SECOND_ID = __import__("uuid").UUID("22222222-2222-2222-2222-222222222222")


@pytest.mark.parametrize("transient_status", [429, 502, 503, 504])
@pytest.mark.asyncio
async def test_fhir_retries_transient_http_statuses(transient_status: int) -> None:
    settings = Settings(
        app_env="test",
        his_fhir_base_url="https://his.example.invalid/fhir",
        his_fhir_auth_mode="none",
        his_max_retries=1,
    )
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(transient_status)
        return httpx.Response(200, json={"resourceType": "CapabilityStatement"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        adapter = FhirR4HISAdapter(settings, async_client=http_client)
        result = await adapter._request("GET", "metadata")

    assert result["resourceType"] == "CapabilityStatement"
    assert attempts == 2


@pytest.mark.asyncio
async def test_his_readiness_endpoint_and_local_db_adapter(client, test_settings: Settings, db_session):
    sup_headers = make_supervisor_headers(test_settings)
    r_ready = await client.get("/api/v1/his/readiness", headers=sup_headers)
    assert r_ready.status_code == 200
    assert_matches_openapi("GET", "/his/readiness", 200, r_ready.json())
    assert r_ready.json()["provider_mode"] == "mock_his"
    assert r_ready.json()["operational"] is True

    adapter = build_his_adapter(test_settings, db_session)
    found = await adapter.lookup_patient(hospital_id=HOSPITAL_ID, phone_number="+919876500001")
    assert found is not None
    assert found.external_id == str(PATIENT_RETURNING_ID)

    # Cross-hospital lookup returns None
    cross = await adapter.lookup_patient(hospital_id=HOSPITAL_SECOND_ID, phone_number="+919876500001")
    assert cross is None

    specs = await adapter.list_specialties(hospital_id=HOSPITAL_ID, branch_id=BRANCH_BGR_ID)
    assert len(specs) >= 1
    docs = await adapter.list_doctors(hospital_id=HOSPITAL_ID)
    assert len(docs) >= 1

    slots = await adapter.get_availability(
        hospital_id=HOSPITAL_ID,
        branch_id=BRANCH_BGR_ID,
        date_from=date.today(),
        date_to=date.today() + timedelta(days=5),
    )
    assert any(s.slot_id == str(SLOT_RAO_1_ID) for s in slots)


@pytest.mark.asyncio
async def test_fhir_r4_adapter_end_to_end_retries_and_slot_revalidation():
    fhir_settings = Settings(
        app_env="test",
        hospital_adapter_mode="fhir_r4",
        his_fhir_base_url="https://his.example.org/fhir",
        his_fhir_auth_mode="client_credentials",
        his_fhir_client_id="anvaya-client",
        his_fhir_client_secret="anvaya-secret",
        his_fhir_token_url="https://auth.example.org/oauth/token",
        his_max_retries=2,
    )

    state = {"slot_status": "free", "attempts": 0, "headers": [], "booked": 0}
    target_day = (date.today() + timedelta(days=1)).isoformat()

    def _handler(request: httpx.Request) -> httpx.Response:
        state["headers"].append(dict(request.headers))
        url = str(request.url)

        if url == "https://auth.example.org/oauth/token":
            return httpx.Response(200, json={"access_token": "fhir-oauth-token-123"})

        if request.headers.get("authorization") != "Bearer fhir-oauth-token-123":
            return httpx.Response(401, json={"issue": [{"diagnostics": "Invalid token"}]})

        if request.method == "GET" and url.endswith("/metadata"):
            return httpx.Response(200, json={"resourceType": "CapabilityStatement", "fhirVersion": "4.0.1"})

        if request.method == "GET" and "/Patient?" in url:
            return httpx.Response(
                200,
                json={
                    "resourceType": "Bundle",
                    "entry": [
                        {
                            "resource": {
                                "resourceType": "Patient",
                                "id": "fhir-pt-1",
                                "active": True,
                                "identifier": [{"value": "MRN-FHIR-1"}],
                                "name": [{"text": "Asha Kiran"}],
                                "gender": "female",
                                "birthDate": "1990-04-12",
                                "telecom": [{"system": "phone", "value": "+919845099887"}],
                            }
                        }
                    ],
                },
            )

        if request.method == "POST" and url.endswith("/Patient"):
            body = json.loads(request.content)
            return httpx.Response(201, json={**body, "id": "fhir-pt-new"})

        if request.method == "GET" and url.endswith("/Patient/fhir-pt-1"):
            return httpx.Response(
                200,
                json={
                    "resourceType": "Patient",
                    "id": "fhir-pt-1",
                    "active": True,
                    "name": [{"text": "Asha Kiran"}],
                    "telecom": [{"system": "phone", "value": "+919845099887"}],
                },
            )

        if request.method == "PUT" and url.endswith("/Patient/fhir-pt-1"):
            body = json.loads(request.content)
            return httpx.Response(200, json=body)

        if request.method == "GET" and "/HealthcareService" in url:
            return httpx.Response(
                200,
                json={
                    "resourceType": "Bundle",
                    "entry": [
                        {
                            "resource": {
                                "resourceType": "HealthcareService",
                                "id": "svc-cardio",
                                "name": "Cardiology",
                                "specialty": [{"coding": [{"code": "CARDIO", "display": "Cardiology"}]}],
                            }
                        }
                    ],
                },
            )

        if request.method == "GET" and "/PractitionerRole" in url:
            return httpx.Response(
                200,
                json={
                    "resourceType": "Bundle",
                    "entry": [
                        {
                            "resource": {
                                "resourceType": "PractitionerRole",
                                "id": "pr-1",
                                "active": True,
                                "practitioner": {"reference": "Practitioner/doc-1", "display": "Dr. Rao"},
                                "specialty": [{"coding": [{"code": "CARDIO", "display": "Cardiology"}]}],
                            }
                        }
                    ],
                },
            )

        if request.method == "GET" and url.endswith(f"/Slot?status=free&start=ge{target_day}"):
            state["attempts"] += 1
            if state["attempts"] == 1:
                # Transient outage should transparently retry and recover
                return httpx.Response(503, json={"issue": [{"diagnostics": "HIS busy"}]})
            return httpx.Response(
                200,
                json={
                    "resourceType": "Bundle",
                    "entry": [
                        {
                            "resource": {
                                "resourceType": "Slot",
                                "id": "slot-fhir-1",
                                "status": "free",
                                "start": f"{target_day}T10:00:00+05:30",
                                "end": f"{target_day}T10:20:00+05:30",
                                "schedule": {"reference": "Schedule/doc-1", "display": "Dr. Rao"},
                            }
                        }
                    ],
                },
            )

        if request.method == "GET" and url.endswith("/Slot/slot-fhir-1"):
            return httpx.Response(
                200,
                json={
                    "resourceType": "Slot",
                    "id": "slot-fhir-1",
                    "status": state["slot_status"],
                    "start": f"{target_day}T10:00:00+05:30",
                    "end": f"{target_day}T10:20:00+05:30",
                },
            )

        if request.method == "GET" and url.endswith("/Slot/slot-fhir-2"):
            return httpx.Response(
                200,
                json={
                    "resourceType": "Slot",
                    "id": "slot-fhir-2",
                    "status": "free",
                    "start": f"{target_day}T11:00:00+05:30",
                    "end": f"{target_day}T11:20:00+05:30",
                },
            )

        if request.method == "POST" and url.endswith("/Appointment"):
            state["booked"] += 1
            body = json.loads(request.content)
            return httpx.Response(201, json={**body, "id": "appt-fhir-1"})

        if request.method == "GET" and url.endswith("/Appointment/appt-fhir-1"):
            return httpx.Response(
                200,
                json={
                    "resourceType": "Appointment",
                    "id": "appt-fhir-1",
                    "status": "booked",
                    "start": f"{target_day}T10:00:00+05:30",
                    "end": f"{target_day}T10:20:00+05:30",
                    "slot": [{"reference": "Slot/slot-fhir-1"}],
                },
            )

        if request.method == "PUT" and url.endswith("/Appointment/appt-fhir-1"):
            body = json.loads(request.content)
            return httpx.Response(200, json=body)

        if request.method == "POST" and url.endswith("/Encounter"):
            return httpx.Response(201, json={"resourceType": "Encounter", "id": "enc-1"})

        return httpx.Response(404, json={"issue": [{"diagnostics": f"Unmocked {request.method} {url}"}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(_handler)) as http_client:
        fhir = FhirR4HISAdapter(fhir_settings, async_client=http_client)
        health = await fhir.health_check()
        assert health.operational is True

        pt = await fhir.lookup_patient(hospital_id=HOSPITAL_ID, phone_number="+919845099887")
        assert pt is not None and pt.mrn == "MRN-FHIR-1"

        created_pt = await fhir.register_patient(
            hospital_id=HOSPITAL_ID,
            branch_id=BRANCH_BGR_ID,
            patient=HISPatient(
                external_id="",
                mrn="MRN-NEW-1",
                full_name="Karthik",
                date_of_birth=date(1992, 5, 1),
                gender="MALE",
                phone_number="+919800011223",
            ),
        )
        assert created_pt.external_id == "fhir-pt-new"

        updated_pt = await fhir.update_demographics(
            hospital_id=HOSPITAL_ID,
            external_patient_id="fhir-pt-1",
            email="asha@example.org",
        )
        assert updated_pt.email == "asha@example.org"
        assert await fhir.verify_patient_status(hospital_id=HOSPITAL_ID, external_patient_id="fhir-pt-1") is True

        assert (await fhir.list_specialties(hospital_id=HOSPITAL_ID))[0].code == "CARDIO"
        assert (await fhir.list_doctors(hospital_id=HOSPITAL_ID))[0].full_name == "Dr. Rao"

        # Availability retries past 503 and returns slot
        slots = await fhir.get_availability(
            hospital_id=HOSPITAL_ID,
            branch_id=BRANCH_BGR_ID,
            date_from=date.fromisoformat(target_day),
            date_to=date.fromisoformat(target_day),
        )
        assert state["attempts"] == 2
        assert len(slots) == 1

        # Conflict check during mandatory slot revalidation prevents POST /Appointment
        state["slot_status"] = "busy"
        with pytest.raises(HISConflictError):
            await fhir.book_appointment(
                hospital_id=HOSPITAL_ID,
                branch_id=BRANCH_BGR_ID,
                patient_id="fhir-pt-1",
                slot_id="slot-fhir-1",
                consultation_type="IN_PERSON",
            )
        assert state["booked"] == 0

        # Free slot succeeds + reschedules + cancels + syncs Encounter
        state["slot_status"] = "free"
        appt = await fhir.book_appointment(
            hospital_id=HOSPITAL_ID,
            branch_id=BRANCH_BGR_ID,
            patient_id="fhir-pt-1",
            slot_id="slot-fhir-1",
            consultation_type="IN_PERSON",
            idempotency_key="idem-1234",
        )
        assert appt.appointment_id == "appt-fhir-1"
        assert state["booked"] == 1

        resched = await fhir.reschedule_appointment(
            hospital_id=HOSPITAL_ID,
            appointment_id="appt-fhir-1",
            new_slot_id="slot-fhir-2",
        )
        assert resched.slot_id == "slot-fhir-2"

        cancelled = await fhir.cancel_appointment(
            hospital_id=HOSPITAL_ID,
            appointment_id="appt-fhir-1",
            reason="Patient requested",
        )
        assert cancelled.status == "CANCELLED"
        assert await fhir.sync_journey_checkpoint(
            hospital_id=HOSPITAL_ID,
            journey_id=uuid4(),
            patient_id=None,
            journey_state="COMPLETED",
        )
        assert all("x-correlation-id" in h for h in state["headers"] if "authorization" in h)

    # Auth failure and exhausted outage behavior
    bad_auth_settings = Settings(
        app_env="test",
        hospital_adapter_mode="fhir_r4",
        his_fhir_base_url="https://his.example.org/fhir",
        his_fhir_auth_mode="bearer",
        his_fhir_bearer_token="bad-token",
        his_max_retries=1,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(401))) as bad_http:
        bad_fhir = FhirR4HISAdapter(bad_auth_settings, async_client=bad_http)
        with pytest.raises(HISUnauthorizedError):
            await bad_fhir.list_doctors(hospital_id=HOSPITAL_ID)

    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(503))) as down_http:
        down_fhir = FhirR4HISAdapter(bad_auth_settings, async_client=down_http)
        with pytest.raises(HISUnavailableError):
            await down_fhir.list_doctors(hospital_id=HOSPITAL_ID)
