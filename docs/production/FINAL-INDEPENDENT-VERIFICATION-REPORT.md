# ANVAYA Final Independent Verification Report

> This is an earlier verification snapshot. Current implementation and test
> evidence are summarized in
> [MASTER-PRODUCTION-READINESS-REPORT.md](./MASTER-PRODUCTION-READINESS-REPORT.md).

## 1. Executive summary

Independent verification found that local backend, voice, and supervisor functionality is substantial, but ANVAYA is not yet connected to a real hospital telephone system.

Two demonstrable defects were fixed during this audit:

1. The LiveKit `VoiceSession.start()` path still used a hard-coded demo DID for live resolution.
2. Production Vite builds still emitted a patient-simulator JavaScript chunk.

The DID path now requires resolved metadata or an explicitly configured fallback DID. The production Vite build now has a build-time virtual boundary that emits no patient-simulator chunk.

No real telephone call, telephone transfer, patient notification, PBX change, database reset, commit, push, or credential change was performed.

## 2. Git baseline

- Branch: `integration/full-stack`
- HEAD: `be65c735c6885fb93a3864e9abf9bfd115742681`
- Initial working tree contained many modified and untracked files.
- All existing work was preserved.
- Final `git diff --check` completed with exit code 0. Existing LF/CRLF warnings remain, and the only EOF whitespace findings reported against voice tests were removed.

## 3. Verified architecture

The canonical call path is intended to be:

```text
Hospital telephone number
  -> hospital PBX/SIP trunk
  -> LiveKit SIP participant/room
  -> LiveKit worker
  -> deterministic safety/conversation and tool executor
  -> FastAPI OpenAPI backend
  -> PostgreSQL
  -> Supervisor Dashboard/SSE
```

The browser `/patient` implementation is separate and is not this call path.

The repository has two voice surfaces:

- `voice_agent/`: production voice/runtime package for local text and LiveKit.
- `backend/app/receptionist/`: internal loopback-only browser receptionist API and simulator support.

They are not separate production telephone pipelines; the telephone worker uses `voice_agent/`, while the browser API uses the backend receptionist module for local development/testing.

## 4. Production versus development boundaries

### Verified

- `src/main.tsx` routes `/patient` only when `isInternalSimulatorEnabled()` is true.
- Production mode always disables the internal simulator.
- `/patient` and `/patient/*` use the same guard.
- The supervisor header hides the patient-simulator link in production mode.
- Vite now replaces the virtual simulator loader with a production error module during `vite build`.
- Generated production assets contain no `PatientReceptionist` chunk.
- An exact source-string scan found conditional `/patient` and `Patient Receptionist` text in the supervisor bundle, but browser runtime verification found no patient-simulator navigation or UI.
- The production bundle contains no `PatientReceptionist` identifier and no `PatientReceptionist` chunk.
- Playwright/browser preview `/patient` rendered the supervisor shell, with:
  - `hasPatientSimulator=false`
  - `hasSupervisor=true`

### Internal development

- Development mode enables `/patient` unless explicitly set to `false`.
- `.env.example` documents `VITE_ANVAYA_ENABLE_PATIENT_SIMULATOR=true`.
- Existing patient Playwright tests remain.

Classification: **VERIFIED**.

## 5. Voice pipeline verification

### LiveKit

Verified source and tests:

- LiveKit configuration validates required URL/API credentials.
- LiveKit mode rejects mock STT/TTS.
- Gemini configuration is required for live LiveKit mode.
- Missing LiveKit SDK dependencies produce a clear `ConfigurationError`.
- LiveKit cleanup attempts call completion.
- Caller/DID metadata is normalized through `telephony.py`.
- Live call initialization requires an actual dialed DID or explicitly configured fallback DID.
- OpenAPI live adapter remains the backend boundary.

Unverified:

- LiveKit SDK deployment and LiveKit room dispatch.
- SIP participant metadata names supplied by a real provider.
- Real bidirectional audio.
- Real STT/TTS/LLM provider latency and fallback.

Classification: **PARTIALLY VERIFIED**.

### Browser receptionist

The browser receptionist uses loopback-only session enforcement and remains suitable for local testing. It is not a patient-facing production application.

Classification: **VERIFIED**.

## 6. Telephony and human handoff

### Escalation states

The repository distinguishes:

- Escalation record: persisted and visible in supervisor/SSE.
- Transfer requested: provider-independent adapter state.
- Transfer connected/failed: transfer adapter outcomes.

There is no provider implementation that changes a requested state into an initiated or confirmed state. Therefore no code can honestly claim provider confirmation.

### Transfer safety

- Transfer defaults disabled.
- Reception and emergency destinations are environment-configurable.
- Missing destination returns `NOT_CONFIGURED`.
- No provider transfer call is executed.
- Human/escalation speech no longer claims an actual transfer occurred.

Classification:

- Escalation implementation: **VERIFIED**
- Transfer adapter safety: **VERIFIED**
- Real PSTN/SIP transfer: **BLOCKED BY EXTERNAL DEPENDENCY**

## 7. Notification verification

Verified:

- Mock provider returns failure and "no external notification gateway is configured."
- Mock notification status is `FAILED`, not `SENT`.
- Consent is checked before notification dispatch.
- Retry attempts are persisted.
- Provider status distinguishes failed and successful provider calls.
- Browser receptionist notification explicitly uses `_NoExternalDeliveryProvider`.
- Live SMS/WhatsApp/email providers are not implemented.

Classification: **VERIFIED for truthfulness in mock/local mode**.

## 8. Supervisor Dashboard verification

Verified source:

- Live snapshot API calls for overview/calls/escalations/audit.
- SSE tenant/branch-scoped event stream.
- Backend dashboard metrics use persisted call, escalation, journey, and appointment records.
- Demo mode is explicitly identified.
- Dashboard unit tests and lint pass.
- Call and escalation operations have live adapters and backend APIs.

Not verified:

- Live hospital deployment.
- Live inbound-call data.
- Live notification delivery status.
- Live transfer status.

Classification: **PARTIALLY VERIFIED**.

## 9. Security findings

### Verified controls

- JWT auth and role/scope checks.
- Tenant and branch scoping.
- Caller ID is metadata, not identity.
- OTP verification and verification-token revocation.
- Idempotency.
- Structured JSON logging with credential/OTP redaction patterns.
- Loopback-only browser receptionist sessions.
- Escalation transcript and OTP-like value minimization.

### Remaining local findings

- `APP_ENV=development` and a development JWT default still exist as defaults.
- Default CORS is local-only but production must replace the configuration.
- No telephony webhook verification implementation exists.
- No telephony or handoff rate limiter was verified.
- No call-recording consent implementation was verified.
- Data-retention and provider-hosted STT/LLM privacy policies remain hospital decisions.
- CORS, JWT, and external provider secrets must be deployment configured.

No secret was exposed or read from real `.env` files.

Classification: **PARTIALLY VERIFIED**.

## 10. Exact test commands and results

### Git

```text
git branch --show-current
```

Result: `integration/full-stack`

```text
git rev-parse HEAD
```

Result: `be65c735c6885fb93a3864e9abf9bfd115742681`

```text
git diff --check
```

Result: exit 0; only existing LF/CRLF warnings.

### Backend

```text
cd C:\ANVAYA\backend
C:\Users\Asus\AppData\Local\Programs\Python\Python312\python.exe -m pytest -q
```

Result: `48 passed, 1 skipped`.

### Voice

```text
cd C:\ANVAYA\voice_agent
python -m pytest -q
```

Result: `52 passed`.

### Dashboard unit tests

```text
cd C:\ANVAYA\apps\supervisor-dashboard
npm test
```

Result: `4 test files passed, 16 tests passed`.

### Dashboard lint

```text
npm run lint
```

Result: passed.

### Dashboard production build

```text
npm run build
```

Result: passed with:

- 48 modules transformed
- no `PatientReceptionist` chunk emitted
- generated bundle `dist/assets/index-D9NJxXRq.js`

### Dashboard production preview

`/patient` browser runtime result:

- URL remained `/patient`
- Supervisor text present
- Patient simulator text absent
- No simulator navigation in generated source

### Playwright

```text
npm run test:e2e -- --grep "patient can request availability|patient can switch language"
```

Result: `2 passed`.

### Alembic

```text
python -m alembic heads
python -m alembic history
```

Result:

- Head: `0002_realtime_events`
- History: `0001_initial_schema -> 0002_realtime_events`
- Read-only check completed; no database reset or migration applied.

## 11. Remaining blockers

1. Hospital PBX/SIP trunk route is not configured.
2. LiveKit SIP dispatch, participant metadata, and audio lifecycle are not live-verified.
3. Hospital DID-to-tenant mapping is not externally confirmed.
4. STT, TTS, and LLM provider credentials are unavailable.
5. Reception/emergency human transfer destinations are not configured.
6. No provider confirmation state exists for real SIP transfers.
7. SMS/WhatsApp/email gateways are unavailable.
8. Live HIS/EMR appointment source is unavailable.
9. Public deployment, TLS, monitoring, retention, and hospital authorization are incomplete.

## 12. Prioritized next steps

1. Supply one controlled LiveKit SIP test endpoint and dispatch rule.
2. Confirm exact SIP participant metadata fields for DID and caller ID.
3. Configure a test DID and hospital/branch mapping.
4. Configure mock-safe human transfer destinations only for an isolated test PBX.
5. Add provider webhook signature/replay verification.
6. Implement actual transfer initiation and receive provider-initiated/confirmed/failed events.
7. Configure test STT/TTS/LLM providers with valid credentials.
8. Complete isolated end-to-end incoming-call test.
9. Add SMS/WhatsApp adapter only after consent/template/provider approval.
10. Run hospital-IT deployment review and public pilot approval.
