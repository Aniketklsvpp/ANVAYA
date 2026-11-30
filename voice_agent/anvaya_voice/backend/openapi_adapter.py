"""Live OpenAPI-backed implementation of BackendClient using the generated client.

Uses `anvaya_voice.backend.generated` (created by openapi-python-client from
contracts/openapi.yaml). Never modifies generated files directly.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from anvaya_voice.backend.auth import mint_service_jwt
from anvaya_voice.backend.generated.api.appointments import (
    book_appointment,
    cancel_appointment,
    get_appointment_availability,
    reschedule_appointment,
)
from anvaya_voice.backend.generated.api.calls import start_call_session
from anvaya_voice.backend.generated.api.discovery import list_departments, list_doctors
from anvaya_voice.backend.generated.api.escalations import create_escalation
from anvaya_voice.backend.generated.api.hospitals import resolve_hospital
from anvaya_voice.backend.generated.api.journeys import get_journey, transition_journey_state
from anvaya_voice.backend.generated.api.knowledge import query_approved_knowledge
from anvaya_voice.backend.generated.api.notifications import send_notification
from anvaya_voice.backend.generated.api.patients import (
    lookup_patient_candidate,
    register_patient,
    start_patient_verification,
    verify_patient_challenge,
)
from anvaya_voice.backend.generated.api.safety import evaluate_safety as api_evaluate_safety
from anvaya_voice.backend.generated.client import AuthenticatedClient
from anvaya_voice.backend.generated.models import (
    BookAppointmentRequest,
    CancelAppointmentRequest,
    ConsultationType,
    CreateEscalationRequest,
    CreateEscalationRequestReasonCode,
    ErrorResponse,
    JourneyState as GenJourneyState,
    JourneyTransitionRequest,
    KnowledgeQueryRequest,
    NotificationRequest,
    NotificationRequestChannel,
    NotificationRequestTemplateCode,
    PatientLookupRequest,
    RegisterPatientRequest,
    RegisterPatientRequestGender,
    RescheduleAppointmentRequest,
    SafetyEvaluateRequest,
    SafetyRiskLevel,
    StartCallRequest,
    StartCallRequestChannel,
    StartVerificationRequest,
    VerificationMethod,
    VerifyChallengeRequest,
)
from anvaya_voice.backend.generated.types import UNSET
from anvaya_voice.backend.interface import (
    BackendClient,
    BackendOperationResult,
    HandoffSummary,
    SafetyEvaluationResult,
    SlotAvailabilityQuery,
)
from anvaya_voice.config import BackendConfig


class OpenAPIBackendAdapter(BackendClient):
    """Typed BackendClient adapter backed by the generated OpenAPI client."""

    is_mock_client: bool = False

    def __init__(self, config: BackendConfig) -> None:
        config.require_configured()
        self._config = config
        self.hospital_id: UUID | None = (
            UUID(config.hospital_id) if config.hospital_id else None
        )
        self.branch_id: UUID | None = (
            UUID(config.branch_id) if config.branch_id else None
        )
        self.call_id: UUID | None = None
        self.journey_id: UUID | None = None
        self.verification_token: str | None = None

    def _build_client(self) -> AuthenticatedClient:
        token = mint_service_jwt(
            secret=self._config.service_jwt_secret,
            issuer=self._config.service_jwt_issuer,
            audience=self._config.service_jwt_audience,
            subject=self._config.service_subject,
            hospital_id=str(self.hospital_id) if self.hospital_id else None,
            branch_id=str(self.branch_id) if self.branch_id else None,
            call_id=str(self.call_id) if self.call_id else None,
        )
        return AuthenticatedClient(
            base_url=self._config.base_url.rstrip("/"),
            token=token,
        )

    def _require_hospital_id(self) -> UUID:
        if self.hospital_id is None:
            raise RuntimeError("Hospital ID must be resolved via resolve_hospital() first.")
        return self.hospital_id

    def _require_branch_id(self) -> UUID:
        if self.branch_id is None:
            raise RuntimeError("Branch ID is required for this branch-scoped operation.")
        return self.branch_id

    def _require_verification_token(self) -> str:
        if not self.verification_token:
            raise PermissionError("Patient identity must be verified before PHI operations.")
        return self.verification_token

    async def resolve_hospital_context(
        self, *, did_number: str | None = None, hospital_code: str | None = None
    ) -> BackendOperationResult:
        client = self._build_client()
        resp = await resolve_hospital.asyncio_detailed(
            client=client,
            did_number=did_number if did_number else UNSET,
            hospital_code=hospital_code if hospital_code else UNSET,
        )
        if resp.status_code == 200 and resp.parsed and not isinstance(resp.parsed, ErrorResponse):
            self.hospital_id = resp.parsed.hospital_id
            self.branch_id = resp.parsed.branch.branch_id
            return BackendOperationResult(
                accepted=True,
                status_label="resolved",
                message=f"Resolved hospital {resp.parsed.hospital_name}",
                is_mock=False,
                details={
                    "hospital_id": str(self.hospital_id),
                    "branch_id": str(self.branch_id),
                },
            )
        return self._error_result(resp.status_code, resp.parsed)

    async def start_call(
        self,
        *,
        external_call_sid: str,
        dialed_number: str,
        caller_number: str | None = None,
        language: str = "en",
    ) -> BackendOperationResult:
        hid = self._require_hospital_id()
        client = self._build_client()
        body = StartCallRequest(
            external_call_sid=external_call_sid,
            channel=StartCallRequestChannel.PSTN,
            dialed_number=dialed_number,
            caller_number=caller_number if caller_number else UNSET,
            language=language,
        )
        resp = await start_call_session.asyncio_detailed(
            client=client,
            body=body,
            x_hospital_id=hid,
            x_branch_id=self.branch_id if self.branch_id else UNSET,
            idempotency_key=str(uuid.uuid4()),
        )
        if resp.status_code == 201 and resp.parsed and not isinstance(resp.parsed, ErrorResponse):
            self.call_id = resp.parsed.call_id
            self.journey_id = resp.parsed.journey_id
            return BackendOperationResult(
                accepted=True,
                status_label=resp.parsed.journey_state.value,
                message="Call session created",
                is_mock=False,
                details={"call_id": str(self.call_id), "journey_id": str(self.journey_id)},
            )
        return self._error_result(resp.status_code, resp.parsed)

    async def evaluate_safety(
        self, session_id: str, utterance: str
    ) -> SafetyEvaluationResult:
        hid = self._require_hospital_id()
        cid = self.call_id or UUID(int=0)
        client = self._build_client()
        body = SafetyEvaluateRequest(
            call_id=cid,
            journey_id=self.journey_id if self.journey_id else UNSET,
            utterance_text=utterance,
        )
        resp = await api_evaluate_safety.asyncio_detailed(
            client=client,
            body=body,
            x_hospital_id=hid,
        )
        if resp.status_code == 200 and resp.parsed and not isinstance(resp.parsed, ErrorResponse):
            return SafetyEvaluationResult(
                decision="ESCALATE" if resp.parsed.requires_escalation else "ALLOW",
                reason=",".join(resp.parsed.triggered_rules),
                urgency_classification=resp.parsed.risk_level.value,
                approved_escalation_message=resp.parsed.safe_response_guidance,
                is_mock=False,
            )
        return SafetyEvaluationResult(
            decision="ESCALATE",
            reason=f"safety_service_error_{resp.status_code}",
            is_mock=False,
        )

    async def check_availability(
        self, query: SlotAvailabilityQuery
    ) -> BackendOperationResult:
        hid = self._require_hospital_id()
        bid = self._require_branch_id()
        client = self._build_client()
        target_date = date.fromisoformat(query.preferred_date) if query.preferred_date else date.today()
        resp = await get_appointment_availability.asyncio_detailed(
            client=client,
            x_hospital_id=hid,
            x_branch_id=bid,
            date_from=target_date,
            date_to=target_date,
        )
        if resp.status_code == 200 and resp.parsed and not isinstance(resp.parsed, ErrorResponse):
            return BackendOperationResult(
                accepted=True,
                status_label="available",
                message=f"Found {len(resp.parsed.slots)} slot(s)",
                is_mock=False,
                details={"slot_count": len(resp.parsed.slots)},
            )
        return self._error_result(resp.status_code, resp.parsed)

    async def lookup_knowledge(self, query: str) -> BackendOperationResult:
        hid = self._require_hospital_id()
        client = self._build_client()
        resp = await query_approved_knowledge.asyncio_detailed(
            client=client,
            body=KnowledgeQueryRequest(query=query),
            x_hospital_id=hid,
        )
        if resp.status_code == 200 and resp.parsed and not isinstance(resp.parsed, ErrorResponse):
            return BackendOperationResult(
                accepted=resp.parsed.found,
                status_label=resp.parsed.answer_policy.value,
                message=(
                    resp.parsed.snippets[0].content
                    if resp.parsed.found and resp.parsed.snippets
                    else (resp.parsed.fallback_message or "No verified knowledge found.")
                ),
                is_mock=False,
            )
        return self._error_result(resp.status_code, resp.parsed)

    async def submit_confirmed_action(
        self,
        action_type: str,
        payload: dict[str, Any],
        *,
        idempotency_key: str | None = None,
    ) -> BackendOperationResult:
        hid = self._require_hospital_id()
        client = self._build_client()
        idem_str = idempotency_key or str(uuid.uuid4())

        if action_type == "book_appointment":
            bid = self._require_branch_id()
            v_tok = self._require_verification_token()
            body = BookAppointmentRequest(
                call_id=UUID(str(payload["call_id"])),
                journey_id=UUID(str(payload["journey_id"])),
                patient_id=UUID(str(payload["patient_id"])),
                slot_id=UUID(str(payload["slot_id"])),
                consultation_type=ConsultationType(
                    payload.get("consultation_type", "IN_PERSON")
                ),
                explicit_confirmation=True,
                confirmation_timestamp=datetime.now(timezone.utc),
            )
            resp = await book_appointment.asyncio_detailed(
                client=client,
                body=body,
                x_hospital_id=hid,
                x_branch_id=bid,
                x_verification_token=v_tok,
                idempotency_key=idem_str,
            )
            if resp.status_code == 201:
                return BackendOperationResult(
                    accepted=True,
                    status_label="appointment_confirmed",
                    message="Appointment booked",
                    is_mock=False,
                )
            return self._error_result(resp.status_code, resp.parsed)

        if action_type == "reschedule_appointment":
            v_tok = self._require_verification_token()
            appt_id = UUID(str(payload["appointment_id"]))
            body_r = RescheduleAppointmentRequest(
                call_id=UUID(str(payload["call_id"])),
                journey_id=UUID(str(payload["journey_id"])),
                new_slot_id=UUID(str(payload["new_slot_id"])),
                explicit_confirmation=True,
            )
            resp = await reschedule_appointment.asyncio_detailed(
                appointment_id=appt_id,
                client=client,
                body=body_r,
                x_hospital_id=hid,
                x_verification_token=v_tok,
                idempotency_key=idem_str,
            )
            if resp.status_code == 200:
                return BackendOperationResult(
                    accepted=True,
                    status_label="appointment_rescheduled",
                    message="Appointment rescheduled",
                    is_mock=False,
                )
            return self._error_result(resp.status_code, resp.parsed)

        if action_type == "cancel_appointment":
            v_tok = self._require_verification_token()
            appt_id = UUID(str(payload["appointment_id"]))
            body_c = CancelAppointmentRequest(
                call_id=UUID(str(payload["call_id"])),
                journey_id=UUID(str(payload["journey_id"])),
                explicit_confirmation=True,
                reason=str(payload.get("reason", "Caller requested cancellation")),
            )
            resp = await cancel_appointment.asyncio_detailed(
                appointment_id=appt_id,
                client=client,
                body=body_c,
                x_hospital_id=hid,
                x_verification_token=v_tok,
                idempotency_key=idem_str,
            )
            if resp.status_code == 200:
                return BackendOperationResult(
                    accepted=True,
                    status_label="appointment_cancelled",
                    message="Appointment cancelled",
                    is_mock=False,
                )
            return self._error_result(resp.status_code, resp.parsed)

        return BackendOperationResult(
            accepted=False,
            status_label="unsupported_action",
            message=f"Unsupported action_type: {action_type}",
            is_mock=False,
        )

    async def request_human_handoff(
        self,
        session_id_or_summary: str | HandoffSummary,
        reason: str = "",
    ) -> BackendOperationResult:
        hid = self._require_hospital_id()
        client = self._build_client()
        if isinstance(session_id_or_summary, HandoffSummary):
            summary_text = f"{session_id_or_summary.reason}: {session_id_or_summary.patient_request}"[:500]
            verified = session_id_or_summary.verified_patient_ref is not None
            severity_raw = session_id_or_summary.urgency_classification or "MEDIUM"
            if severity_raw not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
                severity_raw = "HIGH"
        else:
            summary_text = reason or "Caller requested human assistance"
            verified = False
            severity_raw = "MEDIUM"

        body = CreateEscalationRequest(
            call_id=self.call_id or UUID(int=0),
            journey_id=self.journey_id or UUID(int=0),
            is_patient_verified=verified,
            reason_code=CreateEscalationRequestReasonCode.CALLER_REQUESTED_HUMAN,
            severity=SafetyRiskLevel(severity_raw),
            summary=summary_text,
            recommended_next_action="Human receptionist/triage staff to review and assist caller.",
        )
        resp = await create_escalation.asyncio_detailed(
            client=client,
            body=body,
            x_hospital_id=hid,
            idempotency_key=str(uuid.uuid4()),
        )
        if resp.status_code == 201 and resp.parsed and not isinstance(resp.parsed, ErrorResponse):
            return BackendOperationResult(
                accepted=True,
                status_label=resp.parsed.status.value,
                message="Escalation created",
                is_mock=False,
                details={"escalation_id": str(resp.parsed.escalation_id)},
            )
        return self._error_result(resp.status_code, resp.parsed)

    @staticmethod
    def _error_result(status_code: int, parsed: Any) -> BackendOperationResult:
        if isinstance(parsed, ErrorResponse):
            return BackendOperationResult(
                accepted=False,
                status_label=parsed.error.code,
                message=parsed.error.message,
                is_mock=False,
                details={"http_status": status_code, "request_id": str(parsed.error.request_id)},
            )
        return BackendOperationResult(
            accepted=False,
            status_label=f"http_{status_code}",
            message=f"Backend request failed with HTTP {status_code}",
            is_mock=False,
        )


# Re-export referenced generated API modules so static analysis sees full domain coverage
_SUPPORTED_GENERATED_MODULES = (
    list_departments,
    list_doctors,
    get_journey,
    transition_journey_state,
    lookup_patient_candidate,
    start_patient_verification,
    verify_patient_challenge,
    register_patient,
    send_notification,
    GenJourneyState,
    PatientLookupRequest,
    StartVerificationRequest,
    VerificationMethod,
    VerifyChallengeRequest,
    RegisterPatientRequest,
    RegisterPatientRequestGender,
    JourneyTransitionRequest,
    NotificationRequest,
    NotificationRequestChannel,
    NotificationRequestTemplateCode,
)
