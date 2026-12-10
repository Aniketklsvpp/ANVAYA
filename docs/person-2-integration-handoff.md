# ANVAYA — Person 2 Integration Handoff & Contract Review Guide

> **Authoritative OpenAPI Spec:** [`contracts/openapi.yaml`](../contracts/openapi.yaml)
> **Integration Decisions:** [`docs/integration-decisions.md`](integration-decisions.md)
> **Architecture & State Machine:** [`docs/architecture.md`](architecture.md)
> **Audience:** Person 2 (LiveKit + Gemini/Google ADK Voice Agent, React Supervisor Dashboard, Evaluation Framework)

> **Implementation Status Note:** Milestone 1.1 defines and validates the **API contract only**. Backend FastAPI endpoints, database schemas, and hospital adapters are **not yet implemented** (scheduled for Milestone 2+). Do not assume live endpoints exist yet.

---

## 1. Backend Service Authentication

All requests (except `GET /api/v1/health`) require `Authorization: Bearer <jwt>`.

- **Voice Agent (`voice_agent/`):** Mint short-lived service JWTs (`5–15 min` TTL) containing `iss`, `aud`, `sub`, `hospital_id`, `branch_id`, `call_id`, `scopes`, `iat`, `exp`.
  - Generate Python typed client via `openapi-python-client` from `contracts/openapi.yaml`.
  - **Critical:** A service JWT authenticates the Voice Agent service only—it **never** authorizes PHI access for a caller.
- **Supervisor Dashboard (`apps/supervisor-dashboard/`):** Uses supervisor staff JWTs with `supervisor` role/scopes for `/dashboard/*`, `/events/stream`, and `/escalations/{escalation_id}/resolve`.
  - Generate TypeScript client via `openapi-typescript` + `openapi-fetch`.

---

## 2. Hospital & Branch Resolution

At call setup (before `X-Hospital-ID` is known), call:
- `GET /api/v1/hospitals/resolve?did_number=%2B918040001100` (or `?hospital_code=anvaya-blr`)

Returns `HospitalResolutionResponse` (`hospital_id`, `branch`, `default_timezone`, `supported_languages`, `emergency_number`). Store `hospital_id` and `branch_id` in call session context and attach `X-Hospital-ID` (and `X-Branch-ID` where required) to all subsequent requests. To list alternate campuses, call `GET /api/v1/hospitals/{hospital_id}/branches`.

---

## 3. Call-Session Lifecycle

1. **Start Call:** `POST /api/v1/calls` (`X-Hospital-ID`, optional `X-Branch-ID`, optional `Idempotency-Key`)
   ```json
   {
     "external_call_sid": "lk-room-982341",
     "channel": "PSTN",
     "caller_number": "+919876543210",
     "dialed_number": "+918040001100",
     "language": "en"
   }
   ```
   Returns `CallSessionResponse` (`call_id`, `journey_id`, `journey_state: "CALL_STARTED"`, `is_patient_verified: false`).
   - `caller_number` is unverified telephony metadata only.
2. **Inspect Call:** `GET /api/v1/calls/{call_id}`
3. **End Call:** `POST /api/v1/calls/{call_id}/end` (`EndCallRequest`: `end_reason` in `COMPLETED | CALLER_HANGUP | CALL_DROPPED | TRANSFERRED_TO_HUMAN | SYSTEM_TIMEOUT`). Persists the journey checkpoint in PostgreSQL.

---

## 4. Patient Verification & Registration

1. **Candidate Lookup (Zero PHI):** `POST /api/v1/patients/lookup` (`PatientLookupRequest`: `call_id`, plus `phone_number` / `mrn` / `email`).
   - Returns `PatientLookupResponse`: `match_found`, opaque `candidate_ref`, `masked_contact_hint`, and `available_methods` (`SMS_OTP`, `WHATSAPP_OTP`, `EMAIL_OTP`, `STAFF_ASSISTED`).
2. **Start OTP Challenge:** `POST /api/v1/patients/verification/start` (`StartVerificationRequest`: `call_id`, `candidate_ref`, `method`).
   - Transitions journey to `VERIFICATION_PENDING`; returns `StartVerificationResponse` (`verification_id`, `expires_at`, `attempts_remaining`).
3. **Verify OTP:** `POST /api/v1/patients/verification/verify` (`VerifyChallengeRequest`: `call_id`, `verification_id`, `otp_code`).
   - On success, returns `VerifyChallengeResponse` containing `patient_id`, `journey_id`, `journey_state: "VERIFIED"` (or resumed open state with `resumed_existing_journey: true`), and `verification_token`.
   - Pass `X-Verification-Token: <verification_token>` on all PHI-gated endpoints (`GET /patients/{patient_id}`, `GET /appointments`, `POST /appointments`, `POST /appointments/{id}/reschedule`, `POST /appointments/{id}/cancel`, `GET /operations/billing`, `GET /operations/reports`, and patient-specific `GET /operations/queues`).
4. **Fallback if OTP Fails/Unavailable:** Do **not** fall back to DOB+MRN alone. Route to `POST /api/v1/escalations` (`reason_code: "VERIFICATION_FAILED"`) for staff-assisted verification.
5. **New Patient Registration:** `POST /api/v1/patients` (requires `Idempotency-Key` and `consent_recorded: true` in `RegisterPatientRequest`). Returns `RegisterPatientResponse` with newly created `patient`, `journey_id`, and `verification_token`.

---

## 5. Journey-State Retrieval & Transitions

- **Retrieve State:** `GET /api/v1/journeys/{journey_id}` (returns `JourneyResponse` with `current_state`, `allowed_next_states`, and redacted `checkpoint` unless `X-Verification-Token` is provided).
- **Advance State:** `POST /api/v1/journeys/{journey_id}/transitions` (`JourneyTransitionRequest`: `call_id`, `target_state`, optional `intent`, `reason`, `metadata`).
  - Backend validates guards and returns `409 Conflict` (`INVALID_STATE_TRANSITION`) on illegal jumps.
- **Audit History:** `GET /api/v1/journeys/{journey_id}/history`.

---

## 6. Appointment Operations (Discovery, Booking, Rescheduling, Cancellation)

1. **Discover Departments & Doctors:**
   - `GET /api/v1/departments?query=...`
   - `GET /api/v1/doctors?department_id=...&language=...&accepting_new_patients=true`
2. **Check Availability:** `GET /api/v1/appointments/availability?date_from=2026-12-01&date_to=2026-12-03` (`X-Branch-ID` required).
3. **List Verified Patient Appointments (for returning callers / prep / reschedule):**
   - `GET /api/v1/appointments?patient_id=...&status=CONFIRMED` (`X-Verification-Token` required).
   - Returns `AppointmentListResponse` including `preparation_required` and `preparation_instructions`.
4. **Book Appointment:** `POST /api/v1/appointments` (`X-Branch-ID`, `X-Verification-Token`, `Idempotency-Key`).
   - `BookAppointmentRequest` **must** set `explicit_confirmation: true` only after the caller verbally confirms doctor, date/time, and branch.
   - Backend atomically revalidates slot availability and transitions the journey to `APPOINTMENT_CONFIRMED`.
5. **Reschedule / Cancel:**
   - `POST /api/v1/appointments/{appointment_id}/reschedule` (`RescheduleAppointmentRequest`: `new_slot_id`, `explicit_confirmation: true`, `Idempotency-Key`).
   - `POST /api/v1/appointments/{appointment_id}/cancel` (`CancelAppointmentRequest`: `explicit_confirmation: true`, `reason`, `Idempotency-Key`).
6. **Send Confirmation / Prep Reminder:** `POST /api/v1/notifications` (`NotificationRequest` with `Idempotency-Key`).

---

## 7. Approved Knowledge Query Interface

- `POST /api/v1/knowledge/query` (`KnowledgeQueryRequest`: `query`, optional `category`, `language`, `top_k`).
- Returns `KnowledgeQueryResponse` (`found`, `answer_policy`, `snippets`, `fallback_message`).
- **Strict Grounding Rule:** If `found: false` (`answer_policy: "DO_NOT_FABRICATE"`), the voice agent must **never** guess hospital hours, fees, insurance coverage, or medical prep rules—state that verified hospital information is unavailable and offer human staff transfer.

---

## 8. Deterministic Safety Evaluation

- `POST /api/v1/safety/evaluate` (`SafetyEvaluateRequest`: `call_id`, `utterance_text`, `language`, optional `signals`).
- Runs deterministically on the backend **independently of Gemini**.
- Returns `SafetyEvaluateResponse` (`risk_level`, `requires_escalation`, `recommended_action`, `triggered_rules`, `safe_response_guidance`, `evaluated_by: "DETERMINISTIC_RULES_ENGINE"`).
- Whenever `requires_escalation: true` or `recommended_action: "IMMEDIATE_ESCALATION"`, immediately relay `safe_response_guidance` and invoke `POST /api/v1/escalations`.

---

## 9. Escalation Record (Not a Telephone Transfer)

- **Voice Agent Creates an Escalation Record:** `POST /api/v1/escalations` (`Idempotency-Key` required).
  ```json
  {
    "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "journey_id": "44444444-4444-4444-4444-444444444444",
    "patient_id": null,
    "is_patient_verified": false,
    "reason_code": "CLINICAL_RED_FLAG",
    "severity": "CRITICAL",
    "safety_evaluation_id": "66666666-6666-6666-6666-666666666666",
    "summary": "Caller reports severe chest pain and sweating for 20 minutes.",
    "transcript_excerpt": "Caller: My father is having severe chest pain and sweating...",
    "recommended_next_action": "Review promptly and follow the approved hospital escalation process.",
    "language": "en"
  }
  ```
  - This records a request for staff review; it does not connect the caller to staff or execute a telephone transfer.
  - Minimize `transcript_excerpt` (recent relevant turns only, OTPs/secrets redacted) and always set `is_patient_verified` explicitly.
- **Supervisor Claims/Resolves (Dashboard):** `POST /api/v1/escalations/{escalation_id}/resolve` (`ResolveEscalationRequest`: `action` in `CLAIM | RESOLVE | CLOSE`, `staff_id`, optional `resume_journey_state`).

---

## 10. Dashboard Snapshots & Real-Time SSE Events

- **Initial Hydration (REST):**
  - `GET /api/v1/dashboard/overview`
  - `GET /api/v1/dashboard/calls`
  - `GET /api/v1/dashboard/escalations`
  - `GET /api/v1/dashboard/audit-logs`
- **Live Updates (SSE):** `GET /api/v1/events/stream` (`X-Hospital-ID`, optional `X-Branch-ID`, optional `Last-Event-ID`).
  - Streams `RealtimeEvent` JSON frames (`event_id`, `event_type`, `hospital_id`, `branch_id`, `occurred_at`, `payload`) plus periodic keepalive heartbeats.

---

## 11. Error Handling & 12. Idempotency Requirements

- **Error Envelope:** Every `4xx` / `5xx` response returns `ErrorResponse` (`error.code`, `error.message`, `error.details`, `error.request_id`, `error.timestamp`).
- **Key Error Handling in Voice Agent:**
  - `403 PATIENT_NOT_VERIFIED`: Prompt caller through OTP verification flow before retrying.
  - `409 SLOT_UNAVAILABLE`: Re-query `GET /appointments/availability` and offer alternate slots.
  - `409 INVALID_STATE_TRANSITION`: Inspect `GET /journeys/{journey_id}` (`allowed_next_states`) and reconcile flow.
  - `422 CONFIRMATION_REQUIRED`: Obtain explicit verbal confirmation before setting `explicit_confirmation: true`.
  - `503 HIS_UNAVAILABLE`: Inform caller hospital scheduling/records are temporarily unreachable and offer human desk callback/escalation.
- **Idempotency-Key:** Required on `POST /patients`, `POST /appointments`, `POST /appointments/{id}/reschedule`, `POST /appointments/{id}/cancel`, `POST /escalations`, and `POST /notifications`. Use a stable per-action UUID across network retries; generate a **fresh** UUID if any request parameter changes (changing payload with the same key returns `409 IDEMPOTENCY_KEY_CONFLICT`).

---

## 13. Official Requirements & Demo Readiness Cross-Check (Contract Level)

> **Important:** Checked items below confirm **API contract coverage** in `contracts/openapi.yaml`, *not* completed runtime implementation (Milestone 2+).

### Eight Official Features
| Feature | Contract Support Status | Key Contract Endpoints |
| :--- | :--- | :--- |
| 1. Live voice interface | Supported (backend session hooks) | `GET /hospitals/resolve`, `POST /calls`, `GET /calls/{call_id}`, `POST /calls/{call_id}/end` |
| 2. Patient-journey state machine | Supported (15 states + transitions + audit) | `GET /journeys/{journey_id}`, `POST /journeys/{journey_id}/transitions`, `GET /journeys/{journey_id}/history` |
| 3. Hospital tool integrations | Supported (departments, doctors, slots, queues, billing, reports, notifications) | `/departments`, `/doctors`, `/appointments/*`, `/operations/*`, `/notifications` |
| 4. Grounded hospital knowledge | Supported (cited snippets + `DO_NOT_FABRICATE`) | `POST /knowledge/query` |
| 5. Clinical safety and escalation | Supported (deterministic LLM-independent evaluation) | `POST /safety/evaluate`, `POST /escalations` |
| 6. Human handoff | Supported (structured handoff + supervisor resolve) | `POST /escalations`, `GET /escalations/{escalation_id}`, `POST /escalations/{escalation_id}/resolve` |
| 7. Multilingual support | Supported (language config & per-request language fields) | `supported_languages` in `/hospitals/resolve`, `language` across calls/doctors/knowledge/safety/escalations/notifications |
| 8. Supervisor dashboard | Supported (snapshots + SSE real-time stream) | `/dashboard/overview`, `/dashboard/calls`, `/dashboard/escalations`, `/dashboard/audit-logs`, `GET /events/stream` |

### Three Required Demonstrations
| Demonstration | Contract Flow & Readiness |
| :--- | :--- |
| **1. New-patient registration and booking** | `GET /hospitals/resolve` $\rightarrow$ `POST /calls` $\rightarrow$ `POST /safety/evaluate` $\rightarrow$ `POST /patients/lookup` (`match_found: false`) $\rightarrow$ `POST /patients` (`consent_recorded: true`, `Idempotency-Key`) $\rightarrow$ `GET /departments` & `GET /doctors` $\rightarrow$ `GET /appointments/availability` $\rightarrow$ `POST /appointments` (`explicit_confirmation: true`) $\rightarrow$ `POST /notifications`. **Contract Ready.** |
| **2. Returning-patient rescheduling and preparation** | `POST /calls` $\rightarrow$ `POST /patients/lookup` $\rightarrow$ `POST /patients/verification/start` $\rightarrow$ `POST /patients/verification/verify` (`X-Verification-Token`) $\rightarrow$ `GET /appointments?patient_id=...` (returns existing `appointment_id` + `preparation_instructions`) $\rightarrow$ `GET /appointments/availability` $\rightarrow$ `POST /appointments/{appointment_id}/reschedule` (`explicit_confirmation: true`) $\rightarrow$ `POST /journeys/{journey_id}/transitions` (`PREPARATION_PENDING` / `PREPARATION_COMPLETED`) $\rightarrow$ `POST /notifications`. **Contract Ready** (closed gap by adding `GET /appointments`). |
| **3. Urgent-symptom detection and safe escalation** | `POST /calls` $\rightarrow$ `POST /safety/evaluate` (`risk_level: CRITICAL/HIGH`, `requires_escalation: true`) $\rightarrow$ `POST /escalations` (transitions journey to `ESCALATION`, explicit `is_patient_verified`, bounded redacted `transcript_excerpt`) $\rightarrow$ SSE `escalation.created` $\rightarrow$ Supervisor claims/resolves via `POST /escalations/{escalation_id}/resolve`. **Contract Ready.** |

---

## 14. Person 2 Contract Review Checklist

Please confirm sign-off on each item before Milestone 2 backend implementation begins:

- [ ] **Service JWT Claims:** Voice agent can mint short-lived JWTs with `iss`, `aud`, `sub`, `hospital_id`, `branch_id`, `call_id`, `scopes`, `iat`, `exp`.
- [ ] **Tenant Headers:** Voice agent & Dashboard always pass `X-Hospital-ID` (and `X-Branch-ID` on availability/booking/queues).
- [ ] **Verification Flow:** Voice agent enforces `POST /patients/lookup` $\rightarrow$ `start` $\rightarrow$ `verify` (`X-Verification-Token`), never treats Caller ID as verification, and routes failed/unavailable OTP to `STAFF_ASSISTED` escalation.
- [ ] **Explicit Confirmation:** Voice agent only sends `explicit_confirmation: true` on book/reschedule/cancel after explicit caller confirmation.
- [ ] **Safety-First Loop:** Voice agent calls `POST /safety/evaluate` on symptom/distress/escalation turns before continuing normal booking/FAQ flows.
- [ ] **Handoff Minimization:** Escalation payloads include bounded redacted `transcript_excerpt` and explicit `is_patient_verified`.
- [ ] **SSE Transport:** React Supervisor Dashboard consumes `GET /api/v1/events/stream` with `Last-Event-ID` reconnection and REST actions for `/escalations/{id}/resolve`.
- [ ] **Typed Client Generation:** `openapi-python-client` (Python) and `openapi-typescript` + `openapi-fetch` (React/TS) generate cleanly from `contracts/openapi.yaml`.
