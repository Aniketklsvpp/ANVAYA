# Phase 1 - Architecture and Repository Audit

## Repository protection snapshot

- Branch: `integration/full-stack`
- HEAD: `be65c735c6885fb93a3864e9abf9bfd115742681`
- The repository began this run with substantial pre-existing modifications and untracked files, concentrated in the backend, voice agent, supervisor dashboard, contracts, reports, and documentation.
- No existing modification or untracked file was discarded or reset.
- No database, migration, seed, commit, push, or production configuration was changed during this audit.
- Real `.env` files were not read or copied. Only `.env.example` and code defaults were inspected.

## 1. Current architecture

ANVAYA is a FastAPI modular monolith with PostgreSQL persistence and an isolated React/Vite supervisor dashboard. The voice-agent package can run in local text/mock mode or as a LiveKit Agents worker.

Primary components:

- FastAPI backend: `backend/app`
- PostgreSQL and Alembic migrations: `docker-compose.yml`, `backend/alembic`
- OpenAPI contract: `contracts/openapi.yaml`
- Receptionist APIs and local browser-simulator implementation: `backend/app/api/v1/receptionist.py`
- Voice agent: `voice_agent/anvaya_voice`
- LiveKit worker entry point: `voice_agent/anvaya_voice/livekit_runner.py`
- Supervisor dashboard: `apps/supervisor-dashboard`
- Deterministic safety and journey orchestration: `backend/app/safety`, `backend/app/journey`, `backend/app/escalations`
- SSE dashboard events: `backend/app/dashboard`

## 2. Existing working capabilities

Evidence-backed local capabilities:

- Backend API with isolated test database, authentication, tenant scoping, call sessions, patient workflows, appointments, journeys, safety, escalations, notifications, and SSE.
- Backend suite: 48 passed, 1 skipped.
- Voice-agent suite: 48 passed.
- Supervisor dashboard unit suite: 12 passed across 3 files.
- Supervisor dashboard production build passed with TypeScript checking and Vite.
- Local `/patient` browser receptionist implementation is present and tested.
- Deterministic safety, human-request detection, structured escalation records, and explicit appointment confirmation logic exist.
- Hospital/DID resolution is implemented through the `InboundNumber` model and `/hospitals/resolve`.
- LiveKit room worker code exists and can initialize a call, build tools, run STT/TTS/LLM, and end the call.
- Mock notification/provider adapters exist.

## 3. Mocked capabilities

- Dashboard defaults to demo mock data unless explicitly configured for live mode.
- Voice-agent defaults to mock backend and mock STT/TTS.
- Hospital HIS availability and appointment data can use `mock_his`.
- Notifications default to mock provider mode.
- The LiveKit worker is not live-verified.
- Telephony caller metadata and DID routing are represented in code, but no provider call was made.

## 4. Incomplete capabilities

- No LiveKit SIP trunk, dispatch rule, or inbound SIP participant implementation is present.
- No telephony webhook or provider event verification is implemented.
- No actual PSTN call-answer, bidirectional audio, SIP participant lifecycle, or call transfer implementation is verified.
- Human handoff currently creates a persisted escalation and can notify supervisors, but no telephony destination or provider-specific transfer API is configured.
- Silence transfer phrases do not prove an actual telephone transfer occurred.
- The dashboard exposes live configuration fallback behavior that may be difficult to distinguish from mocked data if configuration is incomplete.
- Local STT/TTS provider packages are optional and require host-specific setup.
- External notification delivery requires provider credentials and approved templates.

## 5. External dependencies

- PostgreSQL 16
- LiveKit Cloud or self-hosted LiveKit server
- LiveKit SIP trunk/provider integration
- Hospital PBX routing and an existing DID
- Gemini or another configured LiveKit LLM
- STT provider such as Deepgram or Google
- TTS provider such as Cartesia, ElevenLabs, or Google
- Local Ollama/Qwen for the browser receptionist
- faster-whisper and TTS dependencies for local browser speech
- Hospital HIS/EMR or approved appointment source
- Optional WhatsApp/SMS/email provider
- Hospital-approved human destinations and emergency fallback policy

## 6. Security concerns

Positive controls found:

- JWT service authentication and role/scope checks.
- Tenant headers and tenant-scoped database operations.
- Caller ID is not treated as identity verification.
- OTP verification and verification-token gates.
- Idempotency support for calls and consequential operations.
- Audit and structured redaction logic.
- Secrets are loaded from environment variables.

Remaining requirements:

- Add authenticated and replay-resistant LiveKit/SIP webhook handling where applicable.
- Add rate limiting for telephony ingress and human-handoff triggers.
- Configure production CORS narrowly.
- Replace development JWT defaults before deployment.
- Confirm transcript and recording retention policies.
- Add explicit call recording consent controls before recording is enabled.
- Complete security and privacy review of provider-hosted STT/TTS/LLM traffic.

## 7. Data flow

Call implementation intended by the repository:

1. LiveKit room/SIP participant creates a room.
2. LiveKit worker initializes a backend call using `external_call_sid`.
3. Backend resolves tenant context and creates a call session and journey.
4. Voice turn passes deterministic safety evaluation and conversation logic.
5. Mutating actions call FastAPI through the generated OpenAPI adapter.
6. Backend performs verification, discovery, idempotency, booking, and journey updates.
7. Backend publishes audit and SSE events.
8. Supervisor dashboard consumes live snapshot/SSE data.
9. Human requests create escalation records.

The actual external ingress from an ordinary phone to step 1 is not implemented or verified.

## 8. Telephony readiness

Status: **NOT LIVE-CONFIGURED**.

Existing:

- DID resolution model and service.
- Call-session external SID field.
- LiveKit Agents worker.
- LiveKit room-name mapping to call SID.
- Call lifecycle backend calls.

Missing or unverified:

- SIP trunk configuration.
- LiveKit dispatch rule for inbound SIP.
- Public or hospital-network audio endpoint.
- SIP participant metadata extraction.
- Telephony provider authentication/webhook validation.
- Call transfer and SIP redirect/bridge.
- Duplicate telephony event protection beyond backend call SID idempotency.
- Real network and failure testing.

A real incoming hospital telephone call cannot be confirmed as reaching ANVAYA from this repository audit.

## 9. Voice-agent readiness

Status: **IMPLEMENTED AND TESTED LOCALLY** / **NOT LIVE-CONFIGURED**.

Existing:

- English, Hindi, Kannada, Hinglish, and Kanglish detection logic.
- Mid-call language switching.
- Deterministic safety and human-request handling.
- Backend tool executor with verification and confirmation guards.
- Session, silence, barge-in, outage, and recovery tests.
- Mock and live backend adapters.

Unverified:

- Paid or external STT/TTS/LLM services.
- LiveKit audio-room behavior.
- Real telephony audio quality.
- Mid-call switching in a real provider pipeline.
- STT/TTS fallback behavior in the LiveKit worker.

## 10. Backend integration readiness

Status: **IMPLEMENTED AND LOCALLY TESTED**.

The backend suite validates call lifecycle, tenant isolation, patient verification, appointments, concurrency, safety, escalations, SSE parity, and receptionist APIs using isolated SQLite test databases. PostgreSQL 16 is defined by Docker Compose, but no live PostgreSQL migration or external integration was run during this audit.

## 11. Human handoff readiness

Status: **PARTIAL**.

Implemented:

- Human-request detection.
- Structured escalation creation.
- Journey transition to escalation.
- Audit and SSE notification.
- Handoff summary minimization/redaction.
- Supervisor escalation resolution.

Not implemented:

- Configurable reception, emergency, and designated staff SIP destinations.
- Telephony transfer initiation.
- Transfer success/failure confirmation.
- Fallback transfer destination.
- Link from escalation state to actual LiveKit/SIP participant state.
- Failure notification for unavailable telephony routing.

## 12. Deployment readiness

Status: **NOT DEPLOYMENT-READY**.

Docker Compose currently starts only PostgreSQL. It does not define backend, dashboard, voice agent, or LiveKit services. There is no production deployment manifest, TLS setup, reverse proxy, monitoring stack, or SIP ingress definition.

## 13. Critical blockers

1. Real hospital PBX/SIP routing, SIP trunk, or LiveKit SIP configuration is unavailable.
2. Live telephony credentials and DID routing are unavailable.
3. Human transfer destinations are not configured.
4. Live STT/TTS/LLM provider credentials are unavailable.
5. Live notification credentials are unavailable.
6. Real HIS/EMR availability and booking integration is mock-only.
7. `/patient` is present in the same Vite entry point and is not environment-blocked from production builds.
8. Local build success does not prove hospital-network, PSTN, or LiveKit connectivity.

## 14. Implementation sequence

1. Enforce `/patient` as development/internal-only and preserve tests.
2. Add provider-independent telephony/call lifecycle and transfer interfaces.
3. Add one smallest LiveKit SIP adapter and configuration validation.
4. Wire SIP participant metadata to DID resolution and call-session creation.
5. Implement transfer orchestration with exact success/failure state.
6. Stabilize failure fallback and supervisor notification behavior.
7. Add notification provider state tracking and retries.
8. Add production observability and privacy controls.
9. Add isolated end-to-end integration coverage.
10. Prepare deployment and hospital onboarding runbooks.
11. Conduct external, hospital-authorized acceptance testing.

## Test evidence from this audit

- Backend: `48 passed, 1 skipped`
- Voice agent: `48 passed`
- Supervisor dashboard unit tests: `12 passed`
- Supervisor dashboard build: passed
- Existing working-tree changes were preserved.
- Dependency restoration used project manifests only:
  - Backend: `.[dev,local-speech]`
  - Voice: `.[dev]`

## Required external authorization

No paid service, telephone number, PBX change, real patient data, public deployment, or live notification was authorized or configured. Each remains a separate approval and hospital-infrastructure task.
