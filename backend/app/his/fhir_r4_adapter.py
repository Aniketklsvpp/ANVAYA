"""HL7 FHIR R4 HTTP adapter with retry, auth modes, resource mapping, and slot revalidation."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx

from app.core.config import Settings
from app.core.logging import request_id_ctx
from app.his.models import (
    HISAdapterError,
    HISAppointment,
    HISConflictError,
    HISDoctor,
    HISNotFoundError,
    HISPatient,
    HISProviderHealth,
    HISSlot,
    HISSpecialty,
    HISUnauthorizedError,
    HISUnavailableError,
)

logger = logging.getLogger("anvaya.his.fhir")

_RETRYABLE_STATUS_CODES = {429, 502, 503, 504}


class FhirR4HISAdapter:
    """Practical HL7 FHIR R4 client mapping Patient, PractitionerRole, Schedule, Slot, Appointment & Encounter."""

    adapter_name = "fhir_r4"

    def __init__(
        self,
        settings: Settings,
        *,
        async_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._base_url = settings.his_fhir_base_url.strip().rstrip("/")
        self._auth_mode = settings.his_fhir_auth_mode.strip().lower()
        self._timeout = settings.his_timeout_seconds
        self._max_retries = max(0, settings.his_max_retries)
        self._injected_client = async_client
        self._oauth_token: str | None = None

    def is_configured(self) -> bool:
        if not self._base_url:
            return False
        if self._auth_mode == "bearer":
            return bool(self._settings.his_fhir_bearer_token.strip())
        if self._auth_mode == "client_credentials":
            return bool(
                self._settings.his_fhir_client_id.strip()
                and self._settings.his_fhir_client_secret.strip()
                and self._settings.his_fhir_token_url.strip()
            )
        return self._auth_mode == "none"

    async def _resolve_headers(self, hospital_id: UUID | None = None) -> dict[str, str]:
        headers: dict[str, str] = {
            "Accept": "application/fhir+json, application/json",
            "Content-Type": "application/fhir+json",
            "X-Correlation-ID": request_id_ctx.get() or str(uuid4()),
        }
        if hospital_id is not None:
            headers["X-Hospital-ID"] = str(hospital_id)
        if self._auth_mode == "bearer":
            token = self._settings.his_fhir_bearer_token.strip()
            if not token:
                raise HISUnauthorizedError("FHIR bearer token is not configured.")
            headers["Authorization"] = f"Bearer {token}"
        elif self._auth_mode == "client_credentials":
            if self._oauth_token is None:
                self._oauth_token = await self._fetch_client_credentials_token()
            headers["Authorization"] = f"Bearer {self._oauth_token}"
        return headers

    async def _fetch_client_credentials_token(self) -> str:
        token_url = self._settings.his_fhir_token_url.strip()
        if not token_url:
            raise HISUnauthorizedError("FHIR OAuth token URL is not configured.")
        client = self._injected_client or httpx.AsyncClient(timeout=self._timeout)
        owns_client = self._injected_client is None
        try:
            resp = await client.post(
                token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._settings.his_fhir_client_id,
                    "client_secret": self._settings.his_fhir_client_secret,
                },
            )
            if resp.status_code in {401, 403}:
                raise HISUnauthorizedError("FHIR OAuth client credentials rejected.")
            if resp.status_code >= 400:
                raise HISUnavailableError(f"FHIR OAuth token endpoint HTTP {resp.status_code}.")
            token = resp.json().get("access_token")
            if not isinstance(token, str) or not token:
                raise HISUnauthorizedError("FHIR OAuth token response missing access_token.")
            return token
        except httpx.HTTPError as exc:
            raise HISUnavailableError(f"FHIR OAuth connection failed: {type(exc).__name__}") from exc
        finally:
            if owns_client:
                await client.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        hospital_id: UUID | None = None,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not self._base_url:
            raise HISUnavailableError("FHIR R4 base URL is not configured.")
        url = f"{self._base_url}/{path.lstrip('/')}"
        headers = await self._resolve_headers(hospital_id)

        client = self._injected_client or httpx.AsyncClient(timeout=self._timeout)
        owns_client = self._injected_client is None
        try:
            for attempt in range(self._max_retries + 1):
                try:
                    resp = await client.request(method, url, headers=headers, params=params, json=json_body)
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    if attempt < self._max_retries:
                        await asyncio.sleep(0.05 * (attempt + 1))
                        continue
                    logger.warning("fhir_request_unavailable: %s", type(exc).__name__)
                    raise HISUnavailableError(f"FHIR R4 server unreachable ({type(exc).__name__}).") from exc

                if resp.status_code in {401, 403}:
                    raise HISUnauthorizedError(f"FHIR R4 authentication/authorization failed ({resp.status_code}).")
                if resp.status_code == 404:
                    raise HISNotFoundError("Requested FHIR R4 resource not found.")
                if resp.status_code == 409:
                    raise HISConflictError("SLOT_UNAVAILABLE", "FHIR R4 appointment slot conflict.")
                if resp.status_code in _RETRYABLE_STATUS_CODES:
                    if attempt < self._max_retries:
                        await asyncio.sleep(0.05 * (attempt + 1))
                        continue
                    raise HISUnavailableError(f"FHIR R4 service unavailable (HTTP {resp.status_code}).")
                if resp.status_code >= 400:
                    raise HISUnavailableError(f"Unexpected FHIR R4 error (HTTP {resp.status_code}).")

                try:
                    data = resp.json()
                except ValueError as exc:
                    raise HISUnavailableError("FHIR R4 returned invalid JSON.") from exc
                if not isinstance(data, dict):
                    raise HISUnavailableError("FHIR R4 returned unexpected response shape.")
                return data
            raise HISUnavailableError("FHIR R4 request retries exhausted.")
        finally:
            if owns_client:
                await client.aclose()

    @staticmethod
    def _bundle_entries(payload: dict[str, Any]) -> list[dict[str, Any]]:
        if payload.get("resourceType") != "Bundle":
            return [payload] if "resourceType" in payload else []
        entries = payload.get("entry") or []
        return [e["resource"] for e in entries if isinstance(e, dict) and isinstance(e.get("resource"), dict)]

    async def health_check(self) -> HISProviderHealth:
        if not self.is_configured():
            return HISProviderHealth(
                provider_mode="fhir_r4",
                configured=False,
                operational=False,
                fhir_base_url_configured=bool(self._base_url),
                detail="FHIR R4 base URL or auth credentials not configured.",
            )
        try:
            meta = await self._request("GET", "/metadata")
            ok = meta.get("resourceType") == "CapabilityStatement"
            return HISProviderHealth(
                provider_mode="fhir_r4",
                configured=True,
                operational=ok,
                fhir_base_url_configured=True,
                detail="FHIR R4 CapabilityStatement verified." if ok else "Unexpected metadata payload.",
            )
        except (HISAdapterError, httpx.HTTPError, ValueError) as exc:
            return HISProviderHealth(
                provider_mode="fhir_r4",
                configured=True,
                operational=False,
                fhir_base_url_configured=True,
                detail=f"FHIR R4 unreachable: {exc}",
            )

    @staticmethod
    def _map_fhir_patient(res: dict[str, Any]) -> HISPatient:
        names = res.get("name") or [{}]
        first_name = names[0] if names else {}
        full_name = str(
            first_name.get("text")
            or " ".join(first_name.get("given") or []) + f" {first_name.get('family', '')}"
        ).strip()
        mrn = str(res.get("id", ""))
        for ident in res.get("identifier") or []:
            if isinstance(ident, dict) and ident.get("value"):
                mrn = str(ident["value"])
                break
        phone = ""
        email = None
        for tc in res.get("telecom") or []:
            if not isinstance(tc, dict):
                continue
            if tc.get("system") == "phone" and tc.get("value"):
                phone = str(tc["value"])
            elif tc.get("system") == "email" and tc.get("value"):
                email = str(tc["value"])
        dob_raw = str(res.get("birthDate") or "1990-01-01")
        return HISPatient(
            external_id=str(res.get("id", mrn)),
            mrn=mrn,
            full_name=full_name or "FHIR Patient",
            date_of_birth=date.fromisoformat(dob_raw[:10]),
            gender=str(res.get("gender") or "OTHER").upper(),
            phone_number=phone,
            email=email,
        )

    async def lookup_patient(
        self,
        *,
        hospital_id: UUID,
        phone_number: str | None = None,
        mrn: str | None = None,
    ) -> HISPatient | None:
        params: dict[str, Any] = {"organization": str(hospital_id)}
        if phone_number:
            params["telecom"] = phone_number.strip()
        elif mrn:
            params["identifier"] = mrn.strip()
        else:
            return None
        bundle = await self._request("GET", "/Patient", hospital_id=hospital_id, params=params)
        resources = self._bundle_entries(bundle)
        if not resources:
            return None
        return self._map_fhir_patient(resources[0])

    async def register_patient(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        patient: HISPatient,
    ) -> HISPatient:
        telecoms: list[dict[str, str]] = [{"system": "phone", "value": patient.phone_number}]
        if patient.email:
            telecoms.append({"system": "email", "value": patient.email})
        fhir_body: dict[str, Any] = {
            "resourceType": "Patient",
            "identifier": [{"system": "urn:anvaya:mrn", "value": patient.mrn}],
            "managingOrganization": {"reference": f"Organization/{hospital_id}"},
            "name": [{"text": patient.full_name}],
            "gender": patient.gender.lower(),
            "birthDate": patient.date_of_birth.isoformat(),
            "telecom": telecoms,
        }
        created = await self._request("POST", "/Patient", hospital_id=hospital_id, json_body=fhir_body)
        return self._map_fhir_patient(created)

    async def update_demographics(
        self,
        *,
        hospital_id: UUID,
        external_patient_id: str,
        phone_number: str | None = None,
        email: str | None = None,
        preferred_language: str | None = None,
    ) -> HISPatient:
        existing = await self._request(
            "GET", f"/Patient/{external_patient_id}", hospital_id=hospital_id
        )
        telecom = list(existing.get("telecom") or [])
        if phone_number:
            telecom = [t for t in telecom if t.get("system") != "phone"]
            telecom.append({"system": "phone", "value": phone_number})
        if email is not None:
            telecom = [t for t in telecom if t.get("system") != "email"]
            telecom.append({"system": "email", "value": email})
        existing["telecom"] = telecom
        updated = await self._request(
            "PUT",
            f"/Patient/{external_patient_id}",
            hospital_id=hospital_id,
            json_body=existing,
        )
        return self._map_fhir_patient(updated)

    async def verify_patient_status(
        self,
        *,
        hospital_id: UUID,
        external_patient_id: str,
    ) -> bool:
        try:
            res = await self._request("GET", f"/Patient/{external_patient_id}", hospital_id=hospital_id)
            return bool(res.get("active", True))
        except HISNotFoundError:
            return False

    async def list_specialties(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None = None,
    ) -> list[HISSpecialty]:
        params: dict[str, Any] = {"organization": str(hospital_id)}
        if branch_id is not None:
            params["location"] = str(branch_id)
        bundle = await self._request("GET", "/HealthcareService", hospital_id=hospital_id, params=params)
        items: list[HISSpecialty] = []
        for res in self._bundle_entries(bundle):
            spec_list = res.get("specialty") or [{}]
            coding = (spec_list[0].get("coding") or [{}])[0] if spec_list else {}
            items.append(
                HISSpecialty(
                    external_id=str(res.get("id", "")),
                    code=str(coding.get("code") or res.get("id", "GENERAL")),
                    name=str(res.get("name") or coding.get("display") or "Department"),
                    description=res.get("comment"),
                )
            )
        return items

    async def list_doctors(
        self,
        *,
        hospital_id: UUID,
        specialty_code: str | None = None,
    ) -> list[HISDoctor]:
        params: dict[str, Any] = {"organization": str(hospital_id)}
        if specialty_code:
            params["specialty"] = specialty_code
        bundle = await self._request("GET", "/PractitionerRole", hospital_id=hospital_id, params=params)
        doctors: list[HISDoctor] = []
        for res in self._bundle_entries(bundle):
            prac = res.get("practitioner") or {}
            spec = (res.get("specialty") or [{}])[0]
            coding = (spec.get("coding") or [{}])[0]
            doctors.append(
                HISDoctor(
                    external_id=str(prac.get("reference", "").split("/")[-1] or res.get("id", "")),
                    full_name=str(prac.get("display") or "Clinician"),
                    specialty_code=str(coding.get("code") or "GENMED"),
                    specialty_name=str(coding.get("display") or "General Medicine"),
                    accepting_new_patients=bool(res.get("active", True)),
                )
            )
        return doctors

    async def get_availability(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        date_from: date,
        date_to: date,
        doctor_id: str | None = None,
    ) -> list[HISSlot]:
        params: dict[str, Any] = {
            "status": "free",
            "start": f"ge{date_from.isoformat()}",
        }
        if doctor_id:
            params["schedule.actor"] = f"Practitioner/{doctor_id}"
        bundle = await self._request("GET", "/Slot", hospital_id=hospital_id, params=params)
        slots: list[HISSlot] = []
        for res in self._bundle_entries(bundle):
            start_s = str(res.get("start") or "")
            end_s = str(res.get("end") or "")
            if not start_s or not end_s:
                continue
            start_dt = datetime.fromisoformat(start_s)
            end_dt = datetime.fromisoformat(end_s)
            if not (date_from <= start_dt.date() <= date_to):
                continue
            ext_meta = res.get("serviceType") or [{}]
            c_type = str(((ext_meta[0].get("coding") or [{}])[0]).get("code") or "IN_PERSON")
            slots.append(
                HISSlot(
                    slot_id=str(res["id"]),
                    doctor_id=str(res.get("schedule", {}).get("reference", "").split("/")[-1] or ""),
                    doctor_name=str(res.get("schedule", {}).get("display") or "Clinician"),
                    specialty_name=str((res.get("specialty") or [{}])[0].get("text") or "Consultation"),
                    start_time=start_dt,
                    end_time=end_dt,
                    consultation_type=c_type,
                    available=res.get("status") == "free",
                    branch_id=str(branch_id) if branch_id else None,
                )
            )
        return slots

    async def get_appointments(
        self,
        *,
        hospital_id: UUID,
        patient_id: str,
    ) -> list[HISAppointment]:
        bundle = await self._request(
            "GET",
            "/Appointment",
            hospital_id=hospital_id,
            params={"patient": f"Patient/{patient_id}"},
        )
        return [self._map_fhir_appointment(res, patient_id=patient_id) for res in self._bundle_entries(bundle)]

    @staticmethod
    def _map_fhir_appointment(res: dict[str, Any], *, patient_id: str = "") -> HISAppointment:
        start_s = str(res.get("start") or datetime.now(UTC).isoformat())
        end_s = str(res.get("end") or start_s)
        slot_ref = ""
        if res.get("slot"):
            slot_ref = str((res["slot"][0] or {}).get("reference", "")).split("/")[-1]
        return HISAppointment(
            appointment_id=str(res.get("id", "")),
            booking_reference=str(
                (res.get("identifier") or [{}])[0].get("value") or f"FHIR-{res.get('id', '')}"
            ),
            patient_id=patient_id,
            doctor_id="",
            slot_id=slot_ref,
            status=str(res.get("status") or "booked").upper(),
            start_time=datetime.fromisoformat(start_s),
            end_time=datetime.fromisoformat(end_s),
            consultation_type="IN_PERSON",
        )

    async def book_appointment(
        self,
        *,
        hospital_id: UUID,
        branch_id: UUID | None,
        patient_id: str,
        slot_id: str,
        consultation_type: str,
        visit_reason: str | None = None,
        idempotency_key: str | None = None,
    ) -> HISAppointment:
        # Mandatory FHIR slot revalidation BEFORE committing booking
        slot_res = await self._request("GET", f"/Slot/{slot_id}", hospital_id=hospital_id)
        if slot_res.get("status") != "free":
            raise HISConflictError("SLOT_UNAVAILABLE", "FHIR Slot is no longer free during revalidation.")

        appt_payload = {
            "resourceType": "Appointment",
            "status": "booked",
            "slot": [{"reference": f"Slot/{slot_id}"}],
            "start": slot_res.get("start"),
            "end": slot_res.get("end"),
            "comment": visit_reason or f"Consultation ({consultation_type})",
            "participant": [
                {"actor": {"reference": f"Patient/{patient_id}"}, "status": "accepted"},
            ],
        }
        if idempotency_key:
            appt_payload["identifier"] = [{"system": "urn:anvaya:idem", "value": idempotency_key}]
        created = await self._request("POST", "/Appointment", hospital_id=hospital_id, json_body=appt_payload)
        return self._map_fhir_appointment(created, patient_id=patient_id)

    async def cancel_appointment(
        self,
        *,
        hospital_id: UUID,
        appointment_id: str,
        reason: str | None = None,
    ) -> HISAppointment:
        existing = await self._request("GET", f"/Appointment/{appointment_id}", hospital_id=hospital_id)
        existing["status"] = "cancelled"
        if reason:
            existing["cancelationReason"] = {"text": reason}
        updated = await self._request(
            "PUT", f"/Appointment/{appointment_id}", hospital_id=hospital_id, json_body=existing
        )
        return self._map_fhir_appointment(updated)

    async def reschedule_appointment(
        self,
        *,
        hospital_id: UUID,
        appointment_id: str,
        new_slot_id: str,
        reason: str | None = None,
    ) -> HISAppointment:
        new_slot = await self._request("GET", f"/Slot/{new_slot_id}", hospital_id=hospital_id)
        if new_slot.get("status") != "free":
            raise HISConflictError("SLOT_UNAVAILABLE", "Target FHIR Slot is no longer free.")
        existing = await self._request("GET", f"/Appointment/{appointment_id}", hospital_id=hospital_id)
        existing["slot"] = [{"reference": f"Slot/{new_slot_id}"}]
        existing["start"] = new_slot.get("start")
        existing["end"] = new_slot.get("end")
        updated = await self._request(
            "PUT", f"/Appointment/{appointment_id}", hospital_id=hospital_id, json_body=existing
        )
        return self._map_fhir_appointment(updated)

    async def get_appointment_status(
        self,
        *,
        hospital_id: UUID,
        appointment_id: str,
    ) -> HISAppointment:
        res = await self._request("GET", f"/Appointment/{appointment_id}", hospital_id=hospital_id)
        return self._map_fhir_appointment(res)

    async def sync_journey_checkpoint(
        self,
        *,
        hospital_id: UUID,
        journey_id: UUID,
        patient_id: UUID | None,
        journey_state: str,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        encounter_payload: dict[str, Any] = {
            "resourceType": "Encounter",
            "status": "finished" if journey_state == "COMPLETED" else "in-progress",
            "class": {"code": "AMB"},
            "identifier": [{"system": "urn:anvaya:journey", "value": str(journey_id)}],
        }
        if patient_id is not None:
            encounter_payload["subject"] = {"reference": f"Patient/{patient_id}"}
        await self._request("POST", "/Encounter", hospital_id=hospital_id, json_body=encounter_payload)
        return True
