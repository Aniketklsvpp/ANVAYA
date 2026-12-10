# Phase 5 - Human Handoff and Failsafe Architecture

## Separation of concerns

There are two distinct states:

1. **Escalation record**: persisted by FastAPI, visible in SSE and the supervisor dashboard.
2. **Telephone transfer**: a LiveKit/SIP/PBX action that requires configured routing and provider support.

Creating an escalation is not a telephone transfer.

## Implemented

- Deterministic emergency and human-request detection.
- Persisted escalation lifecycle: OPEN, CLAIMED, RESOLVED, CLOSED.
- Journey transition to ESCALATION.
- Audit event and SSE publication.
- Redaction of transcript excerpts and OTP-like values.
- Provider-independent transfer outcome model:
  - NOT_CONFIGURED
  - REQUESTED
  - CONNECTED
  - FAILED
- Telephony transfer is disabled by default.
- Voice replies no longer claim a human transfer occurred.

## Failure behavior

The existing voice tests cover backend/LLM/STT/TTS/safety outage behavior and verify that emergency safety escalates rather than completing a consequential booking. The system preserves escalation in the backend where available.

If backend escalation is unavailable, it must preserve the local session and supervisor notification; a universal retry/policy is not inferred.

## External requirements

- Reception destination
- Emergency destination
- Designated staff destination
- Fallback destination and approved policy
- LiveKit/SIP transfer implementation
- Transfer success/failure events
- Hospital authorization

## Status

- Escalation and supervisor handoff: **IMPLEMENTED AND TESTED LOCALLY**
- Actual telephone transfer: **REQUIRES EXTERNAL DEPENDENCY**
- Transfer failure fallback: **PARTIAL / BLOCKED by PBX-provider details**
