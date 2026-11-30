# ANVAYA — System Architecture & Patient-Journey Specification

> **Project:** ANVAYA — *Every patient journey, connected.*
> **Track:** CodeRed '26, Track 2 — The Autonomous Hospital Receptionist
> **Milestone:** Milestone 1 — Shared Architecture & API Contract

---

## 1. Product Architecture Overview

ANVAYA is an autonomous, multilingual hospital receptionist and patient-journey orchestration platform. It separates **conversational voice interaction** (Person 2) from **deterministic hospital orchestration, identity verification, safety enforcement, and state persistence** (Person 1) across a strict, typed HTTP+JSON and Server-Sent Events (SSE) boundary.

### Core Architectural Decision: Modular Monolith

For the backend (`backend/`), ANVAYA uses a **FastAPI Modular Monolith** backed by **PostgreSQL**:

1. **Strong Transactional Consistency:** Appointment slot revalidation, idempotent booking, patient verification state updates, journey state transitions, and audit logging execute inside single ACID PostgreSQL transactions.
2. **Low Latency for Voice:** Live voice conversations require sub-second tool round-trips; in-process domain calls avoid inter-microservice network hops and serialization overhead.
3. **Clear Module Boundaries:** Domain modules (`tenants`, `calls`, `patients`, `journey`, `appointments`, `knowledge`, `safety`, `escalations`, `operations`, `notifications`, `dashboard`, `audit`) communicate through explicit Python service interfaces and never bypass each other's invariants.
4. **Future Extraction Ready:** Because every hospital-specific operation is tenant-scoped and external HIS access goes through an adapter interface, high-load modules (e.g., notifications or HIS connectors) can be extracted later without changing the external OpenAPI contract.

---

## 2. High-Level System Architecture

```mermaid
flowchart LR
    Caller["Patient / Caller (PSTN / WebRTC)"] --> LK["LiveKit + STT/TTS (Person 2)"]
    LK --> ADK["Gemini + Google ADK Voice Agent (Person 2)"]

    ADK -->|"HTTPS REST (OpenAPI v1) + Bearer Auth + X-Hospital-ID"| API["FastAPI Modular Monolith (Person 1)"]

    subgraph Backend["ANVAYA Backend Modular Monolith (Person 1)"]
        API --> AuthTenant["Tenant & Auth Context + Idempotency"]
        AuthTenant --> Safety["Deterministic Safety Engine"]
        AuthTenant --> Journey["Patient-Journey State Machine"]
        AuthTenant --> Identity["Patient Lookup & Verification"]
        AuthTenant --> Appts["Appointment Orchestration"]
        AuthTenant --> Knowledge["Approved Knowledge Retrieval"]
        AuthTenant --> Ops["Hospital Operations (Queue / Billing / Reports)"]
        AuthTenant --> Escalation["Human Escalation & Handoff"]
        AuthTenant --> Notify["Notification Dispatcher"]
        Safety --> Audit["Append-Only Audit Log"]
        Journey --> Audit
        Identity --> Audit
        Appts --> Audit
        Escalation --> Audit
        Ops --> HIS["Hospital Integration Adapter (Mock HIS / HL7 / FHIR)"]
    end

    Backend --> PG[("PostgreSQL (Primary SoR)")]
    Backend -->|"SSE /api/v1/events/stream + REST"| Dash["React Supervisor Dashboard (Person 2)"]
    Staff["Hospital Reception / Triage Staff"] --> Dash
```

---

## 3. Major System Components & Responsibilities

| Component | Owner | Responsibilities |
| :--- | :--- | :--- |
| **LiveKit Voice Pipeline & STT/TTS (`voice_agent/`)** | Person 2 | Audio transport, speech-to-text, text-to-speech, barge-in / interruption handling, language detection. |
| **Gemini + Google ADK Agent (`voice_agent/`)** | Person 2 | Conversational intent understanding, multilingual dialogue, slot extraction, calling typed backend tools (`openapi-python-client`), relaying verified/approved responses naturally. |
| **FastAPI API Gateway & Middleware (`backend/`)** | Person 1 | Request validation (Pydantic v2), short-lived service JWT & supervisor JWT auth, `X-Hospital-ID` / `X-Branch-ID` tenant resolution, correlation IDs, `Idempotency-Key` enforcement, structured error envelopes. |
| **Calls & Tenants Module** | Person 1 | Dialed-number (DID) to hospital/branch resolution, call session lifecycle (`call_id`), linking calls to persisted patient journeys. |
| **Patients & Verification Module** | Person 1 | Candidate lookup (non-PHI), hospital-approved OTP challenge issuance & verification (`STAFF_ASSISTED` fallback via escalation), verification-token issuance, new patient registration, strict PHI access gating. |
| **Patient-Journey State Machine** | Person 1 | Authoritative lifecycle state transitions (`CALL_STARTED` to `COMPLETED`), transition guards, cross-call persistence, escalation interruption & recovery. |
| **Appointments Module** | Person 1 | Department/doctor discovery, real-time slot availability, atomic slot revalidation (`SELECT ... FOR UPDATE`), explicit-confirmation gate, idempotent booking, reschedule, cancellation. |
| **Approved Knowledge Module** | Person 1 | Retrieval strictly over hospital-approved documents (hours, prep rules, insurance, policies) with citation metadata and non-fabrication fallback (`found: false`). |
| **Deterministic Safety Engine** | Person 1 | LLM-independent rule/keyword/vital-flag evaluator (`risk_level`, `requires_escalation`, deterministic safe guidance). |
| **Escalations Module** | Person 1 | Structured human handoff creation, SLA priority assignment, supervisor claim/resolution, optional journey resumption. |
| **Hospital Operations & Integration Adapter** | Person 1 | Port/adapter interface for OPD queues, billing summaries, and lab/imaging report statuses. |
| **Notifications & Audit Module** | Person 1 | Outbound SMS/WhatsApp/Email dispatch with idempotency; immutable append-only audit trail for sensitive actions. |
| **Dashboard & Event Stream Module** | Person 1 | Operational snapshot endpoints and SSE real-time event fan-out for the React supervisor dashboard. |
| **React Supervisor Dashboard** | Person 2 | Live call monitor, escalation queue, patient-journey inspection, supervisor claim/resolve actions, audit log viewer. |
| **Evaluation Framework** | Person 2 | Automated dialogue, safety, latency, and multilingual regression evaluation. |

---

## 4. End-to-End Voice & Backend Data Flow

```mermaid
sequenceDiagram
    autonumber
    participant C as Caller
    participant VA as Voice Agent (Person 2)
    participant BE as FastAPI Backend (Person 1)
    participant SF as Safety Engine
    participant DB as PostgreSQL
    participant SD as Supervisor Dashboard (Person 2)

    C->>VA: Dials hospital number & speaks
    VA->>BE: GET /api/v1/hospitals/resolve?did_number=...
    BE-->>VA: hospital_id, branch_id, timezone, languages
    VA->>BE: POST /api/v1/calls (X-Hospital-ID)
    BE->>DB: Create call_session & patient_journey (CALL_STARTED)
    BE-->>SD: SSE event: call.started
    BE-->>VA: call_id, journey_id, state=CALL_STARTED

    loop Every Caller Turn (Before Clinical/Operational Action)
        VA->>BE: POST /api/v1/safety/evaluate (transcript / indicators)
        BE->>SF: Run deterministic rules (no LLM)
        alt Critical / High Risk Detected
            SF-->>BE: requires_escalation=true, risk_level=CRITICAL
            BE-->>VA: IMMEDIATE_ESCALATION + safe guidance
            VA->>BE: POST /api/v1/escalations (structured handoff)
            BE->>DB: Transition journey -> ESCALATION + audit log
            BE-->>SD: SSE event: escalation.created
        else Safe to Proceed
            BE-->>VA: risk_level=NONE/LOW, action=CONTINUE
        end
    end

    VA->>BE: POST /api/v1/patients/lookup (phone/MRN)
    Note over BE: Returns masked challenge hints only. ZERO PHI returned.
    VA->>BE: POST /api/v1/patients/verification/start (OTP)
    C->>VA: Provides OTP code
    VA->>BE: POST /api/v1/patients/verification/verify
    BE->>DB: Mark call verification=VERIFIED, transition journey -> VERIFIED
    BE-->>VA: verification_token + verified patient_id

    VA->>BE: GET /api/v1/appointments/availability
    BE-->>VA: Available slots
    VA->>C: Reads options & asks for explicit confirmation
    C->>VA: "Yes, confirm Tuesday 10:30 AM with Dr. Rao."
    VA->>BE: POST /api/v1/appointments (Idempotency-Key, explicit_confirmation=true)
    BE->>DB: Lock slot -> Revalidate -> Commit booking -> Audit log -> APPOINTMENT_CONFIRMED
    BE-->>SD: SSE event: appointment.booked
    BE-->>VA: Confirmed appointment + prep summary
```

---

## 5. AI vs. Deterministic Responsibilities

ANVAYA enforces a strict boundary between probabilistic conversational AI and deterministic backend execution:

| Concern | AI / Voice Agent (Person 2) | Deterministic Backend (Person 1) |
| :--- | :--- | :--- |
| **Speech & Language** | Multilingual STT/TTS, turn-taking, barge-in, natural phrasing. | Language metadata storage, template localization selection. |
| **Intent Extraction** | Classifies caller goal and extracts candidate parameters (doctor, date, phone). | Validates parameters against schemas and enforces allowed journey transitions. |
| **Identity & Privacy** | Prompts caller for phone/MRN and OTP; never assumes Caller ID = identity. | Executes lookup, generates/verifies OTP, gates all PHI behind `VERIFIED` session. |
| **Medical & Emergency Safety** | Sends every relevant utterance/signal to `/safety/evaluate` and follows returned action. | Runs deterministic keyword, red-flag, and severity rules **independently of Gemini**; forces escalation on triggers. |
| **Medical Advice** | **Prohibited.** Never diagnoses, prescribes, or interprets lab results. | Enforces non-diagnostic guidance strings and report-status-only outputs. |
| **Hospital Facts** | Queries `/knowledge/query` and speaks only retrieved facts. | Searches approved docs only; returns `found: false` when absent so facts are never fabricated. |
| **Appointment Booking** | Collects explicit verbal confirmation before calling booking endpoint. | Revalidates slot inside DB lock, enforces `explicit_confirmation=true`, guarantees idempotency. |
| **Journey State** | Reads `allowed_next_states` from backend to guide dialogue flow. | Owns state machine persistence, transition validation (`409` on illegal jump), and audit history. |
| **Audit & Compliance** | Passes `call_id` and correlation metadata. | Records immutable audit logs for verification, bookings, cancellations, safety alerts, and escalations. |

---

## 6. Database Responsibilities (PostgreSQL)

PostgreSQL is the single source of record for all operational, journey, safety, and audit state:

1. **Multi-Tenant Isolation:** Core operational tables (`branches`, `departments`, `doctors`, `patients`, `call_sessions`, `patient_journeys`, `appointments`, `knowledge_documents`, `escalations`, `notifications`, `audit_logs`) carry `hospital_id` (and `branch_id` where branch-scoped). Queries filter strictly by validated `X-Hospital-ID`.
2. **Idempotency Store (`idempotency_records`):** Keyed by `(hospital_id, endpoint_key, idempotency_key)` storing request hash and serialized response so network/voice-tool retries never double-book appointments or send duplicate notifications.
3. **Concurrency & Slot Locking:** Appointment booking and rescheduling lock target slot rows via `SELECT ... FOR UPDATE` (or unique partial index on `(slot_id)` where status is active) so concurrent calls cannot book the same slot.
4. **Journey Persistence:** `patient_journeys` stores the active state, checkpoint metadata, linked `patient_id`, and `last_call_id`. `journey_state_transitions` stores every transition chronologically.
5. **Immutable Audit Trail (`audit_logs`):** Append-only records capturing `actor_type` (`VOICE_AGENT`, `SUPERVISOR`, `SYSTEM`), `actor_id`, `action`, `resource_type`, `resource_id`, `hospital_id`, `call_id`, `ip/trace_id`, and sanitized metadata (never storing raw OTPs or secrets).

---

## 7. Hospital Integration Strategy (Port & Adapter Pattern)

To avoid coupling ANVAYA's domain logic to a single Hospital Information System (HIS):

- **Internal Domain Ports:** `AppointmentsPort`, `QueuePort`, `BillingPort`, `ReportsPort`, `PatientDirectoryPort`.
- **Milestone 2 Adapter (`MockHISAdapter`):** Backed by PostgreSQL tables seeded from `data/` so hackathon demos, load tests, and supervisor workflows work deterministically end-to-end.
- **Production Adapter Path (`FHIR / HL7 / Vendor REST`):** Implements the exact same port interfaces with strict timeouts, idempotency pass-through, and graceful degradation (if an external HIS times out, the backend returns a structured `503 HIS_UNAVAILABLE` and offers safe escalation rather than hallucinating status).

---

## 8. Patient-Journey State Machine

### 8.1 Canonical States (15 States)

| State | Meaning | PHI Exposed? | Persistence Across Calls |
| :--- | :--- | :--- | :--- |
| `CALL_STARTED` | Call session initialized; hospital/branch resolved or pending. | No | Yes (creates/resumes journey link) |
| `INTENT_IDENTIFIED` | Primary caller intent classified (booking, reschedule, cancel, queue, billing, report, FAQ, emergency). | No | Yes |
| `IDENTIFICATION_REQUIRED` | Intent requires patient identity; caller asked for phone/MRN/identifier. | No | Yes |
| `VERIFICATION_PENDING` | Patient candidate found; hospital-approved OTP challenge issued and awaiting caller response. | No | Yes |
| `VERIFIED` | Caller identity cryptographically/OTP verified for this call session. | Yes (session-scoped) | State persists; **re-verification required on new call** |
| `REGISTRATION_IN_PROGRESS` | New patient onboarding / demographic capture underway. | Limited to current caller input | Yes |
| `INTAKE_COMPLETED` | Pre-booking / triage administrative intake details captured (reason for visit, preferred branch/language). | Yes (verified only) | Yes |
| `APPOINTMENT_SELECTION` | Exploring departments, doctors, and available slots prior to explicit confirmation. | Yes (if patient-specific) | Yes |
| `APPOINTMENT_CONFIRMED` | Slot revalidated, explicit confirmation recorded, booking committed in DB. | Yes (verified only) | Yes |
| `PREPARATION_PENDING` | Patient has confirmed visit requiring pre-visit prep (fasting, docs, arrival time) not yet acknowledged. | Yes (verified only) | Yes |
| `PREPARATION_COMPLETED` | Patient acknowledged / completed pre-visit preparation checklist. | Yes (verified only) | Yes |
| `IN_HOSPITAL_COORDINATION` | Day-of-visit coordination (OPD queue token, check-in, directions, report pickup, billing desk). | Yes (verified only) | Yes |
| `FOLLOW_UP` | Post-visit coordination (report readiness check, follow-up booking, post-discharge instructions). | Yes (verified only) | Yes |
| `ESCALATION` | Handed off to human staff due to safety trigger, verification failure, distress, or complex request. | Staff-only on dashboard | Yes (open until resolved) |
| `COMPLETED` | Journey closed cleanly (terminal state). | Closed | Terminal |

### 8.2 State Transition Diagram

```mermaid
stateDiagram-v2
    [*] --> CALL_STARTED
    CALL_STARTED --> INTENT_IDENTIFIED
    CALL_STARTED --> ESCALATION : Urgent Safety / Human Request

    INTENT_IDENTIFIED --> IDENTIFICATION_REQUIRED : Needs Patient Record
    INTENT_IDENTIFIED --> APPOINTMENT_SELECTION : General Slot Discovery
    INTENT_IDENTIFIED --> COMPLETED : General FAQ Resolved
    INTENT_IDENTIFIED --> ESCALATION

    IDENTIFICATION_REQUIRED --> VERIFICATION_PENDING : Candidate Found
    IDENTIFICATION_REQUIRED --> REGISTRATION_IN_PROGRESS : New Patient
    IDENTIFICATION_REQUIRED --> ESCALATION

    VERIFICATION_PENDING --> VERIFIED : Challenge Passed
    VERIFICATION_PENDING --> IDENTIFICATION_REQUIRED : Retry Lookup
    VERIFICATION_PENDING --> ESCALATION : Max Attempts Exceeded

    REGISTRATION_IN_PROGRESS --> VERIFIED : Registration & Contact Verified
    REGISTRATION_IN_PROGRESS --> ESCALATION

    VERIFIED --> INTAKE_COMPLETED : Intake Captured
    VERIFIED --> APPOINTMENT_SELECTION : Direct Booking/Reschedule
    VERIFIED --> IN_HOSPITAL_COORDINATION : Queue/Billing/Report Enquiry
    VERIFIED --> FOLLOW_UP : Post-Visit Enquiry
    VERIFIED --> COMPLETED : Simple Verified Enquiry Done
    VERIFIED --> ESCALATION

    INTAKE_COMPLETED --> APPOINTMENT_SELECTION
    INTAKE_COMPLETED --> IN_HOSPITAL_COORDINATION
    INTAKE_COMPLETED --> ESCALATION

    APPOINTMENT_SELECTION --> APPOINTMENT_CONFIRMED : Slot Revalidated + Explicit Confirm
    APPOINTMENT_SELECTION --> IDENTIFICATION_REQUIRED : Guest Wants to Book (Must Verify)
    APPOINTMENT_SELECTION --> COMPLETED : Caller Declines / Cancels Flow
    APPOINTMENT_SELECTION --> ESCALATION

    APPOINTMENT_CONFIRMED --> PREPARATION_PENDING : Prep Required
    APPOINTMENT_CONFIRMED --> PREPARATION_COMPLETED : No Prep Needed
    APPOINTMENT_CONFIRMED --> IN_HOSPITAL_COORDINATION : Same-Day Walk-In
    APPOINTMENT_CONFIRMED --> COMPLETED : Caller Done
    APPOINTMENT_CONFIRMED --> ESCALATION

    PREPARATION_PENDING --> PREPARATION_COMPLETED : Prep Confirmed
    PREPARATION_PENDING --> IN_HOSPITAL_COORDINATION : Arrived at Hospital
    PREPARATION_PENDING --> ESCALATION

    PREPARATION_COMPLETED --> IN_HOSPITAL_COORDINATION : Day-of-Visit Arrival
    PREPARATION_COMPLETED --> COMPLETED
    PREPARATION_COMPLETED --> ESCALATION

    IN_HOSPITAL_COORDINATION --> FOLLOW_UP : Visit Finished
    IN_HOSPITAL_COORDINATION --> COMPLETED
    IN_HOSPITAL_COORDINATION --> ESCALATION

    FOLLOW_UP --> APPOINTMENT_SELECTION : Book Follow-Up
    FOLLOW_UP --> COMPLETED
    FOLLOW_UP --> ESCALATION

    ESCALATION --> VERIFIED : Supervisor Resolves & Resumes
    ESCALATION --> APPOINTMENT_SELECTION : Supervisor Resumes Booking
    ESCALATION --> IN_HOSPITAL_COORDINATION : Supervisor Resumes Coordination
    ESCALATION --> COMPLETED : Supervisor Closes Handoff
```

### 8.3 Valid Transitions, Guards & Invalid Transitions

| From State | Allowed Next States | Mandatory Guards |
| :--- | :--- | :--- |
| `CALL_STARTED` | `INTENT_IDENTIFIED`, `ESCALATION`, `COMPLETED` | Valid active `call_id` and `hospital_id`. |
| `INTENT_IDENTIFIED` | `IDENTIFICATION_REQUIRED`, `APPOINTMENT_SELECTION`, `COMPLETED`, `ESCALATION` | `intent` recorded on journey. |
| `IDENTIFICATION_REQUIRED` | `VERIFICATION_PENDING`, `REGISTRATION_IN_PROGRESS`, `ESCALATION`, `COMPLETED` | Candidate lookup attempted or new patient declared. |
| `VERIFICATION_PENDING` | `VERIFIED`, `IDENTIFICATION_REQUIRED`, `ESCALATION`, `COMPLETED` | Transition to `VERIFIED` **only** allowed via `/patients/verification/verify` success. |
| `REGISTRATION_IN_PROGRESS` | `VERIFIED`, `ESCALATION`, `COMPLETED` | Required registration fields saved + contact verified. |
| `VERIFIED` | `INTAKE_COMPLETED`, `APPOINTMENT_SELECTION`, `IN_HOSPITAL_COORDINATION`, `FOLLOW_UP`, `COMPLETED`, `ESCALATION` | Active call verification flag is `true`. |
| `INTAKE_COMPLETED` | `APPOINTMENT_SELECTION`, `IN_HOSPITAL_COORDINATION`, `ESCALATION`, `COMPLETED` | Intake payload persisted. |
| `APPOINTMENT_SELECTION` | `APPOINTMENT_CONFIRMED`, `IDENTIFICATION_REQUIRED`, `COMPLETED`, `ESCALATION` | `APPOINTMENT_CONFIRMED` **requires** verified patient + explicit confirmation + atomic booking commit. |
| `APPOINTMENT_CONFIRMED` | `PREPARATION_PENDING`, `PREPARATION_COMPLETED`, `IN_HOSPITAL_COORDINATION`, `COMPLETED`, `ESCALATION` | Linked `appointment_id` exists in confirmed state. |
| `PREPARATION_PENDING` | `PREPARATION_COMPLETED`, `IN_HOSPITAL_COORDINATION`, `ESCALATION`, `COMPLETED` | Prep acknowledgement timestamp recorded for `PREPARATION_COMPLETED`. |
| `PREPARATION_COMPLETED` | `IN_HOSPITAL_COORDINATION`, `COMPLETED`, `ESCALATION` | — |
| `IN_HOSPITAL_COORDINATION` | `FOLLOW_UP`, `COMPLETED`, `ESCALATION` | Active verification required for patient-specific queue/billing/reports. |
| `FOLLOW_UP` | `APPOINTMENT_SELECTION`, `COMPLETED`, `ESCALATION` | — |
| `ESCALATION` | `VERIFIED`, `APPOINTMENT_SELECTION`, `IN_HOSPITAL_COORDINATION`, `COMPLETED` | Only supervisor/staff (`supervisor` role) may transition out of `ESCALATION`. |
| `COMPLETED` | *(None — Terminal)* | All transition attempts from `COMPLETED` return `409 INVALID_STATE_TRANSITION`. |

**Explicitly Forbidden Transitions (Examples returning `409 INVALID_STATE_TRANSITION`):**
- `CALL_STARTED` -> `APPOINTMENT_CONFIRMED` (cannot skip identification, verification, selection, and confirmation)
- `IDENTIFICATION_REQUIRED` -> `VERIFIED` (cannot bypass `VERIFICATION_PENDING` / OTP verification)
- `APPOINTMENT_SELECTION` -> `APPOINTMENT_CONFIRMED` without verified patient and committed booking
- Any non-supervisor attempt to leave `ESCALATION`
- Any transition out of `COMPLETED`

### 8.4 Escalation Interruption, Cross-Call Persistence & Disconnection Recovery

1. **Urgent Escalation Interruption:** Any non-terminal state may transition immediately to `ESCALATION` when `/safety/evaluate` returns `requires_escalation=true`, verification fails repeatedly, or the caller requests a human. The backend snapshots `previous_state` inside `journey.checkpoint` so a supervisor can inspect exact context and optionally resume automated coordination after resolution.
2. **Disconnection Recovery:** If the voice call drops abruptly (`POST /calls/{call_id}/end` with `end_reason: CALL_DROPPED` or connection timeout), the `patient_journey` record remains persisted in PostgreSQL in its last committed state (e.g., `APPOINTMENT_SELECTION`, `PREPARATION_PENDING`, or `ESCALATION`).
3. **Cross-Call Re-Entry & Security Rule:** When the patient calls back later:
   - A new `call_id` starts in `CALL_STARTED`.
   - Caller ID alone **never** unlocks PHI or resumes `VERIFIED` privileges automatically.
   - Once the caller passes `/patients/verification/verify`, the backend links the new `call_id` to the patient's open `journey_id` (if resumable) and exposes the persisted checkpoint (`PREPARATION_PENDING`, `APPOINTMENT_CONFIRMED`, `IN_HOSPITAL_COORDINATION`, `FOLLOW_UP`, etc.) safely.

---

## 9. Independent Safety & Human Escalation Path

1. **Zero LLM Dependency:** Safety rules run deterministically inside the backend (`POST /api/v1/safety/evaluate`) using curated clinical red-flag rulesets (e.g., chest pain + shortness of breath, stroke indicators, active bleeding, suicidal ideation, pediatric high fever/unresponsiveness, anaphylaxis), multilingual keyword/pattern banks, and administrative risk triggers (3x failed OTP, abusive speech, explicit human request).
2. **Mandatory Pre-Action Evaluation:** The voice agent evaluates caller turns through `/safety/evaluate` before advancing normal booking/FAQ flows whenever symptoms, distress, or escalation cues appear.
3. **Structured Escalation Handoff:** Calling `POST /api/v1/escalations` creates a durable escalation record containing `severity` (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`), `reason_code`, `is_patient_verified`, concise `summary`, a bounded/redacted `transcript_excerpt` (recent relevant turns only), and `recommended_next_action`, transitions the journey to `ESCALATION`, logs an audit entry, and pushes an immediate SSE alert to the supervisor dashboard.

---

## 10. Real-Time Dashboard Event Flow

1. **Initial Hydration:** Upon opening, the React Supervisor Dashboard calls REST snapshots:
   - `GET /api/v1/dashboard/overview`
   - `GET /api/v1/dashboard/calls`
   - `GET /api/v1/dashboard/escalations`
2. **Live Event Stream:** The dashboard subscribes to `GET /api/v1/events/stream` (`text/event-stream`, SSE) scoped by `X-Hospital-ID` (and optional `X-Branch-ID`).
3. **Resilient Reconnection & Heartbeats:** Every SSE frame includes an `id:` cursor (`event_id`) and periodic keepalive heartbeats. On browser reconnect, passing `Last-Event-ID` replays missed events from the short-term event buffer before resuming live streaming.
4. **Canonical Event Types:** `call.started`, `call.ended`, `journey.transitioned`, `safety.flagged`, `escalation.created`, `escalation.resolved`, `appointment.booked`, `appointment.rescheduled`, `appointment.cancelled`, `queue.updated`.
