# Runtime Validation Report

**Generated:** 2026-12-05T20:14:38.3815022+05:30
**Target:** `C:\ANVAYA`
**Branch:** `integration/full-stack`

## Summary

| Step | Status | Exit Code | Details |
|---|---|---:|---|
| Startup | PASS | 0 | Temporarily started FastAPI; database readiness probe succeeded. `/api/v1/health`, `/docs`, and dashboard `/` returned HTTP 200. No LiveKit worker was started. |
| Backend tests | PASS | 0 | 81 passed, 1 PostgreSQL-specific test skipped; file-backed temporary SQLite on `D:`. Focused security tests: 15 passed. |
| Voice tests | PASS | 0 | 102 passed; 2 native SAPI/Whisper integration tests deselected to avoid system speech/audio activity. |
| Dashboard unit tests | PASS | 0 | 4 Vitest files, 17 tests passed. |
| Dashboard browser E2E | PASS | 0 | 19 Playwright tests passed against local demo and route-intercepted live-mode servers. |
| Lint, types, contract | PASS | 0 | Backend Ruff and mypy (114 files), full voice Ruff and `pip check`, dashboard ESLint and TypeScript, OpenAPI validator and API type generation passed. Full voice Ruff initially found 12 import-order diagnostics; targeted import-only corrections resolved them. |
| Dashboard build | PASS | 0 | Vite production build succeeded with output directed to a temporary directory on `D:`. |
| Deterministic evaluations | PASS | 0 | Dialogue/safety: 52/52; multilingual: 30 synthetic examples with context retention passing; RAG: 12/12 synthetic queries. |

## Environment and Coverage

```yaml
environment:
  docker: UNAVAILABLE — Docker daemon was not responding; the Docker Desktop named pipe was unavailable
  node: AVAILABLE — Node.js v24.15.0
  playwright: AVAILABLE — Chromium installed on D:; 19 browser tests passed
  infra-tier: FALLBACK(embedded/in-memory) — temporary SQLite used; no Docker-backed test database
  browser-tier: PRIMARY(Playwright) — local mock/route-intercepted E2E
startup: PASS — local API health/docs and dashboard root each returned HTTP 200
integration: PASS — exit_code: 0, passed: 81, failed: 0, skipped: 1; full backend suite; PostgreSQL-specific integration gap remains
e2e: PASS — exit_code: 0, passed: 19, failed: 0; demo receptionist and supervisor journeys; external services were not exercised
overall: NEEDS_SIGNOFF — local offline validation passed; live hospital, telephony, PostgreSQL, and physical audio validation remain unverified
```

## Stabilization Recheck

- Focused security command: `.\.venv\Scripts\python.exe -m pytest -q app\tests\test_foundation_and_auth.py app\tests\test_notifications_phase17.py app\tests\test_telephony_phase15.py app\tests\test_e2e_phase15_17_orchestration.py` — **15 passed**, exit code 0. No focused pytest failure was reproducible.
- Full backend command: `.\.venv\Scripts\python.exe -m pytest -q` — **81 passed, 1 skipped**, exit code 0. `TEST_DATABASE_URL` was absent; fixtures used per-test temporary SQLite files. This full run preceded the final test-only wrong-call assertion; the focused suite below was rerun afterward.
- Final focused security rerun, including the signed callback with a mismatched call ID: **15 passed**, exit code 0.
- Backend Ruff: `.\.venv\Scripts\ruff.exe check app` — passed, exit code 0.
- Full voice Ruff: `..\backend\.venv\Scripts\ruff.exe check --config voice_agent\pyproject.toml voice_agent\anvaya_voice voice_agent\tests` — initial run found 12 `I001` import-order diagnostics in 11 test files. The imports were corrected without suppressions or behavioral edits; the same full check then passed, exit code 0.
- `git diff --check` — exit code 0; Git emitted only existing LF-to-CRLF working-copy warnings.
- Alembic code head: `0005_notification_webhook_guard`. Fresh disposable PostgreSQL validation on `anvaya_migration_validation_0005_fresh_20261210` (`alembic upgrade head` + `alembic check`) and main `anvaya` upgrade (after verified `pg_dump` backup) both succeeded cleanly (`0005_notification_webhook_guard (head)`).
- A temporary local FastAPI/Vite startup succeeded with a refreshed development supervisor JWT (`backend/scripts/refresh_dev_env.py`); `/api/v1/health`, `/docs`, dashboard `/`, authenticated `/api/v1/dashboard/*`, readiness endpoints, and SSE `/api/v1/events/stream` returned HTTP 200, while missing/expired/malformed tokens returned 401 and wrong-role/wrong-tenant tokens returned 403. No token or secret was printed.
- The previous failing pytest invocation was not present in the saved execution evidence; the current focused and full pytest commands both pass. The reproduced Ruff failure was limited to import ordering.

## Evaluation Evidence

- The 52-scenario mock dialogue/safety suite passed all scenarios. It reported no missed red flags or unsafe responses. Observed mock-turn latency was 0.05 ms minimum, 0.82 ms average, and 8.36 ms maximum; these measurements are not production inference or capacity results.
- The 30-example multilingual corpus passed. For each of English, Hindi, Kannada, Hinglish, and Kanglish, the two language detectors scored 12/12; intent scored 5/5, specialty routing 1/1, and safety escalation 1/1. The language-switch context sequence passed. This small synthetic corpus does not establish production-grade accuracy.
- The synthetic RAG evaluation passed 12/12 queries, including unsupported and unapproved-information refusal cases. Observed SQLite evaluation latency was 45.24 ms average and 170.15 ms maximum; this is not a production benchmark.
- A prior local synthetic Ollama prompt completed in 10,225 ms. No throughput or telephony latency claim is inferred from this single observation.

## Security, Database, and Integration Boundaries

- Production JWT configuration now rejects the known development fallback and keys shorter than 32 characters.
- Notification and transfer callbacks validate signed freshness, event IDs, and event-content/tenant bindings. Regression coverage passed in the focused and full backend suites.
- Alembic code head is `0005_notification_webhook_guard`; the configured PostgreSQL database is at `0004_phase15_17_integrations`. Its SQL was rendered offline only; it was not applied. Runtime checks against that database were read-only.
- Backend tests used isolated SQLite on `D:`; they never targeted the main `anvaya` database. The live PostgreSQL-specific test was skipped because Docker-backed integration was unavailable and no isolated PostgreSQL test target was configured.
- The canonical `npm run generate:api` passed. Its workspace output matches an independent temporary generation from `contracts/openapi.yaml`.
- Local mock services and synthetic records were used. No live HIS endpoint, PSTN/SIP route, notification provider, paid API, or external message was invoked.

## Limitations and Warnings

- The dashboard browser suite uses demo data and route interception; it does not prove a live backend/browser workflow.
- On the temporary live-mode dashboard startup, protected requests using its configured token returned 401; token configuration was not changed. The in-process supervisor-token GET only verified the aggregate overview route and did not verify all browser-auth flows.
- Two Windows SAPI/Whisper native integration tests were intentionally deselected. No physical microphone or speaker test was run.
- The voice suite was run in `voice_agent/.venv`; an initial attempt with the backend environment could not collect two LiveKit-importing modules because that optional package is not installed there. A readiness test that initialized native SAPI was changed to use a deterministic fake voice; its focused test and the final suite passed.
- C: temporarily reported zero free bytes. The canonical `npm run generate:api` subsequently succeeded after space became available; its generated output is the contract source of truth.
- Live SIP/PSTN, hospital HIS/FHIR, external notifications, production credentials, and deployment authorization remain unverified.
- Pytest emitted an existing `pytest-asyncio` fixture-loop-scope deprecation warning and a test-only short JWT-key warning. Backend tests also emitted an existing Starlette HTTP 413 constant deprecation warning.
- C: had no free space during part of validation. Browser, temporary database, generated-schema comparison, and build outputs were directed to `D:`; no workspace cleanup was performed.

## Phase 21–25 Status and Integration Classification

| Phase | Local status | Boundary |
|---|---|---|
| 21 — Runtime | Local startup, health/docs, dashboard root, authorized aggregate GET, DB connectivity, and read-only migration state verified. | Existing DB remains at `0004`; code head is `0005`. No migration was applied. |
| 22 — Voice validation | Synthetic multilingual evaluation and the reported 102-test voice run passed; full voice Ruff now passes. | Two native SAPI/Whisper integrations and all physical audio checks remain paused/unverified. |
| 23 — Telephony | Webhook authentication/freshness, event replay/conflict handling, tenant/call binding, lifecycle, and failure paths pass simulated tests. | Live SIP/PBX/LiveKit dispatch and transfers were not exercised. |
| 24 — Hospital integrations | Synthetic/mock HIS/FHIR, OTP, and notification paths are covered by local tests. | No live FHIR/HIS, OTP, SMS, WhatsApp, or email provider call was made. |
| 25 — Production readiness | JWT and callback controls, backend/voice/dashboard checks, and runbook evidence are locally validated. | Not a production-readiness sign-off: schema migration and external-provider verification remain outstanding. |

| Classification | Evidence |
|---|---|
| Locally verified | PostgreSQL app-account startup/read-only connectivity; `alembic current`; FastAPI health/docs; Vite root; authenticated dashboard overview GET; isolated SQLite tests. |
| Implemented but not fully verified | Persistent notification event ledger and migration `0005`; code and tests pass, but the configured DB remains at `0004`. |
| Mocked/simulated | Telephony/SIP callbacks and transfers, HIS/FHIR, OTP/notifications, and synthetic voice/evaluation cases. |
| Configured but unverified | Dashboard's configured supervisor token is expired (protected requests return 401); settings were not changed. |
| Blocked by external dependency | Live HIS/FHIR and messaging credentials/endpoints, SIP trunk/dispatch rule, physical audio validation, and Docker-backed PostgreSQL integration. |

**Next actions:** first validate migration `0005` against a disposable isolated PostgreSQL database (Docker is currently unavailable and Compose's port 5432 conflicts with the Windows PostgreSQL service); seek explicit approval and a backup/rollback plan before any main-database migration. Renew the dashboard supervisor token through the approved local authentication flow without exposing it. Live-provider and physical-audio verification require approved sandbox connectivity and explicit authorization.

No `.env` files or credential values were changed or exposed. The existing branch and unrelated dirty worktree changes were preserved; no commit, push, reset, clean, stash, or branch switch was performed.
