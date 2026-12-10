# ANVAYA Phase 18 Verification Report

**Verification date:** 2026-12-04
**Repository:** `C:\ANVAYA`
**Branch / HEAD:** `integration/full-stack` / `be65c735c6885fb93a3864e9abf9bfd115742681`

## A. Executive summary

Phase 15-17 workflows were exercised locally with synthetic records, mock
providers, `httpx.MockTransport`, and temporary SQLite databases. The local
backend, voice-agent, dashboard, and synthetic integration suites passed.
PostgreSQL application state and live provider integrations could not be
verified. No real call, appointment, patient message, hospital record access,
or external provider action was performed.

Two findings remain open:

1. The RAG benchmark returned an MRI policy for an irrelevant question about a
   pet in an MRI room (11/12 scenarios passed).
2. PostgreSQL-specific migration, schema, and regression verification was
   blocked because Docker Desktop was unavailable and port 5432 refused
   connections.

Readiness indicators were hardened during this phase: LiveKit credentials or
SIP configuration no longer imply verified connectivity or operational PSTN,
unsupported provider dispatch/transfer actions fail closed, and the dashboard
labels configured-but-unverified state explicitly.

## B. Integration verification matrix

| Integration | Implemented | Local tests | Sandbox configured | Sandbox connected/tested | Live verified | Status |
|---|---|---|---|---|---|---|
| Telephony | Local simulation, webhook lifecycle, readiness boundary; actual LiveKit provider dispatch and transfer are not implemented | Pass; Phase 15-17 local group 12 passed | Partial only: LiveKit base credential fields present; trunk and dispatch IDs absent | No | No | **BLOCKED** |
| HIS/EMR | Local DB adapter and FHIR R4 HTTP adapter | Pass, including MockTransport retries and slot revalidation | No FHIR mode, base URL, or auth configured | No | No | **BLOCKED** |
| WhatsApp | Cloud API adapter and webhook handlers implemented | Pass using mock transport/provider | Disabled; no phone number ID or token configured | No | No | **BLOCKED** |
| SMS | HTTP adapter implemented; current mode is mock | Local mock/handler tests pass | No provider endpoint/credential | No | No | **BLOCKED** |
| Email | HTTP adapter implemented; current mode is mock | Local mock/handler tests pass | No provider endpoint/credential | No | No | **BLOCKED** |

“Implemented” describes code presence only. It does not imply a provider account,
connectivity, or successful external delivery.

## C. Test results

### Backend

| Command / check | Result |
|---|---|
| `backend\.venv\Scripts\python.exe -m pytest -q` with `TEST_DATABASE_URL` unset | **68 passed, 1 skipped**, 1 Starlette deprecation warning. The fixture used isolated temporary SQLite; this is not the PostgreSQL suite. |
| Phase 15-17 test modules (`test_telephony_phase15.py`, `test_his_fhir_phase16.py`, `test_notifications_phase17.py`, `test_e2e_phase15_17_orchestration.py`) | **12 passed** with synthetic data and local/mock providers. |
| `ruff check app` | Passed |
| `mypy app` | Passed; 113 source files, no issues |
| `python -m pip check` | Passed; no broken requirements |
| OpenAPI validation against `contracts/openapi.yaml` | Passed |
| `alembic heads` / `alembic history` | Migration graph valid; `0004_phase15_17_integrations` is the code head |
| `alembic upgrade head --sql` | Passed; generated the full offline PostgreSQL migration chain |
| `alembic current` | **Blocked**; no PostgreSQL listener on `127.0.0.1:5432` |

The one skipped test is
`test_postgres_jsonb_and_tables_when_configured`, skipped because
`TEST_DATABASE_URL` was not configured for PostgreSQL. Docker Compose could not
reach the Docker Desktop Linux engine; TCP port 5432 was unavailable. No
database was started, recreated, reset, or modified. Applied migration state,
PostgreSQL schema parity, and PostgreSQL-specific behavior are **unknown**.
Migration source inspection found additive Phase 15-17 operations; the offline
SQL check does not prove that the migration is applied or safe against the
current database contents.

### Voice agent

| Command / check | Result |
|---|---|
| `voice_agent\.venv\Scripts\python.exe -m pytest -q` | **89 passed**, 1 warning |
| `ruff check voice_agent\anvaya_voice` | Passed |
| `python -m compileall -q voice_agent\anvaya_voice` | Passed |
| `voice_agent\.venv\Scripts\python.exe -m pip check` | Passed |
| `ruff check voice_agent\anvaya_voice voice_agent\tests` | Not clean: 12 `I001` import-order diagnostics across test modules; no auto-fixes applied |

The pytest warnings were the existing pytest-asyncio fixture-loop-scope
deprecation notice and a short test HMAC-key warning.

### Evaluation and dashboard

| Command / check | Result |
|---|---|
| 52-scenario dialogue/safety runner, executed without writing over existing reports | **52/52 passed**; 0 missed red flags, 0 unsafe responses |
| `evaluation/runners/run_rag_evaluation.py` | **11/12 passed (91.67%)**; one irrelevant query returned an MRI safety document |
| Dashboard `npm run lint` | Passed |
| Dashboard `npm test -- --reporter=dot` | **4 files, 16 tests passed** |
| Dashboard `npm run build` | Passed; TypeScript check passed, 50 Vite modules transformed |
| Dashboard `npm run test:e2e` | **19 passed** |

Playwright tests used demo mode, route interception, or the internal local
receptionist simulator. They do not prove live backend connectivity or that
ANVAYA provides a production patient-facing portal.

The RAG false positive was: “Can I bring my pet parrot into the MRI room?”
retrieved “MRI Safety and Fasting Screening” at confidence `0.5143`, although
the expected result was no match. The benchmark result was recorded; no
threshold was changed to conceal the result.

### Repository safety

- `git diff --check` passed; Git emitted existing LF/CRLF normalization notices.
- Branch and HEAD remained unchanged.
- Initial worktree had 208 modified/untracked entries. Existing user changes
  were preserved; no cleanup, reset, stash, revert, commit, or push was done.
- `git ls-files` showed only environment example files in the `.env*` checks;
  no `.env` file was tracked. Secret values were not printed or written here.

## D. End-to-end results

The local unified orchestration test passed:

1. A synthetic signed inbound event resolved its tenant and branch.
2. A call session and patient journey were created.
3. Synthetic OTP verification and consent preferences were exercised.
4. An explicitly confirmed local appointment was booked.
5. A notification was queued, retried through a simulated provider, and
   marked delivered through a signed simulated webhook.
6. A safety escalation was created; transfer correctly failed with fallback
   instructions because no provider transfer route was available.
7. Cross-hospital notification isolation was checked.

The booking lifecycle and API state were exercised locally, but a single
patient journey was not demonstrated end-to-end through a live backend and the
Supervisor Dashboard. Browser tests were mocked/local. This gap is **not**
reported as a live or patient-portal test.

## E. Failure recovery and boundaries

| Scenario | Local evidence / result | Limitation |
|---|---|---|
| Missing, invalid, expired telephony webhook signatures; duplicate provider event | Local telephony tests pass | No provider-originated webhook tested |
| Unknown DID and cross-tenant access | Local tenant-isolation tests pass | PostgreSQL tenant behavior not run |
| Transfer destination unavailable/provider failure | Local transfer returns `TRANSFER_FAILED` and fallback instructions | No real LiveKit transfer executor |
| LiveKit connectivity or worker restart | Voice outage/close and local failure tests pass | No LiveKit worker or network disconnect test |
| FHIR 429/502/503/504 | MockTransport retry tests pass for each status | No real FHIR server; production Retry-After behavior not verified |
| Slot race / selected slot no longer free | FHIR MockTransport revalidation test passes; booking is rejected before Appointment POST | No live HIS transaction |
| Messaging temporary failure, retry, opt-out, delivery webhook | Local mock/provider tests pass | No actual outbound message |
| Duplicate booking/idempotency and tenant boundaries | Backend regression and unified local workflow pass | PostgreSQL concurrency behavior unverified |
| Database outage and migration recovery | Not run against PostgreSQL | Docker/PostgreSQL unavailable; no database fault injection |
| LLM/provider outage and safe booking confirmation | Voice-agent offline tests pass with local mocks | No external LLM or speech service |
| RAG unavailable / irrelevant query behavior | Safety/knowledge suites pass except the reported benchmark false positive | The false positive remains open |

## F. Security and privacy

- Tests exercise HMAC validation, timestamp freshness, event deduplication,
  tenant scoping, patient verification gates, consent/opt-out enforcement,
  masked notification destinations, and safe transfer failure behavior.
- FHIR and messaging network tests use mock transports; synthetic patient
  records only.
- Configuration checks recorded presence/mode booleans only. No credential
  values, real patient information, or provider responses were included in
  output.
- No real calls, messages, appointments, hospital records, or infrastructure
  changes occurred.
- This was integration verification, not a comprehensive independent
  penetration/security audit.

## G. External dependencies

- PostgreSQL service/authorized dedicated test database for `alembic current`,
  schema parity, PostgreSQL-specific tests, and database failure testing.
- LiveKit sandbox account with configured SIP trunk, dispatch rule, synthetic
  DID, and safe test route. Provider-side dispatch and transfer execution must
  be implemented and independently validated before any live claim.
- FHIR R4 sandbox URL and approved synthetic test credentials/data.
- Meta WhatsApp test account, phone number ID, approved template, webhook
  configuration, and designated test recipient.
- Authorized SMS and email sandbox endpoints/credentials and designated test
  recipients.
- Explicit authorization for any external call, message, or provider action.

## H. Production-readiness assessment

| Area | Assessment |
|---|---|
| Code readiness | Local workflow implementations pass tests; LiveKit provider dispatch/transfer are not implemented, and the RAG false positive remains open |
| Local integration readiness | Local and simulated workflows verified; PostgreSQL execution and schema state remain unverified |
| Sandbox readiness | Not ready/connected for telephony, FHIR, WhatsApp, SMS, or email |
| Live provider readiness | No live integrations verified |
| Operational readiness | Not production-ready; database deployment, provider operations, health monitoring, failover, approvals, and real-world safeguards remain outstanding |

The dashboard now separates configuration from verified LiveKit connectivity
and PSTN operation. It does not persist sandbox-tested or live-verified
evidence; those statuses remain unclaimed rather than being inferred from
configuration.

## I. Next steps

1. Restore access to the existing PostgreSQL service or provide an authorized,
   dedicated test database. Then verify `alembic current`, `alembic check`,
   schema parity, PostgreSQL-specific tests, and database failure handling
   without using a production database.
2. Resolve the RAG false positive with a focused retrieval regression test
   before changing relevance thresholds or claiming the evaluation is clean.
3. Obtain approved sandbox accounts, synthetic data, and designated recipients
   for each provider. Do not send real patient data.
4. Implement and independently test LiveKit-side dispatch and transfer before
   treating the adapter as live-capable; keep the current fail-closed behavior
   until then.
5. Persist auditable sandbox/live verification evidence before adding those
   status labels to the dashboard.
6. Repeat the synthetic backend-to-Supervisor-Dashboard journey against a
   controlled local backend and a tenant-isolated test database.

**Conclusion:** Local verification is substantially complete, but Phase 18 is
not fully accepted. PostgreSQL, actual sandbox connectivity, live provider
behavior, the integrated dashboard journey, and the RAG false positive remain
open. ANVAYA is not production-ready on the evidence collected here.

## I. Phase 18.1 Stabilization Addendum — 2026-12-04

This addendum records follow-up work after the Phase 18 snapshot above. It
supersedes the RAG and Ruff findings for the latest local run; PostgreSQL and
live-provider limitations remain unchanged.

- **RAG precision:** Added lexical-support validation for multi-term vector
  candidates, with typo-tolerant matching for informative terms. A focused
  lifecycle/citation regression test passed. The 12-query multilingual RAG
  benchmark passed **12/12 (100%)**, including rejection of the MRI/pet
  irrelevant query and the helicopter-ambulance irrelevant query, while
  retaining the typo query match. The earlier **11/12** result is the Phase 18
  baseline, not the latest result.
- **Voice Ruff imports:** Safely fixed the **12 `I001` import-order findings**
  across 11 voice-agent test files. `ruff check anvaya_voice tests` now passes;
  no Ruff rules were weakened.
- **Latest regression checks:** Backend **69 passed, 1 PostgreSQL-only test
  skipped** on isolated temporary SQLite; voice agent **89 passed**; dashboard
  **16 Vitest tests and 19 Playwright tests passed**. Backend Ruff, mypy
  (113 source files), pip check, voice Ruff, compileall and pip check, dashboard
  lint/build, and the focused RAG regression passed. The dialogue/safety
  evaluation remains **52/52** from the Phase 18 run.
- **Migration graph:** Alembic history resolves to code head
  `0004_phase15_17_integrations`. This is source-graph evidence only; it does
  not establish which revision is applied to PostgreSQL.
- **PostgreSQL remains BLOCKED:** Docker Desktop was unavailable and
  `127.0.0.1:5432` refused connections. No database was started, recreated,
  reset, or modified. Applied migration state, PostgreSQL schema parity, and
  PostgreSQL-specific behavior remain unknown. SQLite results are not
  PostgreSQL evidence.
- **Readiness:** This stabilization does not verify provider connectivity,
  patient-facing deployment, or a live backend-to-dashboard journey.
  PostgreSQL, authorized provider sandboxes, actual provider-side LiveKit
  dispatch/transfer, and operational readiness remain open. ANVAYA is still
  **not production-ready** on the evidence collected.
