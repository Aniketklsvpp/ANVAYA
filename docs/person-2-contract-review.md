# ANVAYA — Person 2 Contract Compatibility Review

> **Reviewed Spec:** [`contracts/openapi.yaml`](../contracts/openapi.yaml) (OpenAPI 3.0.3, 35 paths, commit `e52d646`)  
> **Supporting Docs:** [`docs/api-contracts.md`](api-contracts.md), [`docs/architecture.md`](architecture.md), [`docs/integration-decisions.md`](integration-decisions.md), [`docs/person-2-integration-handoff.md`](person-2-integration-handoff.md)  
> **Reviewer:** Person 2 (Voice AI & Supervisor Dashboard Lead)  
> **Branch:** `feature/voice-dashboard`

---

## 1. Compatible API Operations

The following OpenAPI operations align cleanly with ANVAYA's voice-agent and supervisor-dashboard requirements:

- **Tenant & Call Lifecycle:** `GET /hospitals/resolve`, `GET /hospitals/{hospital_id}/branches`, `POST /calls`, `GET /calls/{call_id}`, `POST /calls/{call_id}/end`.
- **Zero-PHI Lookup & OTP Verification Gate:** `POST /patients/lookup` → `POST /patients/verification/start` → `POST /patients/verification/verify` (`X-Verification-Token`), plus `POST /patients` (`consent_recorded: true`, `Idempotency-Key`).
- **Patient Journey State Machine:** `GET /journeys/{journey_id}`, `POST /journeys/{journey_id}/transitions`, `GET /journeys/{journey_id}/history`.
- **Scheduling & Prep:** `GET /departments`, `GET /doctors`, `GET /appointments/availability`, `GET /appointments` (returning `preparation_required` & `preparation_instructions` for Demo 2), `POST /appointments`, `POST /appointments/{appointment_id}/reschedule`, `POST /appointments/{appointment_id}/cancel`, `POST /notifications`.
- **Grounded Knowledge & Safety:** `POST /knowledge/query` (`DO_NOT_FABRICATE`), `POST /safety/evaluate` (deterministic LLM-independent evaluation).
- **Escalation & Supervisor Actions:** `POST /escalations`, `GET /escalations/{escalation_id}`, `POST /escalations/{escalation_id}/resolve` (`CLAIM | RESOLVE | CLOSE`).
- **Dashboard Snapshots & SSE:** `GET /dashboard/overview`, `GET /dashboard/calls`, `GET /dashboard/escalations`, `GET /dashboard/audit-logs`, `GET /events/stream` (SSE with `Last-Event-ID` & heartbeats).

---

## 2. Schema & Model Alignment Findings (Person 2 Updates Needed in Milestone 2)

1. **Journey States (`9` local enum values vs `15` canonical backend states):**
   - `voice_agent` and `apps/supervisor-dashboard` currently use a simplified 9-stage `JourneyStage` enum (`identification` … `escalation`).
   - **Action (Person 2):** Align both `voice_agent` and `apps/supervisor-dashboard` to map/display all 15 canonical `JourneyState` values from `contracts/openapi.yaml` (`CALL_STARTED` … `COMPLETED`) when integrating the generated OpenAPI clients.
2. **`SafetyEvaluateResponse` vs `BackendClient.SafetyEvaluationResult`:**
   - OpenAPI returns `evaluation_id`, `risk_level`, `requires_escalation`, `recommended_action`, `triggered_rules`, `safe_response_guidance`, `evaluated_by`.
   - **Action (Person 2):** Update the live OpenAPI adapter to pass `evaluation_id` (`safety_evaluation_id`) and `risk_level` directly into `POST /escalations` without independent severity assignment.
3. **`CreateEscalationRequest.severity` on Non-Safety Escalations:**
   - `severity` (`LOW | MEDIUM | HIGH | CRITICAL`) is required on `POST /escalations`. For safety-triggered escalations, `risk_level` maps directly (`LOW/MEDIUM/HIGH/CRITICAL`). For non-safety escalations (`VERIFICATION_FAILED`, `CALLER_REQUESTED_HUMAN`), the voice agent will deterministically send `LOW` or `MEDIUM` (no clinical severity implied).
4. **Dashboard Overview & Call Details Metrics:**
   - `DashboardOverviewResponse` provides `active_calls_count`, `open_escalations_count`, `critical_escalations_count`, `journeys_by_state`, and `appointments_booked_today`.
   - `apps/supervisor-dashboard` currently displays `failed_operations` and `avg_response_latency_ms` in demo mode; in live mode, these will be marked `"N/A"` unless/until backend exposes them (no fake stats).
   - `apps/supervisor-dashboard` will replace `MockSupervisorAdapter` with `openapi-typescript` + `openapi-fetch` for REST snapshots/actions and `EventSource` (or `fetch`-based SSE with `Authorization` + `X-Hospital-ID` headers + `Last-Event-ID`) for `GET /api/v1/events/stream`.

---

## 3. Authentication, Safety & SSE Integration Notes

- **SSE Header Limitation in Browser `EventSource`:** Native browser `EventSource` does not support custom `Authorization: Bearer <jwt>` or `X-Hospital-ID` headers. The React dashboard should consume `GET /api/v1/events/stream` using a `fetch()` streaming SSE reader (e.g., `@microsoft/fetch-event-source` or a small `ReadableStream` SSE parser) so `Authorization`, `X-Hospital-ID`, `X-Branch-ID`, and `Last-Event-ID` headers are sent securely.
- **Voice Agent Service JWT:** Voice agent will mint short-lived JWTs (`5–15 min` TTL) with `iss`, `aud`, `sub`, `hospital_id`, `branch_id`, `call_id`, `scopes`, `iat`, `exp`, never using `supervisor:*` scopes.
- **Handoff Transcript Minimization:** Voice agent will bound `transcript_excerpt` to recent turns and redact OTPs/secrets before calling `POST /escalations`.

---

## 4. Proposed API Changes (Optional / Non-Blocking for Milestone 2)

No breaking changes are required to begin Milestone 2. Optional quality-of-life additions for Person 1 to consider if needed:
1. Optional `failed_operations_count` and `avg_tool_latency_ms` fields on `DashboardOverviewResponse` if the backend tracks them for the Supervisor Analytics panel.
2. Confirm whether `GET /api/v1/dashboard/calls` items include `duration_seconds`, `current_operation`, and `language` so the Live Call Monitoring table can render all columns from live snapshots.

---

## 5. Contract Sign-Off Status

- **Status:** **APPROVED WITH MINOR NON-BLOCKING NOTES** for Milestone 2 backend implementation.
- All 8 official capabilities and all 3 required demonstrations are covered by `contracts/openapi.yaml`.

