# ANVAYA — Backend Runtime Handoff & Live Integration Guide (Person 2)

> **Target Branch:** `feature/backend-platform`
> **Authoritative Contract:** [`contracts/openapi.yaml`](../contracts/openapi.yaml)
> **Compatible With:** Person 2 `feature/voice-dashboard` (`voice_agent/` generated Python OpenAPI client, `apps/supervisor-dashboard/` generated TypeScript types + fetch-based SSE reader + `LiveSupervisorAdapter`)

---

## 1. Base API & Documentation URLs

- **API v1 Base URL:** `http://127.0.0.1:8000/api/v1`
- **Health Check:** `GET http://127.0.0.1:8000/api/v1/health` *(note: root `/health` is not mounted; all routes live under `/api/v1` per `contracts/openapi.yaml`)*
- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **Live OpenAPI JSON:** `http://127.0.0.1:8000/openapi.json` (all 36 documented operations mounted)
- **Live SSE Stream:** `GET http://127.0.0.1:8000/api/v1/events/stream`

---

## 2. Windows PowerShell Startup Commands

```powershell
# 1. Configure local environment (never commit .env)
cd C:\ANVAYA
Copy-Item .env.example .env
# Edit .env and replace JWT_SECRET_KEY with a strong >=32-byte random secret

# 2. Start PostgreSQL 16 (bound strictly to 127.0.0.1:5432)
docker compose up -d postgres
docker compose ps

# 3. Apply migrations & seed synthetic hospital data
cd C:\ANVAYA\backend
py -3.12 -m alembic upgrade head
py -3.12 -m app.seed

# 4. Start the FastAPI server
py -3.12 -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

---

## 3. Database Setup & Seeded Synthetic Fixtures

- **Container:** `anvaya-postgres` (`postgres:16-alpine`), bound to `127.0.0.1:5432`.
- **Databases:**
  - `anvaya` — live development/demo database (`alembic current`: `0002_realtime_events (head)`).
  - `anvaya_test` — isolated PostgreSQL integration test database.
- **Seeded Demonstration Tenant (`py -3.12 -m app.seed`, repeatable/idempotent):**
  - **Hospital:** `Anvaya Multispecialty Hospital` (`code: anvaya-blr`, `hospital_id: 11111111-1111-1111-1111-111111111111`)
  - **Branches:**
    - `BLR-BGR` (`Bannerghatta Road Campus`, `branch_id: aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa`, DID `+918040001100`)
    - `BLR-WFD` (`Whitefield Campus`, `branch_id: bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb`, DID `+918040002200`)
  - **Departments:** `Cardiology`, `General Medicine`, `Orthopedics`, `Diagnostics & Lab`
  - **Doctors:** `Dr. Meenakshi Rao`, `Dr. Arjun Verma`, `Dr. Kavita Iyer`, `Dr. Rohan Deshmukh`
  - **Synthetic Returning Patient:** `MRN-2026-00412` (`+919876500001`, zero real PHI)
  - **Approved Knowledge Docs:** ICU visiting hours, Lipid Profile prep, Cashless insurance, OPD directions (plus 1 unapproved draft doc excluded from `/knowledge/query`).

---

## 4. Authentication Configuration & Service JWT Claims

The backend accepts short-lived signed JWTs (`Authorization: Bearer <jwt>`) using an explicit algorithm allowlist (`HS256` configured via `JWT_ALLOWED_ALGORITHMS` and signed with `JWT_SECRET_KEY` from `.env`).

### Voice Agent JWT (`voice_agent/`)
- `iss`: `anvaya-voice-agent` (`VOICE_AGENT_JWT_ISSUER`)
- `aud`: `anvaya-backend-api` (`VOICE_AGENT_JWT_AUDIENCE`)
- `sub`: worker subject (e.g., `livekit-voice-worker`)
- `role`: `voice_agent`
- `hospital_id`: tenant hospital UUID (optional on `/hospitals/resolve`; must match `X-Hospital-ID` when present)
- `branch_id`: optional branch UUID
- `call_id`: optional active call UUID
- `scopes`: `["calls:write", "patients:verify", "patients:write", "appointments:write", "journeys:write", "safety:evaluate", "escalations:create"]`
- `iat`, `exp`: short-lived timestamps (default 600s)

### Supervisor Dashboard JWT (`apps/supervisor-dashboard/`)
- `iss`: `anvaya-supervisor-auth` (`SUPERVISOR_JWT_ISSUER`)
- `aud`: `anvaya-backend-api`
- `sub`: staff identifier (e.g., `supervisor-web`)
- `role`: `supervisor` *(required for `/dashboard/*`, `/events/stream`, and `/escalations/{id}/resolve`)*
- `hospital_id`: tenant hospital UUID
- `scopes`: `["supervisor:read", "supervisor:write"]`
- `iat`, `exp`: issued-at & expiration timestamps

> **Security Rule:** A valid service JWT authenticates the *calling service*, **never** the patient.

---

## 5. Required Tenant & Verification Headers

| Header | Required On | Purpose |
| :--- | :--- | :--- |
| `Authorization: Bearer <jwt>` | All endpoints except `/api/v1/health` | Service or supervisor authentication |
| `X-Hospital-ID` | All endpoints except `/api/v1/health` and `/api/v1/hospitals/resolve` | Strict multi-tenant isolation (`400` if missing, `403 TENANT_MISMATCH` if mismatched with JWT) |
| `X-Branch-ID` | Required on `/appointments/availability`, `POST /appointments`, `/operations/queues`; optional elsewhere | Campus/branch isolation |
| `X-Verification-Token` | Required on `GET /patients/{id}`, `GET /appointments`, `POST /appointments`, `reschedule`, `cancel`, `/operations/billing`, `/operations/reports`, and patient-scoped `/operations/queues` | Cryptographic proof of completed patient verification (`403 PATIENT_NOT_VERIFIED` if missing/expired/mismatched) |
| `Idempotency-Key` | Required on `POST /patients`, `POST /appointments`, `reschedule`, `cancel`, `POST /escalations`, `POST /notifications` | Safe retries without duplicates (`409 IDEMPOTENCY_KEY_CONFLICT` if payload changes) |

---

## 6. Patient Verification Requirements

1. **Caller ID Is Never Identity:** `POST /api/v1/calls` stores `caller_number` as unverified telephony metadata and always initializes `is_patient_verified: false`.
2. **Non-PHI Lookup:** `POST /api/v1/patients/lookup` returns only `match_found`, signed short-lived `candidate_ref`, `masked_contact_hint`, and `available_methods` (`SMS_OTP`, `WHATSAPP_OTP`, `EMAIL_OTP`, `STAFF_ASSISTED`).
3. **Challenge & Token:** `POST /api/v1/patients/verification/start` + `verify` validates single-use expiring salted OTPs (rate-limited, never stored in plaintext) and returns `X-Verification-Token`. Failed/unavailable OTP falls back to `STAFF_ASSISTED` escalation (`POST /api/v1/escalations`).
4. **New Patient Registration:** `POST /api/v1/patients` requires `consent_recorded: true` and `Idempotency-Key`, returning a new `patient`, `journey_id`, and `verification_token`.

---

## 7. Important API Flow Examples

### A. Resolve Hospital & Start Call
```http
GET /api/v1/hospitals/resolve?did_number=%2B918040001100
Authorization: Bearer <voice_jwt>
```
```http
POST /api/v1/calls
Authorization: Bearer <voice_jwt>
X-Hospital-ID: 11111111-1111-1111-1111-111111111111
X-Branch-ID: aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa
Content-Type: application/json

{"external_call_sid":"lk-room-101","channel":"WEBRTC","language":"en"}
```

### B. Safety Evaluation & Escalation
```http
POST /api/v1/safety/evaluate
Authorization: Bearer <voice_jwt>
X-Hospital-ID: 11111111-1111-1111-1111-111111111111
Content-Type: application/json

{"call_id":"<call_id>","journey_id":"<journey_id>","utterance_text":"Severe chest pain and shortness of breath"}
```
On `requires_escalation: true`, post to `POST /api/v1/escalations` with `Idempotency-Key`, bounded redacted `transcript_excerpt`, and explicit `is_patient_verified`.

### C. Explicit-Confirmation Appointment Booking
```http
POST /api/v1/appointments
Authorization: Bearer <voice_jwt>
X-Hospital-ID: 11111111-1111-1111-1111-111111111111
X-Branch-ID: aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa
X-Verification-Token: <verification_token>
Idempotency-Key: idem-unique-uuid
Content-Type: application/json

{
  "call_id": "<call_id>",
  "journey_id": "<journey_id>",
  "patient_id": "<patient_id>",
  "slot_id": "<slot_id>",
  "consultation_type": "IN_PERSON",
  "explicit_confirmation": true
}
```

---

## 8. Real-Time SSE Event Endpoint (Fetch-Based SSE Reader)

- **Endpoint:** `GET /api/v1/events/stream`
- **Required Auth & Headers:** `Authorization: Bearer <supervisor_jwt>`, `X-Hospital-ID: <hospital_id>`, optional `X-Branch-ID: <branch_id>`, optional `Last-Event-ID: <event_id>`.
- **Browser Note:** Because standard browser `EventSource` cannot send custom `Authorization` or `X-Hospital-ID` headers, Person 2's fetch-based SSE reader (`fetch` + `ReadableStream` line parser) is the exact right client pattern.
- **Wire Format:**
  - Initial comment: `: connected\n\n`
  - Periodic keepalive: `: heartbeat\n\n` (every `SSE_HEARTBEAT_SECONDS`, default `15s`)
  - Events: `id: evt_...\nevent: <RealtimeEventType>\ndata: <RealtimeEvent JSON>\n\n`
- **Replay:** Backed by PostgreSQL `realtime_events` table—passing `Last-Event-ID` replays all missed tenant-scoped events in monotonic sequence order before streaming live events.

---

## 9. Live Integration Limitations

1. **Mock OTP & Notification Providers:** `POST /api/v1/patients/verification/start` and `POST /api/v1/notifications` use mock delivery adapters (`provider_name="mock"`); no live Twilio/WhatsApp/SMTP gateway is connected yet, and raw OTPs are never logged or returned in API responses.
2. **Synthetic HIS Fixtures:** OPD queues, billing invoices, and lab report readiness statuses are backed by PostgreSQL seed/mock HIS tables (`anvaya`) rather than a live hospital EHR/HIS.
3. **Knowledge Retrieval:** Uses deterministic keyword scoring (`KeywordApprovedKnowledgeAdapter`) over `knowledge_documents`; pgvector semantic embeddings (`PgVectorKnowledgeAdapterPlaceholder`) are not yet enabled.
4. **Error Format:** All `4xx`/`5xx` responses follow the OpenAPI `ErrorResponse` envelope (`{"error": {"code", "message", "details", "request_id", "timestamp"}}`).
