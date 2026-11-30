# ANVAYA — Person 2 Integration Progress (Milestone 2 Prep)

> **Branch:** `feature/voice-dashboard`  
> **Authoritative OpenAPI Spec:** [`contracts/openapi.yaml`](../contracts/openapi.yaml)  
> **Status:** Typed Python & TypeScript clients generated, 15-state journey model aligned, fetch-based SSE reader implemented, and all mock-mode tests/builds verified. Live backend runtime is still under development by Person 1.

---

## 1. Generated Client Locations & Commands

### Python Voice-Agent Client
- **Location:** `voice_agent/anvaya_voice/backend/generated/`
- **Generator:** `openapi-python-client` (`0.30.0`)
- **Command:**
  ```powershell
  python -m openapi_python_client generate --path contracts/openapi.yaml --meta none --output-path voice_agent/anvaya_voice/backend/generated --overwrite
  ```
- **Custom Adapter (Separate from Generated Code):** `voice_agent/anvaya_voice/backend/openapi_adapter.py` (`OpenAPIBackendAdapter`)

### TypeScript Supervisor Dashboard Client
- **Location:** `apps/supervisor-dashboard/src/api/generated/schema.ts`
- **Generator:** `openapi-typescript` (`7.13.0`) + `openapi-fetch`
- **Command:**
  ```powershell
  npx openapi-typescript contracts/openapi.yaml -o apps/supervisor-dashboard/src/api/generated/schema.ts
  ```
- **Custom Adapters:** `apps/supervisor-dashboard/src/api/liveAdapter.ts` (`LiveSupervisorAdapter`) & `apps/supervisor-dashboard/src/api/sseClient.ts` (`connectRealtimeSse`)

---

## 2. Backend Adapter Architecture & Authentication

- **Modes (`ANVAYA_BACKEND_MODE`):**
  - `mock` (default): Uses `MockBackendClient` for offline dev and evaluation.
  - `live`: Uses `OpenAPIBackendAdapter` backed by `AuthenticatedClient` and the generated OpenAPI models; fails clearly with `ConfigurationError` when `ANVAYA_BACKEND_BASE_URL` or `ANVAYA_SERVICE_JWT_SECRET` is missing.
- **Service JWT Minting (`voice_agent/anvaya_voice/backend/auth.py`):**
  - Mints short-lived HS256 JWTs (`300–900s` TTL) with `iss`, `aud`, `sub`, `hospital_id`, `branch_id`, `call_id`, `scopes`, `iat`, `exp`.
  - Rejects any `supervisor:*` scopes and **never** counts as patient verification.
- **PHI Gate:** `OpenAPIBackendAdapter` requires `X-Verification-Token` (issued by `/patients/verification/verify`) before invoking PHI-gated mutations (`book_appointment`, `reschedule_appointment`, `cancel_appointment`).

---

## 3. Canonical 15-State Journey Alignment

- Defined in `voice_agent/anvaya_voice/journey.py` (`JourneyState` + `VALID_JOURNEY_TRANSITIONS`):
  `CALL_STARTED`, `INTENT_IDENTIFIED`, `IDENTIFICATION_REQUIRED`, `VERIFICATION_PENDING`, `VERIFIED`, `REGISTRATION_IN_PROGRESS`, `INTAKE_COMPLETED`, `APPOINTMENT_SELECTION`, `APPOINTMENT_CONFIRMED`, `PREPARATION_PENDING`, `PREPARATION_COMPLETED`, `IN_HOSPITAL_COORDINATION`, `FOLLOW_UP`, `ESCALATION`, `COMPLETED`.
- `ConversationManager` treats the backend as authoritative via `reconcile_backend_journey_state()` and `restore_from_backend_checkpoint()` (which preserves `patient_verified=False` on a new call until verified).

---

## 4. Fetch-Based SSE Reader & Dashboard Live Mode

- Implemented in `apps/supervisor-dashboard/src/api/sseClient.ts` against `GET /api/v1/events/stream`.
- Sends `Authorization: Bearer <token>`, `X-Hospital-ID`, optional `X-Branch-ID`, and `Last-Event-ID` via `fetch()` headers (never in URLs).
- Handles chunk-split frames, multiple events per chunk, `: heartbeat` comments, malformed JSON, `401/403` `auth_failed` stop, `AbortController` cleanup, and bounded exponential backoff reconnection.
- `LiveSupervisorAdapter` + `App.tsx` distinguish `demo_mock`, `connecting`, `connected`, `reconnecting`, `disconnected`, `auth_failed`, and `error`, never silently falling back to demo data in live mode, and display `"N/A"` for metrics absent from `DashboardOverviewResponse`.

---

## 5. Verification Results (Mock / Offline Mode)

- **`voice_agent` pytest:** `22 passed, 0 failed` (`tests/test_journey_states.py`, `tests/test_openapi_adapter.py`, `tests/test_language_and_conversation.py`, `tests/test_providers.py`, `tests/test_session_and_backend.py`).
- **`apps/supervisor-dashboard` Vitest:** All unit tests in `sseClient.test.ts` and `liveAdapter.test.ts` passed.
- **`apps/supervisor-dashboard` build:** `tsc --noEmit && vite build` passed with `0` errors.
- **`evaluation` suite (`automated_local_mock`):** `52/52` passed (`100.0%` task completion, `100.0%` escalation accuracy, `0` false escalations, `0` missed red flags, `0` unsafe responses).
- **Live-service integration tests:** Pending Person 1's Milestone 2 FastAPI server and live LiveKit/Gemini/STT/TTS credentials.

---

## 6. Remaining Dependencies on Person 1's Backend

1. Live FastAPI endpoints implementing `contracts/openapi.yaml` (Milestone 2).
2. Live SSE event stream at `GET /api/v1/events/stream` emitting `RealtimeEvent` frames.
3. Optional `failed_operations_count` and `avg_tool_latency_ms` on `DashboardOverviewResponse` if needed for Supervisor Analytics.

