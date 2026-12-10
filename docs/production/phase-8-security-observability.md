# Phase 8 - Security and Observability

## Existing controls

- JWT authentication for voice and supervisor identities
- Role and scope authorization
- Tenant and branch scoping
- OTP verification and verification-token revocation
- Idempotency
- Audit log and SSE event persistence
- Transcript/OTP redaction in escalation summaries
- Loopback-only local receptionist session enforcement
- Structured HTTP and voice-agent logging

## Phase additions

- DID/room metadata is treated as call routing metadata, not patient identity.
- Telephony transfer defaults to disabled.
- Mock notification delivery cannot claim external delivery.
- Production mode blocks the patient simulator.

## Required hardening

- Narrow production CORS origins.
- Replace development JWT secrets.
- Add LiveKit/SIP webhook signatures and replay protection.
- Add telephony and handoff rate limits.
- Define transcript, call recording, and audit retention.
- Add provider-hosted STT/TTS/LLM data processing policy.
- Configure monitoring for LiveKit, SIP, database, STT, TTS, LLM, handoff, and notification failures.
- Complete hospital privacy/legal review of applicable Indian obligations.

No unsupported compliance claim is made.

## Status

- Existing security: **IMPLEMENTED AND TESTED LOCALLY**
- Production secret/webhook hardening: **REQUIRES DEPLOYMENT CONFIGURATION**
