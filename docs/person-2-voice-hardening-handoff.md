# ANVAYA — Person 2 Voice Integration Handoff (Post-Hardening)

> **Audience:** Person 2 (`feature/live-voice-integration`, owning `voice_agent/`, `apps/supervisor-dashboard/`, `evaluation/`)
> **Authoritative Contract:** [`contracts/openapi.yaml`](../contracts/openapi.yaml)
> **Backend Branch:** `feature/backend-hardening` -> PR target `integration/full-stack`
> **Inspected Remote Head:** `origin/feature/live-voice-integration` @ `2366a4c` (read-only)

---

## 1. Backend Base URL & Live Configuration

- **Single-Laptop Development (`voice_agent/.env`, gitignored):**
  - `ANVAYA_BACKEND_MODE=live`
  - `ANVAYA_BACKEND_BASE_URL=http://127.0.0.1:8000/api/v1`
  - `ANVAYA_SERVICE_JWT_ISSUER=anvaya-voice-agent`
  - `ANVAYA_SERVICE_JWT_AUDIENCE=anvaya-backend-api`
  - `ANVAYA_SERVICE_SUBJECT=anvaya-voice-worker`
  - `ANVAYA_HOSPITAL_ID=11111111-1111-1111-1111-111111111111`
  - `ANVAYA_BRANCH_ID=aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa` *(Bannerghatta Road Campus, `BLR-BGR`, DID `+918040001100`; Whitefield Campus `BLR-WFD` is `bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb`, DID `+918040002200`)*
  - `ANVAYA_SERVICE_JWT_SECRET=<obtained out-of-band matching backend JWT_SECRET_KEY; never commit or paste in docs/logs>`
- **Two-Laptop LAN Development:** Replace `127.0.0.1` with Person 1's active host IP (e.g., `http://<person1-lan-ip>:8000/api/v1`).

---

## 2. Authentication, Role & Scope Requirements

The backend validates `Authorization: Bearer <jwt>` (`HS256`, explicit allowlist) on all routes except `GET /api/v1/health`. `require_scopes` enforces strict set inclusion and **rejects missing (`None`) or empty (`[]`) `scopes` claims with `403 INSUFFICIENT_ROLE`**.

### Required Service JWT Claims (`voice_agent/anvaya_voice/backend/auth.py`)
`OpenAPIBackendAdapter._build_client()` mints short-lived HS256 JWTs (`ttl_seconds` enforced `300–900s`, default `600s`):
- `iss`: `"anvaya-voice-agent"` *(supervisor dashboard uses `"anvaya-supervisor-auth"`)*
- `aud`: `"anvaya-backend-api"`
- `sub`: worker subject (e.g. `"anvaya-voice-worker"`)
- `role`: `"voice_agent"` (must never carry `"supervisor"` role or `supervisor:*` scopes)
- `hospital_id`: resolved hospital UUID (optional only on `GET /api/v1/hospitals/resolve`; must match `X-Hospital-ID` once set)
- `branch_id`: optional branch UUID (must match `X-Branch-ID` when both are sent)
- `call_id`: active call UUID once `start_call()` succeeds
- `scopes`: list including **`DEFAULT_VOICE_SCOPES`**:
  `hospitals:read`, `calls:write`, `patients:lookup`, `patients:verify`, `patients:write`, `journeys:read`, `journeys:write`, `appointments:read`, `appointments:write`, `knowledge:read`, `safety:evaluate`, `escalations:create`, `notifications:create`
- `iat`, `exp`: integer UNIX timestamps

### Enforced Route-to-Scope Mapping

| Endpoints | Auth / Role Dependency | Enforced Scope | Tenant & Verification Headers |
| :--- | :--- | :--- | :--- |
| `GET /api/v1/health` | Public (no JWT) | None | None |
| `GET /api/v1/hospitals/resolve` | `get_service_principal` | None | None |
| `POST /api/v1/calls`, `POST /api/v1/calls/{call_id}/end` | `get_service_principal` + `get_tenant_context` | `calls:write` | `X-Hospital-ID` |
| `POST /api/v1/patients/verification/start`, `POST /api/v1/patients/verification/verify` | `get_service_principal` + `get_tenant_context` | `patients:verify` | `X-Hospital-ID` |
| `POST /api/v1/patients` | `get_service_principal` + `get_tenant_context` | `patients:write` | `X-Hospital-ID`, `Idempotency-Key` |
| `POST /api/v1/appointments`, `POST /api/v1/appointments/{id}/reschedule`, `POST /api/v1/appointments/{id}/cancel` | `get_service_principal` + same-call `get_required_verified_patient` | `appointments:write` | `X-Hospital-ID` (+ `X-Branch-ID` on `POST`), `X-Verification-Token`, `Idempotency-Key` |
| `GET /api/v1/patients/{id}`, `GET /api/v1/appointments`, `GET /api/v1/operations/billing`, `GET /api/v1/operations/reports` | `get_service_principal` + `get_tenant_context` + `get_required_verified_patient` | None *(uses `X-Verification-Token` PHI gate)* | `X-Hospital-ID`, `X-Verification-Token` |
| Read/aux routes (`POST /patients/lookup`, `GET /hospitals/{id}/branches`, `/departments`, `/doctors`, `/calls/{id}`, `/journeys/*`, `/appointments/availability`, `GET /appointments/{id}`, `/operations/queues`, `/knowledge/query`, `/safety/evaluate`, `POST /escalations`, `GET /escalations/{id}`, `POST /notifications`) | `get_service_principal` + tenant check | None *(compatible with both `auth.py` and [`mint_dev_token.py`](../backend/scripts/mint_dev_token.py))* | `X-Hospital-ID` (+ `X-Branch-ID` where branch-scoped) |
| `GET /api/v1/dashboard/*`, `GET /api/v1/events/stream` | `require_roles("supervisor")` | `supervisor:read` | `X-Hospital-ID` (+ optional `X-Branch-ID` / `Last-Event-ID`) |
| `POST /api/v1/escalations/{escalation_id}/resolve` | `require_roles("supervisor")` | `supervisor:write` | `X-Hospital-ID` |

> **Scope Verification Status:** Verified directly against `origin/feature/live-voice-integration` @ `2366a4c`: `DEFAULT_VOICE_SCOPES` in `voice_agent/anvaya_voice/backend/auth.py` already emits every enforced voice scope (`calls:write`, `patients:verify`, `patients:write`, `appointments:write`) and matches issuer/audience/expiry requirements (`iss="anvaya-voice-agent"`, `aud="anvaya-backend-api"`, `ttl=600s`). No missing scope or claim was found.

---

## 3. Verification Status of Person 2 Commit `2366a4c` (`feature/live-voice-integration`)

Read-only inspection of `2366a4c` confirms Person 2 has **already implemented** the core fixes for Issue A and Issue B in `feature/live-voice-integration` (note: those commits have not yet been merged into `integration/full-stack`):

### Issue A — `consultation_type` Preservation (Already Fixed in `2366a4c`)
- `voice_agent/anvaya_voice/backend/interface.py` adds `AvailableSlot(slot_id, consultation_type, doctor_name, department_name, start_time, end_time, available)`.
- `OpenAPIBackendAdapter.check_availability()` builds `AvailableSlot` records, indexes them in `self._slot_catalog`, and returns `details["available_slots"]`.
- `ConversationManager.select_slot()` / `set_pending_action()` in `voice_agent/anvaya_voice/conversation.py` propagate `selected_slot.consultation_type` into `PendingAction.payload`.
- `submit_confirmed_action("book_appointment", ...)` removes the silent `"IN_PERSON"` fallback, resolves `consultation_type` from payload or `_slot_catalog`, and returns `MISSING_CONSULTATION_TYPE` if absent.
- `voice_agent/tests/test_hardening_regression.py` tests `IN_PERSON`, `DIAGNOSTIC_LAB`, and `TELECONSULTATION` via mocked transport.

### Issue B — Verification Token Lifecycle & Call Binding (Already Fixed in `2366a4c`)
- Backend hardening (`feature/backend-hardening`):
  1. `POST /api/v1/calls/{call_id}/end` immediately sets `revoked_at` on active `VerificationSession` rows for `call_id` (`403 PATIENT_NOT_VERIFIED` on stale replay).
  2. `POST /api/v1/appointments`, `/reschedule`, `/cancel` reject non-supervisor tokens whose claim `call_id != payload.call_id` (`403 PATIENT_NOT_VERIFIED`).
- Person 2 `2366a4c` adapter fixes:
  1. `OpenAPIBackendAdapter` tracks `verified_call_id` and provides `clear_verification()`, called in `start_call()`, `end_call()`, and verification-failure `_error_result()` responses (including `"PATIENT_NOT_VERIFIED"`).
  2. `_require_verification_token()` enforces `self.call_id is not None and self.verified_call_id == self.call_id`, clearing stale tokens and raising `PermissionError` on cross-call replay.
  3. `ConversationManager.restore_from_backend_checkpoint(..., is_patient_verified_this_call=False)` restores non-terminal journey state without inheriting prior-call verification.
  4. `voice_agent/tests/test_hardening_regression.py` covers `end_call()` revocation, cross-call replay blocking, reconnection checkpoint state, and expiry clearing.

### Remaining Alignment Notes for Person 2 (Before Merging `feature/live-voice-integration`)
1. **Merge sequence:** Merge PRs for both `feature/backend-hardening` and `feature/live-voice-integration` into `integration/full-stack` (the `2366a4c` fixes are not yet on `integration/full-stack`).
2. **Error code alignment in mocked regression tests (`contracts/openapi.yaml`):**
   - Backend returns **`409 SLOT_TYPE_MISMATCH`** (not `422 CONSULTATION_TYPE_MISMATCH`) when `payload.consultation_type != slot.consultation_type`.
   - Backend returns **`403 PATIENT_NOT_VERIFIED`** for revoked, expired, missing, or cross-call `X-Verification-Token`.
   - `test_backend_consultation_mismatch_returns_clear_error` and `test_expired_token_response_clears_verification_for_recovery` in `voice_agent/tests/test_hardening_regression.py` currently mock `422 CONSULTATION_TYPE_MISMATCH` and `403 VERIFICATION_TOKEN_EXPIRED`; aligning those test fixtures with `409 SLOT_TYPE_MISMATCH` / `403 PATIENT_NOT_VERIFIED` keeps mock assertions faithful to [`contracts/openapi.yaml`](../contracts/openapi.yaml).
3. **Optional availability filters:** Forwarding optional `consultation_type`, `department_id`, and `doctor_id` query parameters in `OpenAPIBackendAdapter.check_availability()` can further narrow returned slots before slot selection.
4. **Live integration test:** After both branches land on `integration/full-stack`, run a non-mocked `OpenAPIBackendAdapter` verification against live FastAPI (`127.0.0.1:8000/api/v1`) covering `IN_PERSON`, `DIAGNOSTIC_LAB`, `TELECONSULTATION`, and reconnect re-verification.

---

## 4. Expected Error Responses (`ErrorResponse` Envelope)

All error responses follow `{ "error": { "code", "message", "details", "request_id", "timestamp" } }`:

| HTTP Status | `error.code` | Trigger / Meaning |
| :--- | :--- | :--- |
| `401` | `UNAUTHORIZED` | Missing, expired, disallowed-alg, wrong-issuer/audience, or invalidly signed Bearer JWT |
| `403` | `INSUFFICIENT_ROLE` | Missing/empty/insufficient `scopes`, `voice_agent` calling `supervisor` route, or read-only supervisor resolving escalation |
| `403` | `TENANT_MISMATCH` | JWT `hospital_id` / `branch_id` does not match `X-Hospital-ID` / `X-Branch-ID` |
| `403` | `PATIENT_NOT_VERIFIED` | Missing, expired, revoked (post-call-end), wrong-patient, or wrong-call `X-Verification-Token` |
| `403` | `INVALID_OTP` | Incorrect OTP submitted to `POST /patients/verification/verify` |
| `409` | `SLOT_TYPE_MISMATCH` | Requested `consultation_type` does not match selected `slot_id` |
| `409` | `SLOT_UNAVAILABLE` / `DUPLICATE_APPOINTMENT` | Slot already claimed concurrently or duplicate active booking |
| `409` | `INVALID_STATE_TRANSITION` / `CALL_ALREADY_ENDED` | Disallowed 15-state journey jump or ending an already-ended call |

---

## 5. How to Test the Voice Adapter Against the Backend

```powershell
# 1. Offline regression & mock adapter tests (Person 2 venv)
cd C:\ANVAYA\voice_agent
.\.venv\Scripts\python.exe -m pytest -v

# 2. Live integration test against Person 1 FastAPI (requires PostgreSQL + FastAPI on 127.0.0.1:8000
#    and ANVAYA_BACKEND_MODE=live, ANVAYA_BACKEND_BASE_URL=http://127.0.0.1:8000/api/v1 in voice_agent/.env)
cd C:\ANVAYA\voice_agent
.\.venv\Scripts\python.exe -m anvaya_voice.cli --local-text
```
