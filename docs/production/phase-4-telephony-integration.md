# Phase 4 - SIP/PBX and Incoming Telephony

## Status

**NOT LIVE-CONFIGURED / REQUIRES EXTERNAL DEPENDENCY**

No hospital PBX, SIP trunk, LiveKit SIP dispatch rule, DID, or provider credential was available. No live incoming PSTN call was made or claimed.

## Existing components reused

- LiveKit Agents worker
- LiveKit room name as external call SID
- `InboundNumber` DID resolution in FastAPI
- `POST /calls` call-session creation
- Call channel `PSTN`
- Caller/dialed number fields
- Live backend OpenAPI adapter

## Implemented local adapter

`voice_agent/anvaya_voice/telephony.py` now provides:

- Provider-independent SIP/telephony call context
- Room metadata extraction for dialed/caller/participant values
- DID fallback configuration
- Startup SIP configuration validation
- Provider-independent transfer outcome states

The LiveKit entrypoint extracts DID/caller metadata, rejects live initialization without a DID, and initializes the existing backend call lifecycle.

LiveKit is a room/audio platform. It is not itself proof of SIP/PSTN ingress.

## Required hospital/provider configuration

1. Existing hospital DID and routing ownership.
2. Hospital PBX model and SIP capabilities.
3. SIP trunk/provider credentials.
4. LiveKit SIP endpoint/trunk and inbound dispatch rule.
5. DID-to-hospital/branch mapping.
6. Firewall and TLS/network approval.
7. Caller-ID and participant metadata field names.
8. Reception and emergency transfer destinations.

No paid number, trunk, or cloud resource was created.

## Not implemented

- Real SIP answer/bridge/redirect
- SIP participant dispatch
- Webhook signature verification
- PSTN transfer execution
- Live network failure test

## Configuration checklist

```env
LIVEKIT_URL=
LIVEKIT_API_KEY=
LIVEKIT_API_SECRET=
ANVAYA_FALLBACK_DID_NUMBER=
ANVAYA_RECEPTION_TRANSFER_DESTINATION=
ANVAYA_EMERGENCY_TRANSFER_DESTINATION=
ANVAYA_TELEPHONY_TRANSFER_ENABLED=false
```
