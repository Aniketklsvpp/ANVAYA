# ANVAYA Master Production Readiness Report

## Executive decision

**Not ready for real inbound hospital telephone service.** Local backend,
voice-agent, and Supervisor Dashboard checks pass, and the LiveKit voice code
has been hardened for safe local testing. The production worker is not ready to
start in the current environment: the backend is configured in live mode, the
fallback DID is absent, Gemini is not configured, STT/TTS are set to `mock`,
and no SIP trunk or dispatch rule is configured.

This report does not repeat the Phase 1 architecture audit. Existing phase
reports remain the source for completed historical work. The requested
`ANVAYA_PRD_TRD_v1.1.md` was not present, so product-requirement traceability
against that document cannot be certified or reconstructed.

## Repository protection and scope

- Branch before and after: `integration/full-stack`
- HEAD before and after: `be65c735c6885fb93a3864e9abf9bfd115742681`
- The worktree was already extensively modified and contained untracked files.
  Existing work was preserved; no branch, commit, push, reset, clean, stash,
  revert, or discard was performed.
- `voice_agent/.env` exists and is Git-ignored. Credential checks reported
  presence only; no credential values were printed or recorded.
- No PostgreSQL reset, external notification, telephone call, public deployment,
  PBX/Jio configuration change, LiveKit worker start, or LiveKit API request
  was performed during this work.
- Backend tests used per-test temporary SQLite databases. `TEST_DATABASE_URL`
  was unset; the test fixture did not target PostgreSQL.
- The production dashboard build used a unique temporary output directory.
  The pre-existing `apps/supervisor-dashboard/dist` was not overwritten.

## Production architecture and boundaries

```text
Hospital PBX/SIP and DID (not configured)
  -> LiveKit SIP participant/room
  -> voice_agent LiveKit worker (not started)
  -> deterministic safety and voice tools
  -> FastAPI backend
  -> PostgreSQL
  -> Supervisor Dashboard/SSE
```

- The Supervisor Dashboard remains the only production frontend.
- `/patient` is an internal development/testing simulator. The production
  dashboard build replaces its loader with an unavailable stub; the internal
  receptionist backend router is included only for `APP_ENV` values
  `dev`, `development`, and `test`.
- `APP_ENV` currently resolves to `development`, which is appropriate for this
  local environment but is unsafe as an implicit production deployment
  setting. Production configuration must explicitly use a non-development
  value (for example `production`); a regression test confirms that the
  internal receptionist routes are absent when `APP_ENV=production`.
- `voice_agent/` is the production-intended LiveKit worker. The browser
  receptionist and local text session are development/testing surfaces, not
  alternative production telephone workers. They do not receive LiveKit
  dispatch.
- The verified worker startup command is
  `.\.venv\Scripts\python.exe -m anvaya_voice.cli --livekit`, run from
  `C:\ANVAYA\voice_agent`. It was **not run** because the current live backend
  and provider configuration are unsuitable for a safe worker test.

## Current configuration and integration status

| Area | Observed state | Classification |
|---|---|---|
| LiveKit URL, API key, API secret | All three configured locally; values withheld | **VERIFIED — presence only** |
| LiveKit Cloud read access | Filtered, read-only `ListRooms` was verified in Phase 12.4; not repeated here | **VERIFIED — prior phase only** |
| LiveKit Agents SDK | `livekit-agents` 1.9.1; local import succeeds in `voice_agent/.venv` | **VERIFIED — local SDK** |
| SIP trunk and dispatch rule | Both configuration IDs absent | **BLOCKED** |
| Called DID metadata/fallback | Fallback DID absent; provider field names not verified with a SIP participant | **BLOCKED** |
| Gemini LLM | API key absent | **BLOCKED** |
| STT/TTS | Both selected as `mock`; live LiveKit pipeline rejects mock providers | **BLOCKED** |
| LiveKit plugin packages | Google 1.9.0, Silero 1.9.1, Deepgram 1.9.0, Cartesia 1.9.1 installed; ElevenLabs plugin absent | **PARTIALLY VERIFIED** |
| Backend connection | Live backend mode and required local backend settings are configured | **VERIFIED — configuration presence only** |
| Test DID / tenant routing | Fallback DID absent; existing hospital/branch scope is configured but actual inbound routing is untested | **BLOCKED** |
| Transfer | Disabled; no destination configured; no provider-specific transfer executor exists | **BLOCKED** |
| Jio mobile forwarding | Jio mobile is not a SIP endpoint; call-forwarding compatibility has not been confirmed | **BLOCKED — external provider dependency** |

The prior Phase 12.4 read-only cloud query is not evidence that a worker,
dispatch, SIP trunk, room, participant, inbound call, or telephone transfer is
active. No such resource or call was created or tested here.

## Voice lifecycle and safety changes

The current local changes preserve the existing voice architecture rather than
adding another worker:

- The LiveKit `Agent.on_user_turn_completed` hook runs deterministic safety
  evaluation before model generation. The installed SDK signature was
  confirmed from the local Agents 1.9.1 package.
- The LiveKit worker no longer exposes safety evaluation as a
  model-selectable tool. A safety-service failure fails closed; escalated calls
  block routine actions.
- Mutating actions are staged against an exact action/payload and require both
  an affirmative caller utterance observed on a later turn and the tool's
  explicit confirmation flag. Residual limitation: code cannot prove the model
  actually spoke the exact staged details before asking for confirmation.
- Backend call initialization rejection now stops the agent before greeting.
  Local text simulation refuses live-backend configuration so it cannot create
  a simulator session labelled as PSTN.
- Call shutdown maps the reason and measured duration, and logs whether the
  backend accepted call termination. Identical repeated end requests replay
  the existing result; conflicting end requests remain `409`.
- The SDK's primary `AgentSession` close is awaited before job-shutdown
  callbacks. Registered callbacks are then gathered concurrently, so ANVAYA's
  end-call callback can overlap the SDK's secondary session-close callback.
  This ordering is from installed SDK source, not a worker runtime test.
- Escalation reasons map to the corresponding backend enum. Escalation
  records are not telephone transfers. The adapter does not invoke a SIP/PSTN
  provider and cannot report `CONNECTED`.
- Backend receptionist replies, the internal simulator banner, safety-rule
  guidance, and demo transcript now identify an escalation as a recorded
  request and explicitly avoid claiming that staff were reached or a call was
  transferred.
- Readiness diagnostics report provider selection and credential presence
  without printing secrets. Provider credential presence does not prove validity
  or reachability.

## Backend and frontend safety

- Backend call-end replay and conflict behavior are covered by regression tests.
- Internal receptionist routes are mounted only for development/test
  `APP_ENV` values. Because the default is `development`, deployment automation
  must explicitly set production environment configuration.
- Browser E2E tests use test data and route interception; they do not prove
  connectivity to a live backend or real patient workflows.
- The production dashboard build passed using a temporary output directory.
  The internal simulator remains available only through the development/test
  boundary; no public deployment was performed.

## Exact validation evidence

Commands were run from the named project directory using the project's
existing virtual environment or package scripts.

| Command | Result |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest -q tests\test_telephony_context.py tests\test_realtime_pipeline.py tests\test_session_and_backend.py` (`voice_agent`) | **28 passed** |
| `.\.venv\Scripts\python.exe -m pytest -q tests\test_demos_and_failures.py tests\test_session_and_backend.py` (`voice_agent`) | **11 passed** |
| `.\.venv\Scripts\python.exe -m pytest -q app\tests\test_receptionist.py app\tests\test_safety_and_escalations.py app\tests\test_dashboard_sse_and_parity.py` (`backend`) | **27 passed, 1 skipped** |
| `npm run test:e2e -- --grep "escalation notice"` (`apps\supervisor-dashboard`) | **1 passed** |
| `.\.venv\Scripts\python.exe -m pytest -q` (`voice_agent`) | **65 passed, 1 warning** |
| `.\.venv\Scripts\python.exe -m pytest -q` (`backend`) | **50 passed, 1 skipped, 1 warning** |
| `npm test` (`apps\supervisor-dashboard`) | **4 files passed; 16 tests passed** |
| `npm run lint` (`apps\supervisor-dashboard`) | **Passed** |
| `npx tsc --noEmit` and `npx vite build --outDir <unique temporary directory> --emptyOutDir` | **Passed; 48 modules transformed** |
| `npm run test:e2e` (`apps\supervisor-dashboard`) | **18 passed** |
| `git diff --check` | **Exit 0**; Git reported existing LF/CRLF normalization warnings |
| Pylance syntax checks for `livekit_runner.py` and `telephony.py` | **No syntax errors** |
| LiveKit SDK local imports/version check | **Passed in `voice_agent/.venv`; SDK 1.9.1** |

The skipped backend test is the PostgreSQL-only coverage skipped because
`TEST_DATABASE_URL` was not configured; its fixture identifies PostgreSQL 16
CI as the alternate execution environment. Voice output also included the
existing pytest-asyncio fixture-loop-scope deprecation notice and a short test
HMAC-key warning. Backend output included a Starlette HTTP 413 constant
deprecation warning.

Pylance's workspace interpreter is `backend/.venv`, so it reports LiveKit
imports as unresolved in `livekit_runner.py`; the dedicated voice environment
has those imports and the voice suite passes. The Pylance interpreter was not
changed.

## Completion matrix

| Phase / capability | Status in this report |
|---|---|
| Phase 1 architecture audit | Complete in the existing audit; not repeated |
| Phases 2–10 | Existing phase reports are present; their historical results were not rerun here |
| Phase 11 | No phase-11-specific report was identified in `docs/production`; status is not independently established here |
| Phases 12.2–12.4 | Preparation and local setup documented; read-only LiveKit Cloud access previously verified in Phase 12.4 |
| Phase 12.5A | Inspection report exists; SDK shutdown-order wording corrected against installed SDK source |
| Local safety/lifecycle hardening | Implemented and covered by the current regression suites; not exercised in a live worker |
| Phase 12.5B controlled worker/agent-session test | **Not performed; current environment is not safe or ready** |
| Incoming SIP/PSTN call | **Not implemented/verified; external telephony setup required** |
| Human telephone transfer | **Not implemented/verified; provider execution and a configured destination required** |
| Public production deployment | **Not performed; hospital authorization and deployment controls required** |

## Phase 18 Verification Addendum — 2026-12-04

This addendum records the latest verification of Phase 15-17 integration code.
It supersedes earlier test-count summaries for this run, but does not replace
historical results. The full evidence and blockers are in
[PHASE_18_VERIFICATION_REPORT.md](./PHASE_18_VERIFICATION_REPORT.md).

- Repository branch and HEAD matched the required baseline. The worktree was
  already extensively modified; all pre-existing modified and untracked work
  was preserved.
- Local test results: backend **68 passed, 1 PostgreSQL-only test skipped** on
  isolated temporary SQLite; voice agent **89 passed**; dashboard **16 Vitest
  tests and 19 Playwright tests passed**; 52/52 dialogue/safety evaluation
  scenarios passed; RAG evaluation **11/12** with one irrelevant-query
  false-positive.
- Backend Ruff, mypy (113 files), pip checks, OpenAPI validation, dashboard
  lint/build, voice source Ruff, and voice compile checks passed. Alembic
  migration graph and offline SQL generation passed, with
  `0004_phase15_17_integrations` as the code head.
- Docker Desktop was unavailable and `127.0.0.1:5432` refused connections.
  The applied PostgreSQL revision, PostgreSQL schema parity, and PostgreSQL
  regression suite therefore remain **unverified**. The SQLite results are
  not PostgreSQL results.
- Current configuration selects `local_sim`, `mock_his`, and mock messaging.
  Some LiveKit base credential fields are present, but SIP trunk and dispatch
  IDs are absent; no provider health check, sandbox call, real appointment, or
  patient message was made. No live integration is verified.
- Readiness reporting now treats configuration separately from connectivity
  and fails closed for unimplemented LiveKit dispatch/transfer actions. The
  dashboard reports configured-but-unverified status instead of implying
  connectivity.
- The unified synthetic backend orchestration test passed with mock/local
  providers. Browser E2E used route interception and demo/local simulator
  surfaces; it did not demonstrate a live backend-to-dashboard patient
  journey. The internal `/patient` simulator is not a production patient portal.
- Remaining blockers include PostgreSQL access for migration/schema checks,
  authorized provider sandboxes and safe synthetic test destinations, actual
  provider-side LiveKit dispatch/transfer, and the remaining production
  readiness work.

## Phase 18.1 Stabilization Addendum — 2026-12-04

Follow-up verification and findings are recorded in
[PHASE_18_VERIFICATION_REPORT.md](./PHASE_18_VERIFICATION_REPORT.md). This
addendum supersedes the Phase 18 RAG and voice import-lint findings for the
latest local run; it does not change the PostgreSQL or live-provider blockers.

- The RAG lexical-support guard and focused regression test resolve the prior
  MRI/pet false positive. The multilingual benchmark now passes **12/12
  (100%)**, including the irrelevant-query rejection and existing typo case.
- Ruff's 12 voice-test `I001` import-order findings were safely auto-fixed
  without weakening lint rules. Voice source and test Ruff checks pass.
- Latest suites: backend **69 passed, 1 PostgreSQL-only test skipped** on
  isolated SQLite; voice **89 passed**; dashboard **16 Vitest and 19
  Playwright tests passed**. Backend mypy (113 source files), Ruff and pip
  check; voice compileall and pip check; dashboard lint/build; and the focused
  RAG test pass. The dialogue/safety result remains **52/52** from Phase 18.
- Alembic's source history reaches code head
  `0004_phase15_17_integrations`; the applied PostgreSQL revision is unknown.
  Docker Desktop was unavailable and port 5432 refused connections, so
  PostgreSQL migration state, schema parity, and PostgreSQL-specific behavior
  remain **BLOCKED / unverified**. No database was started or modified.
- No live provider actions or patient-facing deployment were exercised.
  ANVAYA remains **not production-ready**; the RAG fix does not establish
  PostgreSQL, sandbox, or live-provider readiness.

## Blockers and next safe steps

1. Do not start the worker with the current live backend configuration. First
   arrange an explicitly approved isolated test backend (or process-scoped
   mock backend), a synthetic test DID for a room-only test, and test-only
   tenant/branch scope.
2. Obtain and locally configure authorized Gemini, streaming STT, and TTS
   provider credentials, with privacy, data-handling, quota, and cost approval.
   The test must not use patient information.
3. Before any SIP test, select a telephony provider, provision an approved SIP
   trunk and dispatch route, establish the DID/tenant/branch mapping, and
   confirm provider metadata names from actual SIP-originated participant
   evidence. Separately confirm whether Jio call forwarding can reach that
   provider; do not assume it can.
4. Implement and independently test a provider-specific human transfer only
   after a real authorized destination and route exist. Keep transfer disabled
   until then.
5. Ensure deployment sets `APP_ENV=production` and verifies the internal
   receptionist routes are absent. Supply the missing PRD/TRD before claiming
   requirement-level acceptance.
6. Only after explicit approval, execute the Phase 12.5B isolated worker
   procedure in the existing Phase 12.5A report. It must include resource
   ownership, scoped cleanup, and a final check that only resources created
   for that test are removed.

## Final status

**Local regression status: PASS. Production inbound-call readiness: BLOCKED.**
The code is prepared for further isolated local work, but the LiveKit worker
cannot safely initialize with the current provider/backend/DID configuration.
LiveKit Cloud room access was previously verified read-only; SIP, inbound
telephone calls, Jio forwarding, and real human transfers remain unverified.


---

## Phase 13.2 Update — LiveKit Runtime Integration & Production Voice Readiness

> Added preserving all prior Phase 1–13.1 readiness history above. Full implementation and verification record: [phase-13-2-livekit-runtime-integration.md](file:///C:/ANVAYA/docs/production/phase-13-2-livekit-runtime-integration.md).

### Summary of Resolved Phase 13.2 Workstreams

1. **Isolated `voice_agent/.venv` Dependencies Resolved:** Added `faster-whisper>=1.2.1,<2.0.0` and `pyttsx3>=2.99,<3.0.0; sys_platform == 'win32'` to `voice_agent/pyproject.toml` and installed `pip install -e ".[livekit,local-voice,dev]"` cleanly (`pip check`: `No broken requirements found.`).
2. **PyAV 19 + `faster-whisper` Decode Fix:** `_wav_bytes_to_float32_16k_mono()` in `voice_agent/anvaya_voice/providers/stt.py` decodes PCM via stdlib `wave` + `numpy` + `livekit.rtc.AudioResampler` and feeds 1D `float32` 16 kHz mono audio directly into `model.transcribe(...)`, avoiding PyAV 19's `metadata_errors` incompatibility.
3. **LiveKit Agents `1.9.1` Adapter & Session Lifecycle Completion:** Updated `livekit_local.py` (`_effective_timeout`, `_resolve_tools_for_choice`, `_ollama_messages`, `_WindowsSapiChunkedStream._run`) and completed `create_livekit_session_bundle()` / `LiveKitSessionBundle` / `SafetyGatedANVAYAAgent` in `livekit_runner.py` (enforcing safety + confirmation observation on both `on_user_turn_completed` and `llm_node`, using `TurnHandlingOptions`, binding `function_tools_executed`/`error` events, and implementing `asyncio.Lock`-guarded `shutdown()` with `OpenAPIBackendAdapter.aclose()`).
4. **Spoken Confirmation Safety Gate (`tools.py`):** Added backend slot/appointment grounding (`SLOT_UNAVAILABLE`, `CONSULTATION_TYPE_MISMATCH`), `_action_fingerprint()`, localized `_format_spoken_confirmation_prompt()`, `_dispatch_pending_confirmation_prompt()` with `SpeechHandle.add_done_callback`, strict `STAGED` -> `DISPATCHED` -> `COMPLETED` / `INTERRUPTED` state transitions, and `_consumed_confirmations` replay protection.
5. **Non-PHI Log Redaction & Readiness Separation:** Masked sensitive keys (`token`, `secret`, `password`, `otp`, `authorization`, `transcript`, `utterance`, `patient_request`, `full_name`, `phone`, `caller_number`, `email`) in `logging_utils.py`, and separated `local_runtime_ready` from `pstn_ready` in `telephony.py`.
6. **Backend Safety Lint Hygiene:** Wrapped `ISC004` multi-line strings cleanly in `backend/app/safety/rules.py` without changing rule semantics.

### Phase 13.2 Observed Post-Edit Verification Ledger

| Subsystem | Check | Observed Result |
|---|---|---|
| `voice_agent` | `pip check` & `compileall -q anvaya_voice tests` | Pass (`No broken requirements found.`, exit `0`) |
| `voice_agent` | `ruff check` (9 touched Python files) | Pass (`0` errors remaining) |
| `voice_agent` | `pytest -q` | Pass (`87 passed, 1 warning in 24.15s`) |
| `voice_agent` | `scripts/run_local_pipeline_smoke.py --run-local` | Pass (`local_voice_pipeline=PASS`, Whisper + loopback Ollama + Windows SAPI 22050 Hz WAV) |
| `evaluation` | `evaluation/runners/run_evaluation.py` | Pass (`52/52` scenarios, `100.0%`, `0` missed red flags, `0` unsafe responses) |
| `backend` | `pip check`, `ruff check app`, `mypy app` | Pass (`No broken requirements found.`, `All checks passed!`, `86` source files clean) |
| `backend` | `alembic current` (PostgreSQL `16-alpine`) | Pass (`0002_realtime_events (head)`) |
| `backend` | `pytest -q` (`TEST_DATABASE_URL` PostgreSQL `anvaya_test`) | Pass (`51 passed, 1 warning in 89.99s`, `0` skipped) |
| `apps/supervisor-dashboard` | `npm run lint`, `npm test -- --run`, `npm run build`, `npm run test:e2e` | Pass (`0` lint errors, `16/16` Vitest, `48` Vite modules in `2.71s`, `18/18` Playwright E2E) |

### Phase 13.2 Final Production Status Split

- **Local LiveKit + Voice Runtime Integration:** **READY / VERIFIED** (`Phase 13.2 COMPLETE — local integration verified`).
- **Hospital PSTN / Live SIP Telephony & Public Production:** **BLOCKED** — LiveKit Cloud SIP trunk, dispatch rules, hospital fallback DID, Jio/PBX call transfer hardware, SMS/WhatsApp provider integration, and host-level Kannada/Hindi speech synthesis voices (when absent from Windows SAPI) remain outside local sandbox scope.


---

## Phase 13.3 Update — Codebase Cleanup, Repository Hygiene & README Overhaul

> Added preserving all prior Phase 1–13.2 readiness history above. Full cleanup & RAG audit record: [phase-13-3-codebase-cleanup.md](file:///C:/ANVAYA/docs/production/phase-13-3-codebase-cleanup.md).

- **Hygiene & Lint Alignment:** Added `[tool.ruff]` to `voice_agent/pyproject.toml`, aligned `local-voice` extra constraint, fixed all Ruff findings across handwritten `voice_agent/` and `evaluation/` files (`0` remaining errors), fixed dead dashboard keys (`VITE_API_BASE_URL` / `VITE_EVENTS_STREAM_URL` -> actual `VITE_ANVAYA_*` variables) in root `.env.example`, and removed stale `Person 1` copy in `App.tsx`.
- **RAG Implementation Audit:** Verified `KnowledgeDocument` + `KeywordApprovedKnowledgeAdapter` (`POST /api/v1/knowledge/query`, audit logs, `DO_NOT_FABRICATE` fallback, `lookup_hospital_knowledge` LiveKit tool) are implemented and integrated, while `PgVectorKnowledgeAdapterPlaceholder`, embeddings, and document chunking/ingestion are planned (`NotImplementedError`).
- **Documentation & README Overhaul:** Completely rewrote root `README.md` (`A`–`N`) and updated component READMEs (`backend`, `voice_agent`, `supervisor-dashboard`, `evaluation`, `data`) and active runbooks while preserving all historical docs.
- **Post-Cleanup Verification:** `voice_agent` Ruff (`0` errors), `pip check`, `pytest` (`87 passed`), local voice smoke (`PASS`), `evaluation` (`52/52 passed`), `backend` Ruff (`0`), `mypy` (`86` files), `alembic current` (`0002_realtime_events`), PostgreSQL `pytest` (`51 passed, 0 skipped`), and `supervisor-dashboard` ESLint (`0`), Vitest (`16/16`), Vite build (`2.62s`), and Playwright E2E (`18/18`) all passed.


---

## Phase 14 Update — Production-Grade Local Hybrid RAG Implementation

> Added preserving all prior Phase 1–13.3 readiness history above. Full Phase 14 audit, benchmarks, and verification ledger: [phase-14-rag-implementation.md](file:///C:/ANVAYA/docs/production/phase-14-rag-implementation.md).

- **Hybrid RAG Operational Locally (`COMPLETE` for local pipeline; `pgvector` extension `BLOCKED` on stock `postgres:16-alpine`):**
  - Added Alembic migration `0003_rag_knowledge_chunks` (`knowledge_documents` lifecycle columns + `knowledge_chunks` table with JSONB embeddings, model ID, dimensions, heading/page metadata).
  - Implemented TXT/Markdown validation (`chunking.py`, `ingestion.py`), 5-state lifecycle (`UPLOADED`, `PENDING_APPROVAL`, `APPROVED`, `REJECTED`, `ARCHIVED`), SHA-256 deduplication, versioned re-ingestion, and explicit rejection of `.pdf`/binary/oversized/empty uploads.
  - Integrated quantized local CPU ONNX multilingual embeddings (`Xenova/multilingual-e5-small`, 384-dim via `onnxruntime`, `local_files_only=True` at runtime, explicit `python -m app.knowledge.cli download-model` setup) and `HybridApprovedKnowledgeAdapter` (calibrated E5 cosine + keyword fallback) plus `prompt_defense.py` untrusted-data framing.
  - Added supervisor-only `/api/v1/knowledge/documents*` & `/knowledge/status` endpoints, updated `contracts/openapi.yaml` (`62` operations), integrated rich citations + branch scoping into `OpenAPIBackendAdapter.lookup_knowledge()` / `lookup_hospital_knowledge()`, and added the `Knowledge Base` tab in `apps/supervisor-dashboard`.
- **Verified Outcomes:** Backend (`pip check`, `ruff` `0`, `mypy` `93` files `0`, `alembic current` `0003_rag_knowledge_chunks`, PostgreSQL `pytest` `57 passed`), `voice_agent` (`ruff` `0`, `88 passed`, local pipeline smoke `PASS`), `supervisor-dashboard` (ESLint `0`, `16/16` Vitest, `49` Vite modules, `18/18` Playwright E2E), `52/52` dialogue eval, and `11/12` (`91.67%`, avg `13.52 ms`) multilingual RAG evaluation (`en`, `hi`, `kn`, `hinglish`, `kanglish`, typo, unapproved rejection).


---

## Phase 15–17 Update — Real-World Integrations Milestone (Telephony, HIS/EMR, Messaging)

> Added preserving all prior Phase 1–14 readiness history above. Full implementation and verification record: [phase-15-17-real-world-integrations.md](file:///C:/ANVAYA/docs/production/phase-15-17-real-world-integrations.md).

- **Implemented Integration Architecture (`PASS` locally; external live gateways `BLOCKED`):**
  - **Phase 15 (Telephony):** `TelephonyProviderPort`, `LocalSimulatedTelephonyAdapter`, `LiveKitSipTelephonyAdapter`, signed inbound webhooks (`X-Anvaya-Signature` HMAC + timestamp replay guard + `telephony_events` dedup), DID -> Hospital/Branch routing, 5-stage human escalation/transfer lifecycle (`STAFF_NOTIFIED` -> `TRANSFER_REQUESTED` -> `TRANSFER_ACCEPTED` -> `TRANSFER_COMPLETED` / `TRANSFER_FAILED`), and 5-tier readiness telemetry (`GET /api/v1/telephony/readiness`).
  - **Phase 16 (HIS/EMR):** `HISAdapterPort`, `LocalDatabaseHISAdapter`, `FhirR4HISAdapter` (`bearer`/`client_credentials`/`none` auth, retries, correlation IDs, mandatory `GET /Slot/{id}` `status == "free"` pre-booking revalidation, `Encounter` checkpoint sync), `GET /api/v1/his/readiness`, `OtpProviderPort`, and patient communication consent preferences (`/api/v1/patients/{id}/communication-preferences`).
  - **Phase 17 (Patient Messaging):** `WhatsAppCloudApiProvider` (Meta Graph API v21.0 + `X-Hub-Signature-256` + Hub challenge), `SmsGatewayProvider`, `EmailGatewayProvider`, opt-out enforcement (`PATIENT_OPTED_OUT`, `CHANNEL_OPTED_OUT`), 7-state notification lifecycle, `/api/v1/notifications`, `/retry`, `/readiness`, `/webhooks/delivery`, and non-fatal post-commit appointment book/reschedule/cancel triggers.
  - **Database, Contracts & UI:** Migration `0004_phase15_17_integrations` (applied to live `anvaya-postgres` before daemon stop), `contracts/openapi.yaml` (`70` paths / `74` operations, `openapi-typescript` types regenerated), and Supervisor Dashboard `Integrations & Comms` tab (`IntegrationsPanel.tsx`) + transfer controls (`EscalationCentre.tsx`).
- **Observed Final Verification:** Backend (`ruff` `0`, `mypy` `0` across `113` files, `pip check` clean, `pytest -q` `63 passed, 1 skipped` on temp SQLite due to stopped local Docker Postgres daemon), `voice_agent` (`ruff` `0`, `88 passed`, local smoke `PASS`), `evaluation` (`52/52` dialogue/safety, `11/12` RAG), and `supervisor-dashboard` (ESLint `0`, `16/16` Vitest, `50` Vite modules, `19/19` Playwright E2E).
