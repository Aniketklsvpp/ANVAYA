# ANVAYA Production Readiness Report

> This is an earlier readiness snapshot. For the current configuration,
> implementation, and exact regression results, see
> [MASTER-PRODUCTION-READINESS-REPORT.md](./MASTER-PRODUCTION-READINESS-REPORT.md).

## Final architecture

ANVAYA remains a modular monolith backend with a live-call-first voice design:

```text
Ordinary phone -> hospital PBX/SIP -> LiveKit SIP/rooms -> voice worker
-> deterministic safety/conversation -> FastAPI -> PostgreSQL
-> supervisor dashboard/SSE
```

The telephone/PBX/SIP part is not live.

## Repository snapshot

- Branch: `integration/full-stack`
- Starting HEAD: `be65c735c6885fb93a3864e9abf9bfd115742681`
- Pre-existing working-tree modifications were preserved.
- No commit, push, branch switch, database reset, real notification, or public deployment was performed.

## Implemented changes

- Production/internal `/patient` boundary.
- Lazy internal simulator bundle.
- Explicit simulator opt-in for development.
- Canonical LiveKit voice runtime boundary.
- DID metadata extraction and live-call DID requirements.
- Provider-independent telephony context and transfer outcome model.
- Honest human-escalation wording.
- Mock notification delivery now fails rather than claiming external delivery.
- Phase 2–10 documentation.

## Preserved functionality

- Backend receptionist APIs
- Appointment workflows
- Patient verification
- Deterministic safety
- Journey state machine
- Escalation lifecycle
- SSE dashboard updates
- Existing test suites
- Internal `/patient` component

## Test results

| Check | Exact result |
|---|---|
| Backend pytest | 48 passed, 1 skipped |
| Voice pytest | 52 passed |
| Dashboard Vitest | 16 passed |
| Dashboard build | Passed |
| Patient Playwright | 2 passed |

## Capability matrix

| Capability | Classification |
|---|---|
| Backend receptionist workflows | IMPLEMENTED AND TESTED |
| Internal `/patient` simulator | IMPLEMENTED AND TESTED |
| Production simulator separation | IMPLEMENTED AND TESTED |
| Voice deterministic safety | IMPLEMENTED AND TESTED |
| Voice LiveKit worker | IMPLEMENTED BUT NOT LIVE-CONFIGURED |
| DID resolution | IMPLEMENTED BUT NOT LIVE-CONFIGURED |
| Incoming SIP/PSTN call | REQUIRES EXTERNAL DEPENDENCY |
| Bidirectional live audio | REQUIRES EXTERNAL DEPENDENCY |
| Escalation records/SSE | IMPLEMENTED AND TESTED |
| Actual human telephone transfer | REQUIRES EXTERNAL DEPENDENCY |
| Mock notifications | IMPLEMENTED AND TESTED |
| Live SMS/WhatsApp/email | REQUIRES EXTERNAL DEPENDENCY |
| Supervisor live dashboard | IMPLEMENTED BUT NOT LIVE-CONFIGURED |
| Live HIS/EMR | MOCKED / REQUIRES EXTERNAL DEPENDENCY |
| Public deployment | BLOCKED by hospital authorization |

## Live integrations verified

None. No hospital telephony, external STT/TTS/LLM, notification, HIS, or LiveKit infrastructure credential was available and no live call was made.

## External credentials/dependencies

- LiveKit URL/API key/API secret
- SIP trunk/PBX/DID routing
- Human transfer destinations
- STT credentials
- TTS credentials
- Gemini/provider credentials
- Live backend JWT secret
- Hospital HIS/EMR integration
- WhatsApp/SMS/email provider credentials
- Hospital approval and privacy policy

## Remaining blockers

1. No real SIP/PBX ingress.
2. No human telephone transfer route.
3. No external LLM/STT/TTS.
4. No live notification providers.
5. No live HIS/EMR.
6. No hospital IT/deployment authorization.
7. No live production secret/TLS monitoring setup.

## Final acceptance

ANVAYA is locally implemented and locally tested across backend, voice, and supervisor components. It is not production-ready as an inbound hospital telephone service until the external PBX/SIP, live audio providers, transfer destinations, and hospital authorization are supplied and tested.
