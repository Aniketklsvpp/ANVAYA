# Phase 15–17: Real-World Integration Milestone (Telephony, HIS/EMR, Patient Communication)

> **Executive Summary:** All Phase 15 (Telephony), Phase 16 (HIS/EMR + FHIR R4), and Phase 17 (WhatsApp Cloud API v21.0, SMS, Email, consent/opt-out, delivery webhooks, event-driven appointment triggers) software integrations, database migrations, OpenAPI `74/74` contract updates, Supervisor Dashboard controls, and automated tests are implemented and verified locally. Live external SIP trunks, Jio/PBX call forwarding, external live hospital FHIR endpoints, and live Meta WhatsApp Business / SMS / Email gateways remain **BLOCKED** pending external credentials, phone numbers, and third-party provisioning.

---

## 1. Repository State & Git Safety
- **Repository:** `C:\ANVAYA` on branch `integration/full-stack` (base HEAD `be65c735c6885fb93a3864e9abf9bfd115742681`).
- Preserved all existing user modifications and prior Phase 1–14 reports; performed zero `commit`, `push`, `reset`, `clean`, `stash`, `revert`, or branch changes.
- Checked `git ls-files .env backend/.env voice_agent/.env` — zero tracked `.env` files.

## 2. Phase 15 Architecture Overview (Telephony)
- Provider-neutral `TelephonyProviderPort` (`backend/app/telephony/adapters.py`) separates call signaling from clinical & operational state machines:
  - `LocalSimulatedTelephonyAdapter`: local testing & development with deterministic dispatch/transfer outcomes.
  - `LiveKitSipTelephonyAdapter`: inspects LiveKit URL, API keys, SIP trunk ID, SIP dispatch rule ID, and fallback DID, never fabricating active PSTN calls or completed SIP REFER transfers.
- Signed webhook verification (`X-Anvaya-Signature` HMAC-SHA256 + timestamp replay window + PostgreSQL `telephony_events` dedup constraint `uq_telephony_events_provider_id`).
- DID -> `Hospital` / `Branch` isolation via `InboundNumber` lookup (`POST /api/v1/telephony/webhooks/inbound`).

## 3. Telephony Setup & 5-Tier Readiness Separation
`GET /api/v1/telephony/readiness` and `voice_agent/anvaya_voice/telephony.py` (`get_livekit_readiness_report`) explicitly separate:
1. **Tier 1:** Local voice worker (`faster-whisper` / `pyttsx3` / local Ollama).
2. **Tier 2:** Local simulated telephony webhook + DB orchestration (`local_sim`).
3. **Tier 3:** LiveKit Cloud/server API credentials configured.
4. **Tier 4:** SIP trunk & dispatch rule configured (`livekit_sip_trunk_id`, `livekit_sip_dispatch_rule_id`).
5. **Tier 5:** Live carrier PSTN / Jio forwarding & outbound transfer operational (`pstn_operational` — requires external carrier/PBX/DID provisioning).

## 4. Human Escalation & Call Transfer Behavior
- Extended `EscalationRecord` (`backend/app/models/safety.py`, migration `0004_phase15_17_integrations`) and `EscalationResponse` (`backend/app/schemas/escalations.py`):
  - `transfer_state` (`NOT_REQUESTED`, `ESCALATION_CREATED`, `STAFF_NOTIFIED`, `TRANSFER_REQUESTED`, `TRANSFER_ACCEPTED`, `TRANSFER_COMPLETED`, `TRANSFER_FAILED`)
  - `transfer_destination_type` (`RECEPTION_DESK`, `APPOINTMENT_DEPARTMENT`, `EMERGENCY_DESK`, `SUPERVISOR`, `FALLBACK_NUMBER`)
  - `transfer_target`, `transfer_provider_ref`, `transfer_failure_reason`, `staff_notified_at`, `transfer_requested_at`, `transfer_completed_at`.
- Supervisor transfer request (`POST /api/v1/telephony/escalations/{escalation_id}/transfer`) and signed transfer status callback (`POST /api/v1/telephony/webhooks/transfer-status`).
- When transfer destinations or live SIP infrastructure are unconfigured, transfer transitions cleanly to `TRANSFER_FAILED` with actionable caller fallback instructions and never fakes `TRANSFER_COMPLETED`.

## 5. Telephony Limitations (External Carrier / Jio / SIP)
- Buying phone numbers, provisioning LiveKit Cloud SIP trunks/dispatch rules, modifying Jio call forwarding rules, or placing live outbound PSTN calls was **not performed** (zero-budget & safety policy).

## 6. Phase 16 Architecture Overview (HIS/EMR)
- `HISAdapterPort` (`backend/app/his/port.py`) and normalized DTOs (`HISPatient`, `HISSpecialty`, `HISDoctor`, `HISSlot`, `HISAppointment`, `HISProviderHealth` in `backend/app/his/models.py`).
- Factory (`backend/app/his/factory.py`) routes `HOSPITAL_ADAPTER_MODE=mock_his` -> `LocalDatabaseHISAdapter` (`backend/app/his/local_db_adapter.py`) and `HOSPITAL_ADAPTER_MODE=fhir_r4` -> `FhirR4HISAdapter` (`backend/app/his/fhir_r4_adapter.py`), surfaced via `GET /api/v1/his/readiness`.

## 7. Data Ownership & Synchronization Model
- Local seeded/ACID PostgreSQL remains authoritative for `mock_his` transactional bookings (`SELECT ... FOR UPDATE`, idempotency, patient verification tokens).
- `FhirR4HISAdapter` syncs encounter checkpoints (`POST /Encounter`) alongside Patient/PractitionerRole/HealthcareService/Slot/Appointment operations.

## 8. HL7 FHIR R4 & Local Database Adapters
`FhirR4HISAdapter` supports:
- Auth modes: `bearer`, `client_credentials` (OAuth2 token acquisition), `none`.
- Resource mappings: `Patient`, `HealthcareService`, `PractitionerRole`, `Slot`, `Appointment`, `Encounter`.
- Mandatory pre-booking check: executes `GET /Slot/{slot_id}` and enforces `status == "free"` before `POST /Appointment`, raising `HISConflictError("SLOT_UNAVAILABLE")` on conflict.
- Resilience: retries transient `429`/`502`/`503`/`504` and transport failures up to `his_max_retries`, propagating `X-Correlation-ID` and `X-Hospital-ID` headers, mapping auth failures to `HISUnauthorizedError` (`502`) and outages to `HISUnavailableError` (`503`).

## 9. HIS Integration Limitations
- Verified against seeded PostgreSQL/SQLite (`LocalDatabaseHISAdapter`) and an `httpx.MockTransport` simulated FHIR R4 server (`FhirR4HISAdapter`); no external production hospital EHR/HIS sandbox credentials are supplied in this workspace.

## 10. Phase 17 Architecture Overview (Patient Communication)
- Added `MessagingProviderPort` (`backend/app/notifications/providers.py`): `WhatsAppCloudApiProvider` (Meta Graph API v21.0), `SmsGatewayProvider`, `EmailGatewayProvider`, `MockMessagingProvider`, and `LegacyProviderAdapter` compatibility wrapper.
- Added OTP delivery abstraction `OtpProviderPort` (`backend/app/patients/otp.py`) wired into `start_verification`.

## 11. WhatsApp, SMS & Email Adapters
- **WhatsApp Cloud API (`WhatsAppCloudApiProvider`):** Sends approved template messages (`anvaya_appointment_confirmed`, `anvaya_appointment_rescheduled`, `anvaya_appointment_cancelled`, `anvaya_prep_reminder`, `anvaya_escalation_callback`, `anvaya_queue_alert`) to `https://graph.facebook.com/{api_version}/{phone_number_id}/messages`, verifies `hub.verify_token` (`GET /api/v1/notifications/webhooks/whatsapp`), and validates `X-Hub-Signature-256` (`POST /api/v1/notifications/webhooks/delivery`).
- **SMS & Email (`SmsGatewayProvider`, `EmailGatewayProvider`):** Structured HTTP relays failing honestly when credentials are absent.

## 12. Consent & Opt-Out Governance
- Extended `Patient` (`backend/app/models/patient.py`) and endpoints `GET` / `PATCH /api/v1/patients/{patient_id}/communication-preferences` (`verified patient` or `supervisor`):
  - `consent_source`, `preferred_channel`, `sms_opt_in`, `whatsapp_opt_in`, `email_opt_in`, `opted_out_at`.
- Outbound dispatch (`send_notification`, `retry_notification`, `trigger_appointment_notification`) blocks non-consented (`403 CONSENT_REQUIRED`), globally opted-out (`403 PATIENT_OPTED_OUT`), and channel-opted-out (`403 CHANNEL_OPTED_OUT`) patients and persists masked destinations (`destination_masked`).

## 13. Event-Driven Triggers & Delivery Webhooks
- Post-commit triggers in `backend/app/appointments/service.py` (`book_appointment`, `reschedule_appointment`, `cancel_appointment`) invoke `trigger_appointment_notification` cleanly **after** `await db.commit()` using deterministic idempotency keys (`appt:{appointment_id}:{trigger_event}`) with exception isolation so notification failures never roll back or reject committed appointments.
- Full 7-state `NotificationStatus` lifecycle: `QUEUED`, `DISPATCHED`, `SENT`, `DELIVERED`, `FAILED`, `RETRY_PENDING`, `CANCELLED`.
- Added `GET /api/v1/notifications`, `GET /api/v1/notifications/readiness`, `POST /api/v1/notifications/{notification_id}/retry`, `GET /api/v1/notifications/webhooks/whatsapp`, `POST /api/v1/notifications/webhooks/delivery`.

## 14. Unified Architecture Diagram
```mermaid
flowchart LR
    Call["Inbound SIP / Simulated Call"] --> Tel["Telephony Webhooks<br/>(/telephony/*)"]
    Tel --> Core["FastAPI Backend +<br/>Safety / 15-State Journey"]
    Core <--> HIS["HISAdapterPort<br/>(LocalDB / FHIR R4)"]
    Core --> Comm["Messaging & Consent<br/>(WhatsApp v21.0 / SMS / Email)"]
    Core --> DB[("PostgreSQL 16<br/>Alembic 0004")]
    Core --> Dash["React Supervisor Dashboard<br/>(Integrations & Escalations)"]
```

## 15. Database Schema & Migrations
- `backend/alembic/versions/0004_phase15_17_integrations.py` adds:
  - `patients`: `consent_source`, `preferred_channel`, `sms_opt_in`, `whatsapp_opt_in`, `email_opt_in`, `opted_out_at`
  - `escalation_records`: `transfer_state`, `transfer_destination_type`, `transfer_target`, `transfer_provider_ref`, `transfer_failure_reason`, `staff_notified_at`, `transfer_requested_at`, `transfer_completed_at`
  - `notifications`: `provider_name`, `provider_message_id`, `destination_masked`, `retry_count`, `next_retry_at`, `last_error`, `delivered_at`, `trigger_event`, `appointment_id`
  - New `telephony_events` table (`uq_telephony_events_provider_id`).
- Applied & verified `0004_phase15_17_integrations (head)` against live `anvaya-postgres` before container daemon stop; all schema models verified across SQLite async tests after final edit.

## 16. API Contracts & Dashboard Updates
- Updated `contracts/openapi.yaml` (`70` paths / `74` operations, validated via `openapi-spec-validator` and `test_openapi_route_parity_54_of_54`), regenerated TypeScript types via `npm run generate:api` (`apps/supervisor-dashboard/src/api/generated/schema.ts`).
- Added `IntegrationsPanel.tsx` (`Integrations & Comms` tab showing telephony, HIS/EMR, messaging readiness, notification delivery history, and `Retry` action) and transfer state + `Request Desk Transfer` action on `EscalationCentre.tsx`.

## 17. Configuration & Environment Reference
- Documented non-secret placeholders in root `.env.example` for Phase 15 (`TELEPHONY_*`), Phase 16 (`HOSPITAL_ADAPTER_MODE`, `HIS_FHIR_*`, `OTP_PROVIDER_MODE`), and Phase 17 (`NOTIFICATION_*`, `WHATSAPP_*`, `SMS_*`, `EMAIL_*`).

## 18. Comprehensive Verification Results (Post-Final-Edit Observed)
| Subsystem | Command / Scope | Observed Result |
|---|---|---|
| OpenAPI Spec | `openapi-spec-validator` on `contracts/openapi.yaml` | `OpenAPI valid: 70 paths`, `74/74` route parity pass |
| Backend Lint & Types | `ruff check app`, `mypy app`, `pip check` | `All checks passed!`, `0` mypy errors (`113` files), `No broken requirements found.` |
| Backend Tests | `pytest -q` (temp SQLite DB) | **`63 passed, 1 skipped`** (`test_postgres_jsonb_and_tables_when_configured` skipped with Docker daemon down & `TEST_DATABASE_URL` unset) |
| Voice Agent | `ruff check anvaya_voice`, `compileall`, `pytest -q`, smoke script | `All checks passed!`, **`88 passed`**, local voice smoke `PASS` (`467150` WAV bytes) |
| Evaluation | `run_evaluation.py` & `run_rag_evaluation.py` | **`52/52` (`100.0%`)** dialogue/safety; **`11/12` (`91.67%`)** RAG |
| Supervisor Dashboard | `npm run lint`, `npm test -- --run`, `npm run build`, `npm run test:e2e` | `0` ESLint errors, **`16/16`** Vitest, `50` Vite modules (`1.91s`), **`19/19`** Playwright E2E |

## 19. Security & Privacy Review
- All telephony, transfer-status, and notification delivery webhooks validate HMAC-SHA256 signatures and reject unsigned/tampered or replay-window-expired requests (`401`).
- Patient phone/email destinations in `notifications` store masked values (`+91****3210`, `a***@example.org`), and raw OTPs are never logged or returned in API responses.
- Cross-hospital isolation enforced across inbound DID lookup, escalation transfers, HIS queries, and notification queries.

## 20. Remaining Real-World Production Blockers
- **Live SIP / PSTN:** No LiveKit SIP trunk ID, dispatch rule ID, hospital DID, or Jio/PBX call forwarding link provisioned locally (`pstn_operational = False`).
- **Live Hospital HIS:** No external FHIR R4 hospital server URL or OAuth credentials supplied locally (`HOSPITAL_ADAPTER_MODE=mock_his`).
- **Live Messaging Gateways:** No live Meta WhatsApp Business phone number ID / access token / approved templates or SMS/Email API credentials configured (`whatsapp_enabled=false`, `mock` modes).
- **Live PostgreSQL CI Re-Run:** Docker Desktop daemon was offline during the final verification pass (`ConnectionRefusedError` on port `5432`), so final pytest ran on SQLite while `0004` Alembic migration was applied on `anvaya-postgres` prior to daemon stop.
