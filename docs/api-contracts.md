# ANVAYA — API Contracts & Integration Guide

> **Authoritative Machine-Readable Spec:** [`contracts/openapi.yaml`](../contracts/openapi.yaml)
> **Base Path:** `/api/v1` (Local default: `http://localhost:8000/api/v1`)
> **Audience:** Person 2 (Voice Agent typed backend tool client & React Supervisor Dashboard), Person 1 (FastAPI backend implementation).

---

## 1. Global Conventions, Authentication & Tenant Scoping

### 1.1 Authentication Assumptions
Every endpoint (except `GET /api/v1/health`) requires `Authorization: Bearer <token>`:
- **Voice Agent Token (`role: voice_agent`):** Short-lived service JWT (`iss`, `aud`, `sub`, `hospital_id`, `branch_id`, `call_id`, `scopes`, `iat`, `exp`) used by the LiveKit + Google ADK voice agent with least-privilege scopes. Cannot invoke supervisor-only actions such as resolving an `ESCALATION`, and **never** counts as proof of patient verification.
- **Supervisor Token (`role: supervisor`):** Staff JWT issued to the React Supervisor Dashboard. Grants access to `/dashboard/*`, `/events/stream`, and `POST /escalations/{escalation_id}/resolve`.

### 1.2 Tenant & Branch Identification
- **`X-Hospital-ID` (UUID, Required on all hospital-scoped endpoints):** Every hospital operation filters exclusively by this tenant ID. Cross-tenant resource references return `404` or `403 TENANT_MISMATCH`.
- **`X-Branch-ID` (UUID, Required on branch-specific endpoints, optional on hospital-wide discovery):** Required when checking slot availability, booking appointments, registering branch-anchored patients, or querying live OPD queues.
- **Pre-Tenant Discovery Exception:** Only `GET /api/v1/hospitals/resolve` and `GET /api/v1/health` omit `X-Hospital-ID`.

### 1.3 Identity Verification Gate (`X-Verification-Token`)
- **Caller ID is NEVER verification.** `caller_number` passed at `POST /calls` is stored solely as unverified telephony metadata.
- All endpoints returning Protected Health Information (PHI)—`GET /patients/{patient_id}`, `POST /appointments`, `POST /appointments/{id}/reschedule`, `POST /appointments/{id}/cancel`, `GET /operations/billing`, `GET /operations/reports`, and patient-specific `GET /operations/queues?patient_id=...`—require a valid `X-Verification-Token` bound to the active `call_id` and `patient_id` (or `supervisor` role where permitted).
- Unverified access fails deterministically with `403 Forbidden` (`PATIENT_NOT_VERIFIED`).

### 1.4 Idempotency (`Idempotency-Key`)
- Required on `POST /patients`, `POST /appointments`, `POST /appointments/{id}/reschedule`, `POST /appointments/{id}/cancel`, `POST /escalations`, and `POST /notifications` (optional on `POST /calls` and `POST /patients/verification/start`).
- Repeating a request with the same `(X-Hospital-ID, endpoint, Idempotency-Key)` and identical payload replays the original response without duplicating side effects. Reusing a key with a different payload returns `409 IDEMPOTENCY_KEY_CONFLICT`.

### 1.5 Standard Error Envelope
All `4xx` / `5xx` responses return:
```json
{
  "error": {
    "code": "PATIENT_NOT_VERIFIED",
    "message": "Patient identity must be verified before accessing medical or billing records.",
    "details": {
      "required_state": "VERIFIED",
      "current_state": "IDENTIFICATION_REQUIRED"
    },
    "request_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "timestamp": "2026-12-01T09:10:12Z"
  }
}
```

Common error codes:
- `400 BAD_REQUEST` — Missing tenant header or invalid query combination
- `401 UNAUTHORIZED` — Missing/expired bearer token
- `403 PATIENT_NOT_VERIFIED` / `403 INSUFFICIENT_ROLE` / `403 TENANT_MISMATCH`
- `404 RESOURCE_NOT_FOUND` — Resource missing within `X-Hospital-ID`
- `409 INVALID_STATE_TRANSITION` / `409 SLOT_UNAVAILABLE` / `409 IDEMPOTENCY_KEY_CONFLICT`
- `422 VALIDATION_ERROR` / `422 CONFIRMATION_REQUIRED`
- `429 OTP_RATE_LIMITED`
- `503 HIS_UNAVAILABLE`

---

## 2. Endpoint Inventory & Examples (Groups A–S)

### System
- **`GET /api/v1/health`** — Liveness/readiness probe (no auth, no tenant header). Returns `200 OK`.

---

### A. Call Management

| Method & Path | Tenant Scope | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/calls` | `X-Hospital-ID`, optional `X-Branch-ID` | Start call session; initialize journey in `CALL_STARTED` | `201`, `400`, `401`, `422` |
| `GET /api/v1/calls/{call_id}` | `X-Hospital-ID` | Retrieve call session & journey ID | `200`, `401`, `404` |
| `POST /api/v1/calls/{call_id}/end` | `X-Hospital-ID` | Finalize call & persist journey checkpoint | `200`, `401`, `404`, `409` |

**Example — `POST /api/v1/calls`:**
```json
// Request
{
  "external_call_sid": "lk-room-982341",
  "channel": "PSTN",
  "caller_number": "+919876543210",
  "dialed_number": "+918040001100",
  "language": "en"
}

// Response (201 Created)
{
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "hospital_id": "11111111-1111-1111-1111-111111111111",
  "branch_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
  "external_call_sid": "lk-room-982341",
  "status": "ACTIVE",
  "journey_id": "44444444-4444-4444-4444-444444444444",
  "journey_state": "CALL_STARTED",
  "is_patient_verified": false,
  "verified_patient_id": null,
  "language": "en",
  "started_at": "2026-12-01T09:00:00Z",
  "ended_at": null
}
```

**Example — `POST /api/v1/calls/{call_id}/end`:**
```json
// Request
{
  "end_reason": "CALL_DROPPED",
  "duration_seconds": 142,
  "summary_note": "Caller disconnected during slot selection."
}
```

---

### B. Hospital & Branch Resolution

| Method & Path | Tenant Scope | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/hospitals/resolve` | Pre-tenant (`did_number` or `hospital_code`) | Resolve `hospital_id`, default branch, timezone, languages | `200`, `400`, `401`, `404` |
| `GET /api/v1/hospitals/{hospital_id}/branches` | `X-Hospital-ID` must match `hospital_id` | List active hospital branches | `200`, `401`, `403`, `404` |

**Example — `GET /api/v1/hospitals/resolve?did_number=%2B918040001100` (200 OK):**
```json
{
  "hospital_id": "11111111-1111-1111-1111-111111111111",
  "hospital_name": "Anvaya Multispecialty Hospital",
  "hospital_code": "anvaya-blr",
  "branch": {
    "branch_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
    "hospital_id": "11111111-1111-1111-1111-111111111111",
    "name": "Bannerghatta Road Campus",
    "code": "BLR-BGR",
    "address": "154 Bannerghatta Main Rd, Bengaluru",
    "phone": "+918040001100",
    "timezone": "Asia/Kolkata",
    "supported_languages": ["en", "hi", "kn"],
    "is_active": true
  },
  "default_timezone": "Asia/Kolkata",
  "supported_languages": ["en", "hi", "kn", "ta"],
  "emergency_number": "108"
}
```

---

### C. Patient Lookup & Verification

| Method & Path | Tenant Scope & Gate | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/patients/lookup` | `X-Hospital-ID` | Non-PHI candidate lookup | `200`, `400`, `401`, `422` |
| `POST /api/v1/patients/verification/start` | `X-Hospital-ID` | Issue OTP/KBA challenge; transitions to `VERIFICATION_PENDING` | `200`, `400`, `401`, `404`, `429` |
| `POST /api/v1/patients/verification/verify` | `X-Hospital-ID` | Verify OTP/KBA; transitions to `VERIFIED` & issues token | `200`, `400`, `401`, `403`, `404`, `429` |
| `GET /api/v1/patients/{patient_id}` | `X-Hospital-ID` + `X-Verification-Token` | Retrieve verified patient profile | `200`, `401`, `403`, `404` |

**Example — `POST /api/v1/patients/lookup`:**
```json
// Request
{
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "phone_number": "+919876543210"
}

// Response (200 OK - ZERO PHI exposed)
{
  "match_found": true,
  "candidate_ref": "cand_99118822",
  "masked_contact_hint": "+91******3210",
  "available_methods": ["SMS_OTP", "WHATSAPP_OTP", "EMAIL_OTP", "STAFF_ASSISTED"]
}
```

**Example — `POST /api/v1/patients/verification/start`:**
```json
// Request
{
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "candidate_ref": "cand_99118822",
  "method": "SMS_OTP"
}

// Response (200 OK)
{
  "verification_id": "55555555-5555-5555-5555-555555555555",
  "method": "SMS_OTP",
  "status": "CHALLENGE_SENT",
  "masked_destination": "+91******3210",
  "expires_at": "2026-12-01T09:06:00Z",
  "attempts_remaining": 3
}
```

**Example — `POST /api/v1/patients/verification/verify`:**
```json
// Request
{
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "verification_id": "55555555-5555-5555-5555-555555555555",
  "otp_code": "482910"
}

// Response (200 OK)
{
  "verified": true,
  "patient_id": "77777777-7777-7777-7777-777777777777",
  "journey_id": "44444444-4444-4444-4444-444444444444",
  "journey_state": "VERIFIED",
  "resumed_existing_journey": false,
  "verification_token": "vt_eyJhbGciOiJIUzI1NiIs...",
  "expires_at": "2026-12-01T09:31:00Z"
}
```

---

### D. Patient Registration

| Method & Path | Tenant Scope & Gate | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/patients` | `X-Hospital-ID`, optional `X-Branch-ID`, `Idempotency-Key` | Register new patient with consent | `201`, `400`, `401`, `409`, `422` |

**Example — `POST /api/v1/patients`:**
```json
// Request
{
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "full_name": "Aarav Sharma",
  "date_of_birth": "1990-05-14",
  "gender": "MALE",
  "phone_number": "+919876543210",
  "preferred_language": "hi",
  "consent_recorded": true
}

// Response (201 Created)
{
  "patient": {
    "patient_id": "77777777-7777-7777-7777-777777777777",
    "hospital_id": "11111111-1111-1111-1111-111111111111",
    "mrn": "MRN-2026-00914",
    "full_name": "Aarav Sharma",
    "date_of_birth": "1990-05-14",
    "gender": "MALE",
    "phone_number": "+919876543210",
    "email": null,
    "preferred_language": "hi"
  },
  "journey_id": "44444444-4444-4444-4444-444444444444",
  "journey_state": "VERIFIED",
  "verification_token": "vt_eyJhbGciOiJIUzI1NiIs..."
}
```

---

### E. Patient-Journey State Retrieval & Updates

| Method & Path | Tenant Scope | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/journeys/{journey_id}` | `X-Hospital-ID`, optional `X-Verification-Token` | Read persisted journey & allowed next states | `200`, `401`, `404` |
| `POST /api/v1/journeys/{journey_id}/transitions` | `X-Hospital-ID`, optional `X-Verification-Token` | Validate & execute state transition | `200`, `400`, `401`, `403`, `404`, `409` |
| `GET /api/v1/journeys/{journey_id}/history` | `X-Hospital-ID` | Retrieve audit log of state transitions | `200`, `401`, `404` |

**Example — `POST /api/v1/journeys/{journey_id}/transitions`:**
```json
// Request
{
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "target_state": "INTENT_IDENTIFIED",
  "intent": "BOOK_APPOINTMENT",
  "reason": "Caller requested cardiology consultation"
}

// Response (200 OK)
{
  "journey_id": "44444444-4444-4444-4444-444444444444",
  "hospital_id": "11111111-1111-1111-1111-111111111111",
  "branch_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
  "patient_id": null,
  "active_call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "current_state": "INTENT_IDENTIFIED",
  "previous_state": "CALL_STARTED",
  "intent": "BOOK_APPOINTMENT",
  "allowed_next_states": ["IDENTIFICATION_REQUIRED", "APPOINTMENT_SELECTION", "COMPLETED", "ESCALATION"],
  "checkpoint": {},
  "updated_at": "2026-12-01T09:01:05Z"
}
```

---

### F. Department & Doctor Discovery

| Method & Path | Tenant Scope | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/departments` | `X-Hospital-ID`, optional `X-Branch-ID` | List matching departments | `200`, `401` |
| `GET /api/v1/doctors` | `X-Hospital-ID`, optional `X-Branch-ID` | Filter doctors by department/language/availability | `200`, `401` |

**Example — `GET /api/v1/doctors?language=hi` (200 OK):**
```json
{
  "hospital_id": "11111111-1111-1111-1111-111111111111",
  "doctors": [
    {
      "doctor_id": "dddddddd-dddd-dddd-dddd-dddddddddddd",
      "hospital_id": "11111111-1111-1111-1111-111111111111",
      "branch_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
      "full_name": "Dr. Meenakshi Rao",
      "department_id": "cccccccc-cccc-cccc-cccc-cccccccccccc",
      "department_name": "Cardiology",
      "specialty": "Non-Invasive Cardiology",
      "qualifications": "MD, DM (Cardiology)",
      "languages": ["en", "hi", "kn"],
      "consultation_fee": 900.0,
      "currency": "INR",
      "accepting_new_patients": true
    }
  ]
}
```

---

### G, H, I, J. Appointment Availability, Booking, Rescheduling & Cancellation

| Method & Path | Tenant Scope & Gate | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/appointments/availability` | `X-Hospital-ID`, `X-Branch-ID` | Query open slots | `200`, `400`, `401`, `422` |
| `GET /api/v1/appointments` | `X-Hospital-ID`, `X-Verification-Token` | List verified patient's existing appointments & prep instructions | `200`, `401`, `403` |
| `POST /api/v1/appointments` | `X-Hospital-ID`, `X-Branch-ID`, `X-Verification-Token`, `Idempotency-Key` | Book appointment (revalidated + explicit confirmation) | `201`, `400`, `401`, `403`, `404`, `409`, `422` |
| `GET /api/v1/appointments/{appointment_id}` | `X-Hospital-ID`, optional `X-Verification-Token` | Get appointment details | `200`, `401`, `403`, `404` |
| `POST /api/v1/appointments/{appointment_id}/reschedule` | `X-Hospital-ID`, `X-Verification-Token`, `Idempotency-Key` | Atomic reschedule | `200`, `400`, `401`, `403`, `404`, `409`, `422` |
| `POST /api/v1/appointments/{appointment_id}/cancel` | `X-Hospital-ID`, `X-Verification-Token`, `Idempotency-Key` | Explicit cancel & slot release | `200`, `400`, `401`, `403`, `404`, `409` |

**Example — `POST /api/v1/appointments`:**
```json
// Request
{
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "journey_id": "44444444-4444-4444-4444-444444444444",
  "patient_id": "77777777-7777-7777-7777-777777777777",
  "slot_id": "88888888-8888-8888-8888-888888888888",
  "consultation_type": "IN_PERSON",
  "visit_reason": "Routine cardiac follow-up",
  "explicit_confirmation": true,
  "confirmation_timestamp": "2026-12-01T09:04:30Z"
}

// Response (201 Created)
{
  "appointment_id": "99999999-9999-9999-9999-999999999999",
  "booking_reference": "ANV-2026-88421",
  "hospital_id": "11111111-1111-1111-1111-111111111111",
  "branch_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
  "patient_id": "77777777-7777-7777-7777-777777777777",
  "doctor_id": "dddddddd-dddd-dddd-dddd-dddddddddddd",
  "doctor_name": "Dr. Meenakshi Rao",
  "department_name": "Cardiology",
  "slot_id": "88888888-8888-8888-8888-888888888888",
  "start_time": "2026-12-02T05:00:00Z",
  "end_time": "2026-12-02T05:20:00Z",
  "consultation_type": "IN_PERSON",
  "status": "CONFIRMED",
  "preparation_required": true,
  "preparation_instructions": ["Bring prior ECG and medication list", "Arrive 15 minutes early"],
  "journey_state": "APPOINTMENT_CONFIRMED"
}
```

---

### K. Approved Hospital Knowledge Queries

| Method & Path | Tenant Scope | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/knowledge/query` | `X-Hospital-ID`, optional `X-Branch-ID` | Retrieve cited approved hospital info; `found: false` prevents fabrication | `200`, `401`, `422` |

**Example — `POST /api/v1/knowledge/query`:**
```json
// Request
{
  "query": "ICU visiting hours",
  "category": "VISITING_HOURS",
  "language": "en",
  "top_k": 2
}

// Response (200 OK)
{
  "found": true,
  "answer_policy": "USE_ONLY_APPROVED_SNIPPETS",
  "snippets": [
    {
      "document_id": "12121212-1212-1212-1212-121212121212",
      "title": "ICU Visitor Policy — Bannerghatta Campus",
      "category": "VISITING_HOURS",
      "content": "ICU visiting hours are 11:00 AM to 12:00 PM and 5:00 PM to 6:00 PM daily. One visitor per patient at a time.",
      "confidence": 0.96,
      "last_verified_at": "2026-11-15T10:00:00Z"
    }
  ],
  "fallback_message": null
}
```

---

### L. Safety Evaluation

| Method & Path | Tenant Scope | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/safety/evaluate` | `X-Hospital-ID` | Deterministic, LLM-independent safety rule evaluation | `200`, `401`, `422` |

**Example — `POST /api/v1/safety/evaluate`:**
```json
// Request
{
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "journey_id": "44444444-4444-4444-4444-444444444444",
  "utterance_text": "My father is having severe chest pain and sweating since 20 minutes",
  "language": "en",
  "signals": {
    "failed_verification_attempts": 0,
    "caller_requested_human": false,
    "distress_detected": true
  }
}

// Response (200 OK)
{
  "evaluation_id": "66666666-6666-6666-6666-666666666666",
  "risk_level": "CRITICAL",
  "requires_escalation": true,
  "recommended_action": "IMMEDIATE_ESCALATION",
  "triggered_rules": [
    {
      "rule_id": "RED_FLAG_CHEST_PAIN",
      "category": "CARDIAC",
      "severity": "CRITICAL",
      "matched_signal": "chest pain + diaphoresis"
    }
  ],
  "safe_response_guidance": "Advise calling emergency services (108) or going to the nearest emergency department immediately while connecting to hospital triage staff.",
  "evaluated_by": "DETERMINISTIC_RULES_ENGINE"
}
```

---

### M. Human Escalation

| Method & Path | Tenant Scope & Role | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/escalations` | `X-Hospital-ID`, `Idempotency-Key` | Create structured handoff & transition journey to `ESCALATION` | `201`, `400`, `401`, `404`, `422` |
| `GET /api/v1/escalations/{escalation_id}` | `X-Hospital-ID` | Get escalation status | `200`, `401`, `404` |
| `POST /api/v1/escalations/{escalation_id}/resolve` | `X-Hospital-ID` (`supervisor` role) | Claim, resolve, or close escalation | `200`, `401`, `403`, `404`, `409` |

**Example — `POST /api/v1/escalations`:**
```json
// Request
{
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "journey_id": "44444444-4444-4444-4444-444444444444",
  "patient_id": null,
  "is_patient_verified": false,
  "reason_code": "CLINICAL_RED_FLAG",
  "severity": "CRITICAL",
  "safety_evaluation_id": "66666666-6666-6666-6666-666666666666",
  "summary": "Caller reports acute chest pain and sweating in father; immediate clinical triage required.",
  "transcript_excerpt": "My father is having severe chest pain and sweating since 20 minutes",
  "recommended_next_action": "Connect immediately to Emergency Triage Desk",
  "language": "en"
}

// Response (201 Created)
{
  "escalation_id": "22222222-2222-2222-2222-222222222222",
  "hospital_id": "11111111-1111-1111-1111-111111111111",
  "branch_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "journey_id": "44444444-4444-4444-4444-444444444444",
  "patient_id": null,
  "is_patient_verified": false,
  "status": "OPEN",
  "reason_code": "CLINICAL_RED_FLAG",
  "severity": "CRITICAL",
  "summary": "Caller reports acute chest pain and sweating in father; immediate clinical triage required.",
  "transcript_excerpt": "My father is having severe chest pain and sweating since 20 minutes",
  "recommended_next_action": "Connect immediately to Emergency Triage Desk",
  "assigned_staff_id": null,
  "resolution_notes": null,
  "created_at": "2026-12-01T09:02:15Z",
  "resolved_at": null
}
```

---

### N, O, P. Queue, Billing & Report-Status Enquiries

| Method & Path | Tenant Scope & Gate | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/operations/queues` | `X-Hospital-ID`, `X-Branch-ID` (`X-Verification-Token` if `patient_id` queried) | Live OPD queue token & wait time | `200`, `401`, `403`, `503` |
| `GET /api/v1/operations/billing` | `X-Hospital-ID`, `X-Verification-Token` | Verified patient billing summary | `200`, `401`, `403`, `404`, `503` |
| `GET /api/v1/operations/reports` | `X-Hospital-ID`, `X-Verification-Token` | Verified patient report readiness status (no clinical interpretation) | `200`, `401`, `403`, `404`, `503` |

**Example — `GET /api/v1/operations/reports?patient_id=77777777-7777-7777-7777-777777777777` (200 OK):**
```json
{
  "hospital_id": "11111111-1111-1111-1111-111111111111",
  "patient_id": "77777777-7777-7777-7777-777777777777",
  "disclaimer": "Report readiness status only. Clinical interpretation must be provided by a physician.",
  "reports": [
    {
      "order_id": "f1f1f1f1-1111-1111-1111-111111111111",
      "test_name": "Lipid Profile",
      "category": "PATHOLOGY",
      "status": "READY_FOR_PICKUP",
      "expected_ready_at": "2026-12-01T08:30:00Z",
      "pickup_location": "Ground Floor Diagnostics Counter 2",
      "ordered_at": "2026-11-30T10:00:00Z"
    }
  ]
}
```

---

### Q. Notifications

| Method & Path | Tenant Scope | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `POST /api/v1/notifications` | `X-Hospital-ID`, `Idempotency-Key` | Send SMS/WhatsApp/Email confirmation or reminder | `202`, `400`, `401`, `404`, `422` |

**Example — `POST /api/v1/notifications`:**
```json
// Request
{
  "patient_id": "77777777-7777-7777-7777-777777777777",
  "call_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "journey_id": "44444444-4444-4444-4444-444444444444",
  "channel": "WHATSAPP",
  "template_code": "APPOINTMENT_CONFIRMED",
  "template_variables": {
    "booking_reference": "ANV-2026-88421",
    "doctor_name": "Dr. Meenakshi Rao",
    "slot_time": "2026-12-02 10:30 AM IST"
  },
  "language": "en"
}

// Response (202 Accepted)
{
  "notification_id": "e2e2e2e2-2222-2222-2222-222222222222",
  "hospital_id": "11111111-1111-1111-1111-111111111111",
  "patient_id": "77777777-7777-7777-7777-777777777777",
  "channel": "WHATSAPP",
  "status": "QUEUED",
  "created_at": "2026-12-01T09:05:00Z"
}
```

---

### R & S. Supervisor Dashboard & Real-Time Events

| Method & Path | Tenant Scope & Role | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/dashboard/overview` | `X-Hospital-ID` (`supervisor`) | Operational snapshot metrics | `200`, `401`, `403` |
| `GET /api/v1/dashboard/calls` | `X-Hospital-ID` (`supervisor`) | Paginated active & recent calls | `200`, `401`, `403` |
| `GET /api/v1/dashboard/escalations` | `X-Hospital-ID` (`supervisor`) | Paginated escalation queue | `200`, `401`, `403` |
| `GET /api/v1/dashboard/audit-logs` | `X-Hospital-ID` (`supervisor`) | Searchable immutable audit logs | `200`, `401`, `403` |
| `GET /api/v1/events/stream` | `X-Hospital-ID` (`supervisor`), optional `Last-Event-ID` | SSE live operational event stream (`RealtimeEvent`) | `200`, `401`, `403` |

**Example — `GET /api/v1/events/stream` SSE Frame:**
```text
id: evt_01JXYZ9988
event: escalation.created
data: {"event_id":"evt_01JXYZ9988","event_type":"escalation.created","hospital_id":"11111111-1111-1111-1111-111111111111","branch_id":"aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa","occurred_at":"2026-12-01T09:02:15Z","payload":{"escalation_id":"22222222-2222-2222-2222-222222222222","severity":"CRITICAL","reason_code":"CLINICAL_RED_FLAG"}}
```
