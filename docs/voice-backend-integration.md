# ANVAYA — Voice Agent to Backend Integration Mapping

> **Authoritative Spec:** [`contracts/openapi.yaml`](../contracts/openapi.yaml)  
> **Voice Interface:** [`voice_agent/anvaya_voice/backend/interface.py`](../voice_agent/anvaya_voice/backend/interface.py)  
> **Mock Client (Preserved for Offline Dev):** [`voice_agent/anvaya_voice/backend/mock_client.py`](../voice_agent/anvaya_voice/backend/mock_client.py)  
> **Status:** Integration mapping complete; live HTTP adapter will be generated via `openapi-python-client` once Person 1 implements Milestone 2 endpoints.

---

## 1. Required Authentication & Headers

### Service JWT (`Authorization: Bearer <jwt>`)
- Minted by the Voice Agent with short TTL (5–15 min) and claims:
  - `iss`, `aud`, `sub`, `hospital_id` (omitted only on pre-tenant `/hospitals/resolve`), `branch_id`, `call_id` (once created), `scopes`, `iat`, `exp`.
- Voice Agent tokens must **never** carry `supervisor:*` scopes and **never** count as patient verification.

### Tenant & Gate Headers
- `X-Hospital-ID` (UUID): Required on all endpoints except `GET /api/v1/health` and `GET /api/v1/hospitals/resolve`.
- `X-Branch-ID` (UUID): Required on `GET /appointments/availability`, `POST /appointments`, `GET /operations/queues`, and branch-anchored `POST /patients`.
- `X-Verification-Token`: Required on all PHI-gated endpoints (`GET /patients/{patient_id}`, `GET /appointments`, `POST /appointments`, `POST /appointments/{id}/reschedule`, `POST /appointments/{id}/cancel`, `GET /operations/billing`, `GET /operations/reports`, patient-specific `GET /operations/queues`).
- `Idempotency-Key` (UUID): Required on `POST /patients`, `POST /appointments`, `POST /appointments/{id}/reschedule`, `POST /appointments/{id}/cancel`, `POST /escalations`, and `POST /notifications`.

---

## 2. Existing `BackendClient` Methods → OpenAPI Operations Mapping

| Existing `BackendClient` Method | OpenAPI Operation(s) | Key Request Schema(s) | Key Response Schema(s) |
| :--- | :--- | :--- | :--- |
| *(New — Call Setup)* | `GET /api/v1/hospitals/resolve` | Query: `did_number` or `hospital_code` | `HospitalResolutionResponse` (`hospital_id`, `branch`, `supported_languages`) |
| *(New — Call Lifecycle)* | `POST /api/v1/calls`, `POST /api/v1/calls/{call_id}/end` | `CreateCallRequest`, `EndCallRequest` | `CallSessionResponse` (`call_id`, `journey_id`, `journey_state`) |
| *(New — Verification)* | `POST /api/v1/patients/lookup`, `POST /patients/verification/start`, `POST /patients/verification/verify`, `POST /patients` | `PatientLookupRequest`, `StartVerificationRequest`, `VerifyChallengeRequest`, `RegisterPatientRequest` | `PatientLookupResponse` (zero PHI), `StartVerificationResponse`, `VerifyChallengeResponse` (`verification_token`), `RegisterPatientResponse` |
| `evaluate_safety(session_id, utterance)` | `POST /api/v1/safety/evaluate` | `SafetyEvaluateRequest` (`call_id`, `journey_id`, `utterance_text`, `language`, `signals`) | `SafetyEvaluateResponse` (`evaluation_id`, `risk_level`, `requires_escalation`, `recommended_action`, `triggered_rules`, `safe_response_guidance`) |
| `check_availability(query)` | `GET /api/v1/departments`, `GET /api/v1/doctors`, `GET /api/v1/appointments/availability` | Query: `date_from`, `date_to`, `department_id`, `doctor_id` + `X-Branch-ID` | `DepartmentListResponse`, `DoctorListResponse`, `AvailabilityResponse` |
| `lookup_knowledge(query)` | `POST /api/v1/knowledge/query` | `KnowledgeQueryRequest` (`query`, `category`, `language`, `top_k`) | `KnowledgeQueryResponse` (`found`, `answer_policy: DO_NOT_FABRICATE`, `snippets`, `fallback_message`) |
| `submit_confirmed_action(action_type, payload, idempotency_key)` | `POST /api/v1/appointments`, `POST /api/v1/appointments/{id}/reschedule`, `POST /api/v1/appointments/{id}/cancel`, `POST /api/v1/notifications` | `BookAppointmentRequest` (`explicit_confirmation: true`), `RescheduleAppointmentRequest`, `CancelAppointmentRequest`, `NotificationRequest` + `Idempotency-Key` | `AppointmentResponse` / `NotificationResponse` |
| `request_human_handoff(summary, reason)` | `POST /api/v1/escalations` | `CreateEscalationRequest` (`call_id`, `journey_id`, `patient_id`, `is_patient_verified`, `reason_code`, `severity`, `safety_evaluation_id`, `summary`, redacted `transcript_excerpt`, `recommended_next_action`, `language`) + `Idempotency-Key` | `EscalationResponse` (`escalation_id`, `status`, `created_at`) |

---

## 3. Error Handling, Idempotency, Safety & Escalation Workflow

- **Error Envelope (`ErrorResponse`):**
  - `403 PATIENT_NOT_VERIFIED` → Trigger OTP verification flow (`lookup` → `verification/start` → `verification/verify`), or `STAFF_ASSISTED` escalation if OTP unavailable.
  - `409 SLOT_UNAVAILABLE` → Re-query `GET /appointments/availability` and offer alternatives.
  - `409 INVALID_STATE_TRANSITION` → Reconcile via `GET /journeys/{journey_id}` (`allowed_next_states`).
  - `422 CONFIRMATION_REQUIRED` → Never set `explicit_confirmation: true` without explicit caller verbal confirmation.
  - `503 HIS_UNAVAILABLE` → Inform caller scheduling/records are temporarily unavailable and offer human desk transfer.
- **Idempotency:** Use a stable per-action UUID (`PendingAction.idempotency_key`) across network retries; generate a fresh UUID if any request parameter changes (`409 IDEMPOTENCY_KEY_CONFLICT` otherwise).
- **Safety-First Loop:** Call `POST /api/v1/safety/evaluate` on every relevant caller turn before continuing booking/FAQ flows. When `requires_escalation: true`, immediately stop routine workflow, speak `safe_response_guidance`, and call `POST /api/v1/escalations` with `safety_evaluation_id`, `severity` copied from `risk_level`, explicit `is_patient_verified`, and a bounded, OTP/secret-redacted `transcript_excerpt`.

