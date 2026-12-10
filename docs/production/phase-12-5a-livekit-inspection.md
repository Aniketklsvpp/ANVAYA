# Phase 12.5A - LiveKit Code and Configuration Inspection

## 1. Executive summary

**Status: NOT READY to execute Phase 12.5B as currently configured.** The
existing LiveKit worker is the production-intended real-time voice pipeline,
and its control flow is suitable for a later isolated room test. However, the
current configuration snapshot selects mock STT/TTS and has no Gemini
configuration; the worker rejects those settings before starting. The
configured backend is live, so running the worker with the current environment
could create persistent backend records. A room test must explicitly select
the mock backend or use a separately approved isolated test backend.

The local voice-agent suite passed. No worker was started, no LiveKit Cloud
request was made, and no external service or resource was contacted in Phase
12.5A. Phase 12.4's successful filtered, read-only `ListRooms` result is prior
evidence only; it was not repeated here.

This report distinguishes source inspection, offline test evidence, and
previous-phase results. It does not claim that a real agent session, SIP
ingress, PSTN call, Jio forwarding, or transfer has been verified.

## 2. Repository state and scope

| Check | At inspection start | At inspection end |
|---|---|---|
| Branch | `integration/full-stack` | `integration/full-stack` |
| HEAD | `be65c735c6885fb93a3864e9abf9bfd115742681` | `be65c735c6885fb93a3864e9abf9bfd115742681` |
| `voice_agent/.env` | Present; ignored by Git; contents not displayed | Preserved; contents not displayed |
| `voice_agent/.venv` | Present, with LiveKit packages installed | Preserved |
| Working-tree changes | Extensive pre-existing modifications and untracked files listed below | Preserved; this report is the only file added in this phase |

No branch, commit, credential, environment file, database, application code,
dependency manifest, or external resource was changed. No reset, clean, stash,
or revert was run. The report target did not exist before this phase.

### Pre-existing modified files

- Repository root: `.env.example`.
- `apps/supervisor-dashboard/`: `e2e/supervisor.spec.ts`,
  `package-lock.json`, `package.json`, `playwright.config.ts`, `src/App.tsx`,
  `src/api/__tests__/liveAdapter.test.ts`, `src/api/client.ts`,
  `src/api/generated/schema.ts`, `src/api/liveAdapter.ts`,
  `src/api/mockAdapter.ts`, `src/components/AnalyticsPanel.tsx`,
  `src/components/AuditHistoryPanel.tsx`, `src/components/CallDetailsPanel.tsx`,
  `src/components/EscalationCentre.tsx`, `src/components/LiveCallsTable.tsx`,
  `src/components/OverviewBar.tsx`, `src/components/PatientJourneyPanel.tsx`,
  `src/main.tsx`, `src/styles.css`, `src/types/supervisor.ts`,
  `src/utils/metrics.ts`, `src/vite-env.d.ts`, `vite.config.ts`,
  `vitest.config.ts`.
- `backend/`: `app/api/v1/dashboard.py`, `app/api/v1/escalations.py`,
  `app/api/v1/health.py`, `app/api/v1/notifications.py`,
  `app/api/v1/patients.py`, `app/api/v1/router.py`, `app/api/v1/safety.py`,
  `app/appointments/service.py`, `app/calls/service.py`,
  `app/core/config.py`, `app/core/dependencies.py`, `app/core/exceptions.py`,
  `app/core/idempotency.py`, `app/core/logging.py`, `app/core/security.py`,
  `app/dashboard/service.py`, `app/database/base.py`,
  `app/database/session.py`, `app/journey/service.py`, `app/main.py`,
  `app/models/__init__.py`, `app/models/patient.py`,
  `app/notifications/service.py`, `app/patients/service.py`,
  `app/safety/rules.py`, `app/seed.py`, `app/tenants/service.py`,
  `app/tests/conftest.py`,
  `app/tests/test_appointments_and_concurrency.py`,
  `app/tests/test_backend_hardening.py`,
  `app/tests/test_dashboard_sse_and_parity.py`,
  `app/tests/test_knowledge_ops_notifications.py`,
  `app/tests/test_safety_and_escalations.py`, `pyproject.toml`,
  `scripts/mint_dev_token.py`, `scripts/run_hackathon_demo.py`.
- Other modified files: `contracts/openapi.yaml`, `data/safety_rules.json`,
  `docs/final-demo-runbook.md`, `docs/single-laptop-runbook.md`,
  `evaluation/reports/latest_evaluation_report.json`,
  `evaluation/reports/latest_evaluation_report.md`.
- `voice_agent/`: `.env.example`, `anvaya_voice/backend/openapi_adapter.py`,
  `anvaya_voice/config.py`, `anvaya_voice/conversation.py`,
  `anvaya_voice/language.py`, `anvaya_voice/livekit_runner.py`,
  `anvaya_voice/prompts/instructions.py`, `anvaya_voice/session.py`,
  `anvaya_voice/tools.py`, `pyproject.toml`,
  `tests/test_language_and_conversation.py`,
  `tests/test_outage_and_recovery.py`,
  `tests/test_realtime_pipeline.py`.

### Pre-existing untracked files

- `apps/supervisor-dashboard/`: `e2e/live-integration.spec.ts`,
  `e2e/patient-receptionist.spec.ts`, `e2e/responsive-and-a11y.spec.ts`,
  `eslint.config.mjs`, `playwright.live.config.ts`,
  `src/PatientReceptionist.tsx`, `src/components/AppointmentsPanel.tsx`,
  `src/components/ui/Icons.tsx`, `src/components/ui/UiPrimitives.tsx`,
  `src/internalSimulator.ts`, `src/internalSimulatorLoader.ts`,
  `src/utils/__tests__/internalSimulator.test.ts`,
  `src/utils/__tests__/metrics.test.ts`, `src/utils/formatters.ts`.
- `backend/`: `app/api/v1/receptionist.py`, `app/receptionist/intent.py`,
  `app/receptionist/language.py`, `app/receptionist/session.py`,
  `app/receptionist/speech.py`, `app/schemas/receptionist.py`,
  `app/tests/test_receptionist.py`, `scripts/refresh_dev_env.py`.
- `docs/`: `phase-8-demo-checklist.md`, `phase-8-design-system.md`,
  `phase-8-final-report.md`, `phase-8-frontend-audit.md`, and in
  `docs/production/`: `ANVAYA-PRODUCTION-READINESS-REPORT.md`,
  `FINAL-INDEPENDENT-VERIFICATION-REPORT.md`,
  `phase-1-architecture-audit.md`, `phase-2-environment-boundary.md`,
  `phase-3-voice-agent-integration.md`, `phase-4-telephony-integration.md`,
  `phase-5-human-handoff.md`, `phase-6-notifications.md`,
  `phase-7-supervisor-dashboard.md`, `phase-8-security-observability.md`,
  `phase-9-integration-testing.md`, `phase-10-deployment-runbook.md`,
  `phase-12-1-telephony-discovery.md`, `phase-12-2-livekit-preparation.md`,
  `phase-12-3-livekit-connectivity.md`,
  `phase-12-4-livekit-local-setup.md`.
- Other untracked files: `evaluation/pyproject.toml`,
  `voice_agent/anvaya_voice/telephony.py`,
  `voice_agent/tests/test_telephony_context.py`.

The new Phase 12.5A report is the only additional untracked path after
inspection.

## 3. Evidence and inspected implementation

**Code-inspection evidence** below comes from the current source, not from a
running worker. Key files:

- [`voice_agent/anvaya_voice/cli.py`](../../voice_agent/anvaya_voice/cli.py)
- [`voice_agent/anvaya_voice/config.py`](../../voice_agent/anvaya_voice/config.py)
- [`voice_agent/anvaya_voice/livekit_runner.py`](../../voice_agent/anvaya_voice/livekit_runner.py)
- [`voice_agent/anvaya_voice/telephony.py`](../../voice_agent/anvaya_voice/telephony.py)
- [`voice_agent/anvaya_voice/tools.py`](../../voice_agent/anvaya_voice/tools.py)
- [`voice_agent/anvaya_voice/backend/openapi_adapter.py`](../../voice_agent/anvaya_voice/backend/openapi_adapter.py)
- [`backend/app/api/v1/calls.py`](../../backend/app/api/v1/calls.py)
- [`backend/app/calls/service.py`](../../backend/app/calls/service.py)
- [`voice_agent/pyproject.toml`](../../voice_agent/pyproject.toml)

### Actual worker entry point and startup

The project console entry and module entry are `anvaya_voice.cli:main`.
The established command, run from `C:\ANVAYA\voice_agent`, is:

```powershell
.\.venv\Scripts\python.exe -m anvaya_voice.cli --livekit
```

This command was established by code inspection and **was not run**. The CLI
loads `VoiceAgentConfig.from_env()` and `--livekit` directly invokes
`run_livekit_worker()`. The CLI's `--local-text` path instead builds the
non-LiveKit `VoiceSession` simulation. `ANVAYA_MODE=local_mock` does not make
the `--livekit` worker use mock audio providers.

For a `ConfigurationError`, the CLI writes a concise message to stderr and
returns exit code 2. Other worker/job exceptions are handled by the LiveKit
worker runtime; the nested job entrypoint has no broad catch around provider
construction, `AgentSession.start()`, or greeting generation. Once backend
call initialization is accepted, ANVAYA registers its end-call callback
before constructing the session, so a later job shutdown has a cleanup path.
That path has not been exercised.

The LiveKit runner logs a non-secret readiness report, validates LiveKit,
Gemini, and non-mock STT/TTS settings, constructs the selected provider
plugins, and calls `agents.cli.run_app(WorkerOptions(...))`. It does not call
LiveKit Cloud room, SIP trunk, or dispatch-rule creation APIs. The worker
connects to LiveKit as a worker process and waits for a dispatched job.

The current `WorkerOptions` does not set `agent_name`. LiveKit Agents 1.9.1
uses automatic room dispatch when no named agent is configured; the SDK reads
`LIVEKIT_AGENT_NAME` for named/explicit dispatch. The LiveKit API's
`CreateAgentDispatchRequest` takes an `agent_name` and room name. Neither the
name nor a dispatch has been configured or tested in this phase.

The candidate metadata keys above are ANVAYA's accepted aliases, not
confirmed provider/SIP participant field names. The extractor reads mappings
from supported metadata/attribute locations; no actual SIP participant was
available to confirm which keys LiveKit Cloud will supply.

### Job and `AgentSession` lifecycle

For a dispatched job, the nested entrypoint in `livekit_runner.py`:

1. Connects the job context to its room.
2. Builds the backend client and `AnvayaToolExecutor`.
3. Uses the room name as the external call SID and searches room/participant
   attributes and metadata for routing context. Dialed-number aliases include
   `dialed_number`, `dialedNumber`, `did_number`, `sip_to`, `sip.toAddress`,
   and `sip_toAddress`; caller aliases include `caller_number`,
   `callerNumber`, `caller_id`, `sip_from`, `sip.fromAddress`, and
   `sip_caller`. Participant identity aliases include
   `participant_identity`, `participantIdentity`, and `identity`. It validates
   the dialed number and optional caller identifier. Caller ID is routing
   context, **not verified patient identity**.
4. Disconnects and returns before starting the agent if metadata is invalid or
   call initialization is rejected.
5. After an accepted initialization, creates the tools and registers a job
   shutdown callback to end the backend call.
6. Constructs `AgentSession` with Silero VAD, the selected STT/TTS plugins,
   Google Gemini LLM, and the ANVAYA agent prompt; starts it in the room and
   requests a greeting.

The worker contains handling for invalid metadata, rejected backend
initialization, and exceptions in its backend cleanup callback. These are
source-level paths only; no job, participant, initialization failure, or
shutdown was exercised. The callback catches and logs an exception rather
than surfacing a failed call-end operation to the worker caller.

`AgentSession.start()` also registers SDK job-shutdown cleanup. Source
inspection of the installed Agents 1.9.1 SDK shows `_shutdown_job` awaits the
job entrypoint and primary `AgentSession` close before running registered
callbacks. The registered callbacks themselves are gathered concurrently;
this includes ANVAYA's backend end request and the session's registered close
callback. Thus the primary session close precedes ANVAYA cleanup, but the
backend request may overlap the SDK's secondary close callback. This is
confirmed from SDK source, not a running worker; timeout and exceptional
shutdown behavior still require an authorized runtime test.

Silero's ONNX model is packaged locally in the installed plugin and its
session is loaded synchronously by `silero.VAD.load()` inside the job
entrypoint. No VAD prewarm function is configured. Actual model initialization
and session teardown have not been tested through a worker.

### Providers and configuration

`VoiceAgentConfig.from_env()` loads `voice_agent/.env` without overriding
process environment values. The supported names include `LIVEKIT_URL`,
`LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `GEMINI_API_KEY`,
`ANVAYA_STT_PROVIDER`, `ANVAYA_TTS_PROVIDER`,
`ANVAYA_BACKEND_MODE`, `ANVAYA_FALLBACK_DID_NUMBER`, tenant IDs, SIP IDs, and
transfer settings. Secret values are intentionally not included here.

| Configuration item | Inspection finding |
|---|---|
| LiveKit URL/key/secret | Phase 12.4 confirmed all three present without displaying values. The ignored `voice_agent/.env` still exists. |
| LiveKit SDK | Installed in `voice_agent/.venv`; `livekit-agents` 1.9.1 and `livekit-api` 2.0.1. |
| Current mode/backend | Snapshot: `ANVAYA_MODE=local_mock`; backend mode is `live`, with backend URL/service authentication and hospital/branch IDs configured. |
| Gemini | Not configured in the inspected snapshot. |
| STT/TTS | Both select `mock` in the inspected snapshot. |
| SIP | Trunk ID and dispatch-rule ID are absent. |
| Fallback DID | Absent. |
| Transfer | Disabled. |
| Agent name | Not explicitly configured. |

The LiveKit worker requires Gemini and rejects mock STT and mock TTS before
importing or starting the worker. Supported live providers are Deepgram or
Google STT; Cartesia, ElevenLabs, or Google TTS; Gemini LLM; and Silero VAD.
Thus, the LiveKit audio pipeline cannot initialize with only LiveKit
credentials and no external AI-provider configuration. Deepgram requires
`DEEPGRAM_API_KEY`; Cartesia requires `CARTESIA_API_KEY`; Gemini requires
`GEMINI_API_KEY`; Google provider branches require Google application
credentials.
Provider credentials or Google credential-file usability have not been
verified. The LiveKit optional dependency extra contains Google, Deepgram,
Cartesia, and Silero plugins but not `livekit-plugins-elevenlabs`, although
the runner has an ElevenLabs import branch.

The startup readiness report is secret-safe, but its STT/TTS configured flags
mean “provider name is not `mock`”; they do not prove the provider's
credentials are present or usable. The worker's subsequent configuration
checks catch several missing credentials, but Google credential-path presence
does not prove that the path is valid or readable.

### Backend call-session integration

`build_backend_client()` selects a mock backend only when
`ANVAYA_BACKEND_MODE=mock`; the inspected setting is `live`. In live mode,
`AnvayaToolExecutor.initialize_call()` requires a dialed number and delegates
to `OpenAPIBackendAdapter`. The adapter uses the configured hospital/branch
scope, uses the room name as the external call SID, and creates a call with
channel `PSTN`. The backend call-start path persists a call session and related
journey/audit/realtime records; caller number is not patient verification.
The backend has a uniqueness constraint on hospital plus external call SID,
but the worker has no separate process-level duplicate-job guard.

The adapter's `PSTN` channel is unsuitable for a WebRTC/browser test room.
Using the current live backend in a room test risks creating a misleading
PSTN-labeled database record. The current hospital/branch configuration is
explicit, so no tenant is resolved from the test DID; the fallback number
would still be required by the worker's metadata validation. Use the mock
backend for an isolated agent-session test. A backend-persistence test needs a
separately approved test database and corrected/appropriate channel semantics.

At the Phase 12.5A inspection snapshot, the worker's shutdown callback always
requested `COMPLETED` with duration `0` and did not check the returned
`BackendOperationResult`. Later production-hardening changes now map shutdown
reason and measured duration, and check/log the backend result. Those changes
have passed focused local tests but have not yet been exercised in a LiveKit
worker or against a backend persistence environment.

### Safety escalation and telephone transfer

At the Phase 12.5A inspection snapshot, the LiveKit tool list included a
deterministic safety-evaluation tool and a human-escalation tool.
Subsequent hardening moved deterministic safety evaluation before model
generation and removed it from the model-selectable tool list. It also binds
mutation confirmation to a staged action and an observed affirmative caller
utterance. These changes have local test coverage but have not been validated
in a live worker. Backend handoff creates an escalation record; that record is
not a telephone transfer.

`TelephonyTransferAdapter` is a separate boundary and is not invoked by the
LiveKit tool handlers. With transfers disabled it returns
`NOT_CONFIGURED`; even when enabled with a destination, its current outcome
is only `REQUESTED` and its code explicitly leaves provider-specific SIP
execution outside this package. The inspected transfer setting is disabled.
No actual human phone transfer is implemented or verified by this path.

### Other receptionist implementation

The internal `/patient` simulator is loaded only when the internal simulator
feature is enabled. Its local-only backend route creates a separate
`WEBRTC`-channel session with a `WEB-...` external SID. It does not register a
LiveKit worker and cannot receive the worker's LiveKit job. The local text
`VoiceSession` is likewise a separate CLI simulation. These paths do not
compete for LiveKit dispatch, but should remain stopped during the controlled
worker test to avoid unrelated browser/backend sessions.

## 4. Existing test coverage and results

**Executed offline command**, from `C:\ANVAYA\voice_agent`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

**Result: 58 passed, 0 failed, 0 skipped, 1 warning, in 1.22 seconds.**
Pytest also emitted its existing `pytest-asyncio` fixture-loop-scope
deprecation notice at startup. The one test warning was an existing short
HMAC test key warning in `test_openapi_adapter_blocks_phi_mutation_without_verification_token`.
No test changes were made.

Relevant tests inspected included:

- `tests/test_realtime_pipeline.py`
- `tests/test_outage_and_recovery.py`
- `tests/test_session_and_backend.py`
- `tests/test_telephony_context.py`
- `tests/test_openapi_adapter.py`

The tests cover local/mock voice and backend behavior, metadata validation,
and backend adapter behavior through mocked HTTP transports. Search of the
voice tests found no `LiveKitAPI`, room service, dispatch service, or real
`AgentSession` lifecycle integration. The full suite did not start a LiveKit
worker or make external service requests. Backend test-suite commands were
not run in this phase; no test was allowed to target a persistent backend.

## 5. Blockers

### P0 - Prevents a safe agent-session test with the current snapshot

1. **Live audio/LLM providers are not ready.** The inspected configuration has
   no Gemini configuration and uses mock STT/TTS. `resolve_livekit_pipeline_spec()`
   fails before `run_app()`. No agent session can start until provider
   configuration is supplied and approved for a controlled test.
2. **The backend is configured live.** Running a room job with the current
   environment could write persistent records. The adapter labels a LiveKit
   WebRTC test call `PSTN`. Phase 12.5B must override to
   `ANVAYA_BACKEND_MODE=mock`, or use a specifically approved isolated backend
   environment after channel semantics are addressed.
3. **No validated test DID is configured.** The worker rejects calls without
   a valid dialed-number/DID context. An isolated mock-backend room test needs
   an explicitly synthetic, test-only E.164 fallback in the worker process,
   never a real hospital or patient number.

### P1 - Important; limits scope or reliability

1. No SIP trunk or SIP dispatch rule is configured. No actual SIP-originated
   participant, provider metadata, inbound call, Jio forwarding, or PSTN
   route can be tested. A WebRTC room test does not prove SIP/PSTN readiness.
2. Actual provider metadata field names are unconfirmed. Current extraction
   accepts a set of candidate room/participant metadata keys; those aliases
   have only local unit-test evidence.
3. The worker has no explicit duplicate-job guard. Backend uniqueness protects
   one persisted call identity, but is not a substitute for one worker and one
   unique test room.
4. The Phase 12.5A callback mapped every shutdown to `COMPLETED`, duration `0`,
   and ignored rejected results. Subsequent hardening corrects reason and
   duration mapping and checks results. The SDK awaits its primary session
   close first, but then gathers registered callbacks concurrently; this path
   remains untested in a running worker.
5. Escalation creates a backend record only. The existing LiveKit tools do
   not perform a real transfer, and the transfer adapter does not invoke a
   provider.
6. The Phase 12.5A readiness flags only reflected non-mock provider selection.
   Subsequent hardening checks for configured credentials for the selected
   providers and a Google credential file's presence, but cannot prove that
   credentials are valid or that remote services are reachable. The
   ElevenLabs branch's plugin dependency and synchronous VAD loading remain
   unverified in a worker.
7. A true live-provider test will make requests to the configured AI provider
   services. Their credentials, quotas, cost, data handling, and explicit
   authorization must be confirmed before such a test.
8. Phase 12.4 proved `room_list` read access only. Cloud permissions to create
   a temporary room or dispatch an agent, and to delete the test resources,
   are unverified.

### P2 - Improvement; does not by itself prevent an isolated test

1. The installed SDK's `agents.cli.run_app()` entry path is marked deprecated
   by the SDK, although it is the existing implementation and remains the
   code path to test rather than replacing it during this inspection.
2. No VAD prewarm is configured. Startup latency and any resulting worker
   startup deadline impact are unknown.
3. The local text simulation and internal `/patient` simulator are separate
   receptionist test surfaces. They do not consume LiveKit jobs, but should
   not be confused with the production-intended LiveKit worker.

## 6. Proposed Phase 12.5B procedure

This is a plan only. **Do not execute any step below until Phase 12.5B is
explicitly approved.** The plan is for a temporary LiveKit WebRTC room and
one local worker; it is not an inbound telephone test.

| Step | Exact code/API entry point | Required setup | Expected success signal / failure condition | Cleanup |
|---|---|---|---|---|
| 1. Approval and isolation gate | Operator approval; `VoiceAgentConfig.from_env()` | Confirm one worker, one unique test room, an isolated project/test scope, a mock backend (or approved isolated test backend), and explicit authorization for LiveKit room/dispatch writes and AI-provider requests. | Proceed only if all are approved. Stop if current live backend, patient-facing data, real phone destinations, or ambiguous credentials would be used. | No resource exists yet; clear only process-scoped test overrides. |
| 2. Local preflight | `anvaya_voice.cli:main`; `run_livekit_worker()` validations | Keep LiveKit values in ignored `voice_agent/.env`; supply approved Gemini/STT/TTS credentials locally. Use process-scoped `ANVAYA_BACKEND_MODE=mock` and a synthetic test-only E.164 fallback DID. Set explicit `ANVAYA_MODE=livekit` for diagnostics. Never print environment values. | Provider/pipeline validation passes; readiness is non-secret; mock backend is selected. Stop on any missing credential, dependency, invalid test DID, or live backend selection. | Remove test-only process variables on exit; do not edit `.env`. |
| 3. Create isolated room | `livekit.api.LiveKitAPI.room.create_room(CreateRoomRequest(...))` | Unique unguessable test room name, short empty timeout, low participant limit. Requires the `room_create` permission; this permission is not verified. Do not put patient data in room name or metadata. | A room with exactly the chosen name is returned. Fail on authorization/timeout or unexpected pre-existing room. | Record the room name only after this run creates it; delete only that room in the final cleanup block. Never delete an unexpectedly pre-existing room. |
| 4. Start one worker | `.\.venv\Scripts\python.exe -m anvaya_voice.cli --livekit` from `C:\ANVAYA\voice_agent`; nested `livekit_runner.entrypoint` | Process-scoped `LIVEKIT_AGENT_NAME` matching the planned dispatch. The existing LiveKit URL/key/secret remain private. Start exactly one local worker; do not deploy it. | Worker reports successful registration/connection without logging secrets. Fail on SDK auth, startup timeout, or unexpected additional worker. No worker-startup confirmation has been observed yet. | Stop the local worker gracefully; retain bounded logs with no secrets/transcripts. |
| 5. Join controlled participant | `livekit.rtc.Room.connect(...)` in a temporary test client with a room-scoped `AccessToken`/`VideoGrants` | Participant identity is synthetic; grant only room join/publish/subscribe needed for the test. Publish a controlled, non-patient audio sample or test microphone input. Do not use any telephone number. | One test participant joins the isolated room; failure includes auth error, wrong room, or unexpected participant. | Disconnect the participant; revoke/expire its short-lived token. |
| 6. Dispatch the job | `LiveKitAPI.agent_dispatch.create_dispatch(CreateAgentDispatchRequest(agent_name=..., room=...))` | Explicit agent name and room from steps 3–5. Requires room-admin dispatch permission, not verified in Phase 12.4. | One dispatch/job is accepted for the isolated room with the controlled participant already present. Fail if no worker accepts, duplicate jobs appear, or dispatch targets another room. | Record dispatch ID and remove only the dispatch created by this run using `delete_dispatch(dispatch_id, room_name)` during cleanup. |
| 7. Validate call metadata and backend boundary | `resolve_call_telephony_context()`, `validate_inbound_call_metadata()`, `AnvayaToolExecutor.initialize_call()` | Test-only synthetic DID via process override; no caller identity is asserted. Backend mode must remain mock for this test. | Metadata validates and mock call initialization is accepted; no production backend record is written. Fail closed on missing/invalid DID or backend not mock. | Mock backend requires no database cleanup; preserve only bounded non-sensitive evidence. |
| 8. Validate `AgentSession` and providers | `AgentSession(...)`, `AgentSession.start()`, `session.generate_reply()` inside `livekit_runner.entrypoint` | Gemini, selected live STT/TTS, and local Silero model configured. Provider API requests are external and require explicit authorization. | Agent session starts, agent participant/audio is observed, greeting is generated, and controlled input receives a response. Failure includes provider auth/initialization error, no agent audio, or unsafe/unexpected tool call. | Do not record patient data; disconnect participant and close session via worker shutdown. |
| 9. Verify lifecycle and shutdown | ANVAYA `_end_call_on_shutdown`; SDK job-shutdown callback; worker process | Observe callback invocation with a test harness or available trace and worker exit. Backend must be mock unless a separately approved isolated backend is under test. | Session closes and worker exits without hanging; verify the mock call-end path was invoked. Current code logs the mapped reason, measured duration, and accepted/rejected result. Record any cleanup failure. | Stop worker before deleting resources; do not rely on an unobserved callback. |
| 10. Remove temporary resources | `LiveKitAPI.agent_dispatch.delete_dispatch(...)`, `LiveKitAPI.room.delete_room(DeleteRoomRequest(...))`, then filtered `list_rooms(...)` | Same approved credentials; cleanup writes and verification read are explicitly allowed. | Delete calls succeed and filtered room listing returns no matching room. Any cleanup failure is a test failure requiring operator follow-up; do not claim clean completion. | Retry only with explicit authorization; report exact remaining resource IDs without secrets. |

`room_create`, `room_admin`, and cleanup permissions have not been verified.
Phase 12.4 only verified filtered read-only room listing. Before the approved
test, confirm the credential scope permits the required temporary-resource
operations; do not broaden permissions or alter Cloud configuration without
approval.

If a later phase specifically tests the backend database lifecycle, it must
use a dedicated test database and resolve the current `PSTN` channel mismatch
first. Do not use the internal browser simulator as a substitute for SIP or
LiveKit worker validation.

## 7. Explicitly not verified

- No LiveKit worker registration, dispatch, room connection, or agent session.
- No Gemini, Deepgram, Google STT/TTS, Cartesia, or ElevenLabs runtime call.
- No LiveKit room or dispatch write permission.
- No SIP participant metadata or SIP trunk/dispatch rule.
- No inbound PSTN call, Jio call forwarding, telephone transfer, or external
  notification.
- No actual backend call creation/end against a test or production database.
- No duplicate worker race, backend failure cleanup, graceful worker shutdown,
  or callback ordering under runtime conditions.
- No VAD model initialization inside the worker.
- No test room or other LiveKit Cloud resource created.

## 8. Phase 12.5A outcome

- Code changes: **none**.
- Documentation change: this report only.
- Tests: **58 passed, 0 failed, 0 skipped** in the existing voice-agent suite.
- LiveKit Cloud requests in this phase: **none**.
- LiveKit Cloud resources created or changed: **none**.
- Ready for Phase 12.5B now: **No**. First obtain approved live AI-provider
  configuration, enforce a mock/isolated backend boundary, and approve a
  scoped temporary-room/dispatch test with cleanup. SIP and telephony remain
  separate later work.
- Branch and HEAD before/after: unchanged as recorded above.

Stop here pending explicit approval for Phase 12.5B or any external operation.
