# Phase 12.2 - LiveKit Cloud Integration Preparation

## 1. Current architecture

ANVAYA continues to use one production voice path:

```text
Inbound telephony endpoint
  -> provider/PBX forwarding or SIP trunk
  -> LiveKit SIP ingress
  -> LiveKit room and participant
  -> ANVAYA LiveKit worker
  -> STT
  -> deterministic safety/conversation
  -> FastAPI backend tools
  -> PostgreSQL
  -> TTS
  -> caller
```

The browser receptionist remains an internal simulator and is not a competing production voice pipeline.

## 2. Repository baseline

- Branch: `integration/full-stack`
- HEAD: `be65c735c6885fb93a3864e9abf9bfd115742681`
- Existing modified/untracked work was preserved.
- No real `.env` file was modified.
- No LiveKit Cloud account or project was created.
- No SIP trunk or dispatch rule was activated.
- No Jio or provider configuration was changed.
- No call or notification was initiated.

## 3. Prepared configuration contract

Existing variables:

| Variable | Purpose | Status |
|---|---|---|
| `LIVEKIT_URL` | LiveKit WebSocket/server URL | Existing |
| `LIVEKIT_API_KEY` | LiveKit API key | Existing |
| `LIVEKIT_API_SECRET` | LiveKit API secret | Existing |
| `ANVAYA_FALLBACK_DID_NUMBER` | Fallback DID only; not a fake live DID | Existing |
| `ANVAYA_TELEPHONY_TRANSFER_ENABLED` | Transfer enablement default | Existing |
| `ANVAYA_RECEPTION_TRANSFER_DESTINATION` | Reception transfer destination | Existing |
| `ANVAYA_EMERGENCY_TRANSFER_DESTINATION` | Emergency transfer destination | Existing |

Variables added to environment examples:

| Variable | Purpose |
|---|---|
| `LIVEKIT_SIP_TRUNK_ID` | LiveKit SIP trunk resource identifier |
| `LIVEKIT_SIP_DISPATCH_RULE_ID` | LiveKit inbound SIP dispatch rule identifier |

The IDs are routing identifiers, not credentials. Real values remain external configuration.

Both `.env.example` files remain secret-free placeholders.

## 4. LiveKit participant handling

The LiveKit entrypoint now:

- Resolves room/participant metadata for DID, caller, and participant identity.
- Checks DID and caller/called-number metadata before starting the voice session.
- Rejects missing or invalid metadata and disconnects safely.
- Disconnects when backend call-session initialization fails.
- Registers call cleanup through the shutdown callback.
- Uses the room name as the external call SID.
- Uses idempotency and backend duplicate external-SID checks.

Caller ID remains unverified telephony metadata. It is never a patient identity or verification result.

### Metadata fields

The adapter checks provider-neutral and likely SIP-specific names, including room/participant metadata and attributes:

- Dialed/DID: `dialed_number`, `dialedNumber`, `did_number`, `sip_to`, `sip.toAddress`
- Caller: `caller_number`, `callerNumber`, `caller_id`, `sip_from`, `sip.fromAddress`
- Participant: `participant_identity`, `participantIdentity`, `identity`

Actual LiveKit SIP participant field names must be confirmed in a live test and added only from provider evidence.

## 5. Operational diagnostics

Startup diagnostics return booleans and missing dependency names only:

- LiveKit configured
- SIP trunk configured
- SIP dispatch configured
- STT configured
- TTS configured
- LLM configured
- Transfer enabled
- Reception destination configured
- Emergency destination configured
- Missing external dependencies

Secret values are never included in the report or startup log.

## 6. Local test evidence

Tests cover:

- Missing SIP trunk and dispatch configuration
- Readiness-report secret redaction
- Invalid DID and caller metadata
- Missing tenant/DID routing metadata
- Duplicate external call SID context
- Transfer disabled
- Missing transfer destination
- Environment parsing of SIP IDs

The existing backend suite verifies call SID duplication/idempotency and call lifecycle behavior. The existing voice suite verifies disconnect/outage behavior and live backend call start/end.

No provider or external endpoint is contacted by these tests.

## 7. Jio forwarding dependency

The available Jio mobile number is not a SIP endpoint. It can participate only through a telephony provider or forwarding configuration that is explicitly confirmed to support:

- Forwarding the Jio number or routing a test DID.
- An outbound route to LiveKit SIP ingress or a provider SIP trunk.
- Preserved or normalized called-number/DID metadata.
- Caller-ID preservation or a clearly marked unknown caller state.
- No patient data or real patient calls until a controlled test is approved.

Jio forwarding compatibility is currently unknown and must not be assumed.

## 8. Required LiveKit Cloud setup

Before activation:

1. Create or authorize a LiveKit Cloud project.
2. Configure a LiveKit SIP inbound trunk.
3. Configure an inbound dispatch rule.
4. Map the test DID/routing identifier to the ANVAYA room prefix.
5. Configure LiveKit API URL/key/secret as protected environment variables.
6. Configure SIP/STT/TTS/LLM/backend credentials.
7. Configure worker deployment and network reachability.
8. Keep transfer disabled until provider and destination are tested.

## 9. Required telephony provider integration

The provider must provide or confirm:

- PSTN/DID/SIP forwarding route.
- Inbound SIP host/port/transport.
- Authentication method.
- Supported codecs.
- Caller-ID format.
- Called-number/DID metadata.
- Dispatch compatibility.
- Webhook/lifecycle events.
- Transfer support and confirmation events.
- Pricing and free-trial limits.

No provider is selected or active in this repository.

## 10. Security considerations

- SIP trunk credentials must remain in environment variables or a secret manager.
- Dispatch and room metadata must not contain secrets.
- Caller ID is unverified routing metadata.
- Missing DID or tenant mapping must stop call initialization.
- Backend call initialization failure disconnects the LiveKit participant.
- Transfer state remains provider-independent and disabled.
- Escalation records do not imply a telephone transfer.
- Real call recording requires consent and a retention policy.

## 11. Remaining blockers

- LiveKit Cloud project absent.
- SIP trunk ID absent.
- SIP dispatch rule ID absent.
- Jio forwarding compatibility unknown.
- Telephony provider not selected.
- PSTN/SIP forwarding route absent.
- Live participant metadata names not provider-confirmed.
- STT/TTS/LLM live credentials absent.
- Live tenant/DID mapping absent.
- Human transfer destinations absent.
- Provider pricing and limits unknown.

## 12. Completion status

Local configuration and code boundaries are prepared. LiveKit Cloud, SIP, Jio forwarding, real calls, and real transfers remain unconfigured and unverified.
