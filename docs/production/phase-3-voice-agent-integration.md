# Phase 3 - Voice Agent Stabilization and Backend Integration

## Production voice architecture

The canonical production voice architecture is:

```text
LiveKit room / future SIP participant
  -> LiveKit Agents worker
  -> existing deterministic conversation and safety logic
  -> existing AnvayaToolExecutor
  -> existing OpenAPIBackendAdapter
  -> FastAPI backend
  -> PostgreSQL
```

The local text and browser receptionist paths remain test/simulator tools. They do not replace the LiveKit worker for telephone calls.

## Changes

- The LiveKit worker remains the only production voice runtime.
- SIP/PSTN metadata is normalized in `anvaya_voice/telephony.py`.
- LiveKit call startup now requires a real dialed DID or explicitly configured fallback DID.
- A missing DID blocks call initialization rather than silently using a hard-coded demo number.
- Human escalation language no longer claims that a human transfer occurred. It records assistance requests and waits for configured telephony routing.
- Added environment placeholders for reception and emergency transfer destinations.
- Transfer enablement remains false by default.

## Backend integration

The existing `OpenAPIBackendAdapter` remains the live backend boundary and includes:

- Hospital/DID resolution
- Call start/end
- Patient lookup and verification
- Registration
- Department and doctor discovery
- Availability and confirmed actions
- Escalation creation
- Idempotency and verification guards

No backend business logic was duplicated into the voice package.

## Safety

Preserved and reused:

- Deterministic safety evaluation
- Explicit human-request detection
- Verification gates for PHI
- Confirmation gates for consequential actions
- Barge-in and silence handling
- Journey and audit updates

## External configuration

Live voice mode still requires explicit credentials and infrastructure:

- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
- `GEMINI_API_KEY`
- One live STT provider
- One live TTS provider
- Live backend URL and service JWT secret
- Hospital DID and branch configuration

No credential was added or read from existing `.env` files.

## Status

- Voice package: **IMPLEMENTED AND LOCALLY TESTED**
- LiveKit worker: **IMPLEMENTED BUT NOT LIVE-CONFIGURED**
- External provider speech/LLM: **REQUIRES EXTERNAL DEPENDENCY**
- Real telephone ingress: **NOT IMPLEMENTED until Phase 4**
