# ANVAYA — Integration Decisions (Milestone 1.1)

> **Status:** Proposed for Person 1 & Person 2 alignment prior to Milestone 2 backend implementation.
> **Scope:** Cross-boundary contracts between Person 1 (FastAPI Backend) and Person 2 (LiveKit + Gemini/ADK Voice Agent & React Supervisor Dashboard).

---

## A. Voice Service Authentication

**Decision:** Use **short-lived service JWTs** (`Authorization: Bearer <jwt>`) for Voice Agent $\rightarrow$ Backend API calls, replacing long-lived static shared secrets.

### Required JWT Claims
| Claim | Description |
| :--- | :--- |
| `iss` | Token issuer identifier (e.g., `anvaya-voice-agent`) |
| `aud` | Target audience (e.g., `anvaya-backend-api`) |
| `sub` | Service principal / worker identity |
| `hospital_id` | Tenant hospital UUID (optional on pre-tenant `/hospitals/resolve`, required on tenant-scoped calls) |
| `branch_id` | Optional campus/branch UUID |
| `call_id` | Active call session UUID once created (optional during `/hospitals/resolve` and `POST /calls`) |
| `scopes` | Minimal space/array-delimited scopes required (e.g., `calls:write`, `patients:verify`, `appointments:write`, `safety:evaluate`, `escalations:create`) |
| `iat` | Issued-at Unix timestamp |
| `exp` | Short expiration timestamp (e.g., 5–15 minutes per token) |

### Security Rules
- **Least Privilege:** Each endpoint validates required `scopes`. Voice Agent tokens **must not** carry `supervisor:*` scopes and cannot invoke `POST /escalations/{id}/resolve` or `/dashboard/*`.
- **No Identity Conflation:** Claims inside a service JWT authenticate the *voice agent service*, **never** the *patient*. Patient identity proof remains strictly gated by `X-Verification-Token` issued after `/patients/verification/verify`.

---

## B. Real-Time Dashboard Events

**Decision:** Use **Server-Sent Events (SSE)** via `GET /api/v1/events/stream` as the initial server-to-client real-time transport for the React Supervisor Dashboard, paired with standard **REST** endpoints for all supervisor actions.

### Transport & Protocol Requirements
- **Endpoint:** `GET /api/v1/events/stream` (`Content-Type: text/event-stream`).
- **Tenant Isolation:** Filtered strictly by `X-Hospital-ID` (and optional `X-Branch-ID`) and verified supervisor JWT claims.
- **Structured Frames:** Every event carries an SSE `id` (`event_id`), `event` (`RealtimeEventType`), and JSON `data` conforming to `RealtimeEvent`.
- **Reconnection & Replay:** Clients reconnect natively with `Last-Event-ID`; the backend replays missed events within the short-term buffer window before streaming live updates (or signals dashboard to re-hydrate via `GET /dashboard/overview` if the cursor expired).
- **Heartbeats:** The backend emits periodic SSE comment heartbeats (e.g., `: heartbeat\n\n` every 15–20 seconds) to keep proxies/load balancers open.
- **Dashboard Actions via REST:** Claiming, resolving, or closing escalations uses `POST /api/v1/escalations/{escalation_id}/resolve` (and snapshot queries use `/dashboard/*`).
- **No WebSockets Yet:** WebSockets will not be introduced unless a concrete bidirectional low-latency dashboard requirement arises later.

---

## C. Patient Verification Fallback

**Decision:** Patient identity verification supports **only hospital-approved verification methods**, preferring registered-phone OTP first and falling back to **staff-assisted verification** when OTP cannot be completed.

### Rules
1. **Preferred Primary Method:** Registered-phone OTP (`SMS_OTP` or `WHATSAPP_OTP`, plus `EMAIL_OTP` where configured by hospital policy).
2. **Staff-Assisted Fallback (`STAFF_ASSISTED`):** If the caller cannot receive or complete OTP (no phone access, expired/locked attempts, network issue), the voice agent **must not** unlock PHI and must offer escalation to human reception staff for staff-assisted verification.
3. **Caller ID Is Not Authentication:** Inbound telephony CLI/ANI (`caller_number`) is stored solely as unverified metadata and never satisfies verification.
4. **No Universal DOB + MRN Bypass:** Date of Birth + MRN (`KBA`) must **not** be used alone as a universal fallback across tenants, because DOB/MRN can be exposed on printed slips or shared documents.

---

## D. Transcript and Handoff Data Minimization

**Decision:** Minimize sensitive patient data stored in handoff payloads and logs while preserving actionable clinical/operational context for human staff.

### Escalation Handoff Rules (`POST /api/v1/escalations`)
- **Concise Summary:** Required `summary` field summarizing why escalation occurred and what the caller needs.
- **Redacted, Bounded Transcript Excerpt:** `transcript_excerpt` must contain only the recent relevant turns (e.g., last 4–6 turns or max 2,000–4,000 characters), with sensitive secrets (OTPs, payment card digits, unrelated identifiers) redacted before submission.
- **Explicit Verification Status:** `is_patient_verified` must be passed explicitly on the escalation payload so receiving staff know immediately whether the caller's identity was verified.
- **Configurable Full Retention:** Full call transcript retention is disabled by default or governed strictly by per-hospital retention policy; backend logs must never log raw OTPs, verification tokens, or unnecessary PHI.

---

## E. Typed Client Generation

**Decision:** Both Person 2 consumers must generate typed backend clients directly from the committed, validated [`contracts/openapi.yaml`](../contracts/openapi.yaml):

- **Voice Agent (Python):** [`openapi-python-client`](https://github.com/openapi-generators/openapi-python-client)
- **Supervisor Dashboard (React / TypeScript):** [`openapi-typescript`](https://openapi-ts.dev/) paired with [`openapi-fetch`](https://openapi-ts.dev/openapi-fetch/)

### Governance Rule
- Hand-written ad-hoc HTTP payload dictionaries or unvalidated endpoint paths are prohibited across the Person 1 / Person 2 boundary.
- Any contract change requires updating `contracts/openapi.yaml`, validating it, and regenerating Person 2's typed clients.
