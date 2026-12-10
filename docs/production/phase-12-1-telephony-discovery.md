# Phase 12.1 - Inbound Telephony Endpoint Discovery and Integration Readiness

## Executive summary

No real endpoint technical information was available in the repository or supplied in this phase. The available inbound test number or SIP endpoint is therefore **UNKNOWN**, not assumed to be PSTN, DID, SIP URI, SIP trunk, or PBX extension.

The repository has a LiveKit worker foundation and a backend call-session pipeline, but it does not have LiveKit SIP ingress, a SIP dispatch rule, a trunk, an inbound webhook, or provider routing configuration. A working LiveKit room worker is therefore not evidence that ordinary telephone calls can reach ANVAYA.

No external account was created, no provider was contacted, no call was made, and no credential or routing setting was changed.

## 1. Repository baseline

- Branch: `integration/full-stack`
- HEAD: `be65c735c6885fb93a3864e9abf9bfd115742681`
- Existing modified and untracked work was preserved.
- `docs/production/FINAL-INDEPENDENT-VERIFICATION-REPORT.md` was reviewed.
- `ANVAYA_PRD_TRD_v1.1.md` was not found in the repository snapshot.

## 2. Available endpoint information

The following statement is the only endpoint fact supplied:

> An inbound test number or SIP endpoint is available.

No provider, host, port, transport, codec, authentication, routing, caller-ID format, DID metadata, or forwarding support was supplied.

Classification:

| Discovery item | Status |
|---|---|
| Endpoint provider | UNKNOWN |
| PSTN telephone number | UNKNOWN |
| DID | UNKNOWN |
| SIP URI | UNKNOWN |
| SIP trunk | UNKNOWN |
| PBX extension | UNKNOWN |
| SIP server/host | UNKNOWN |
| Transport UDP/TCP/TLS | UNKNOWN |
| SIP port | UNKNOWN |
| Authentication | UNKNOWN |
| Inbound routing | UNKNOWN |
| Codecs | UNKNOWN |
| Caller-ID format | UNKNOWN |
| Called-number/DID metadata | UNKNOWN |
| Inbound SIP support | UNKNOWN |
| LiveKit forwarding support | UNKNOWN |
| Provider-managed gateway requirement | UNKNOWN |

No secret-bearing configuration was requested or read.

## 3. Required endpoint discovery checklist

The following must be obtained before integration configuration:

1. Provider and account/tenant name.
2. Exact endpoint form: PSTN number, DID, SIP URI, SIP trunk, or PBX extension.
3. Public or private SIP host.
4. SIP port and transport.
5. Authentication: IP ACL, digest credentials, API credentials, or mutual TLS.
6. Registration mode versus static IP ACL.
7. Inbound route or forwarding behavior.
8. Whether it can forward to an external SIP URI or LiveKit SIP endpoint.
9. Supported codecs.
10. Caller-ID format and whether CLI/ANI is preserved.
11. Called-number/DID format or SIP `To`/`P-Asserted-Identity` metadata.
12. Dispatch/routing policy for unknown or malformed metadata.
13. Webhook or lifecycle event support.
14. Transfer/redirect/bridge support.
15. DTMF support.
16. Free-trial limits, minutes, concurrent channels, SIP usage, or account pricing.

The provider should supply non-secret setup details. Passwords, private keys, API secrets, SIP registration passwords, and full secret-bearing config exports must remain outside chat.

## 4. Existing ANVAYA LiveKit readiness

### Verified

- `voice_agent/anvaya_voice/livekit_runner.py` contains a LiveKit Agents worker entrypoint.
- LiveKit credentials, Gemini credentials, STT, TTS, and live backend mode are environment-configured.
- The worker creates a backend call session using `external_call_sid`.
- The room name is used as the external call SID.
- DID/caller metadata is normalized by `telephony.py`.
- Missing DID metadata blocks live call initialization.
- Caller number is sent as unverified telephony metadata.
- Call completion/cleanup attempts `end_call`.
- The worker uses deterministic tool handlers and the existing OpenAPI backend adapter.
- STT/LLM/TTS provider boundaries exist.
- Telephony transfer remains disabled by default.

### Partially verified

- LiveKit room dispatch and audio lifecycle.
- DID/caller metadata extraction from actual participant attributes.
- LiveKit worker startup with real credentials.
- Backend call creation from an actual SIP participant.
- Silero VAD, barge-in, STT, LLM, and TTS in a real room.

### Not verified

- LiveKit SIP inbound dispatch.
- SIP participant lifecycle events.
- Real SIP answer and audio publication.
- SIP transfer or redirect.
- PBX/provider authentication.
- Real webhook or replay protection.
- Real incoming PSTN call.

Classification: **PARTIALLY VERIFIED**.

## 5. Existing telephony metadata handling

The provider-independent `resolve_call_telephony_context()` function checks room fields for:

- Dialed number: `dialed_number`, `dialedNumber`, `did_number`, `sip_to`
- Caller number: `caller_number`, `callerNumber`, `caller_id`, `sip_from`
- Participant identity: `participant_identity`, `participantIdentity`

It supports an explicitly configured fallback DID. However, real LiveKit SIP participant attributes and provider metadata field names are not yet verified.

The backend stores caller and dialed numbers on `CallSession` and keeps `is_patient_verified=false` at call start. Caller ID is never accepted as patient identity verification.

Duplicate call SID protection exists through `external_call_sid` plus idempotency in `POST /calls`.

## 6. Existing call lifecycle

Intended local implementation:

1. LiveKit receives an inbound participant/room.
2. The worker extracts external call SID, caller number, DID, and participant identity.
3. The worker resolves the hospital/branch from the DID.
4. FastAPI creates a call session and journey.
5. STT converts caller audio.
6. Deterministic safety and conversation logic run before routine tools.
7. Backend tools perform identity, discovery, booking, and journey operations.
8. TTS answers the caller.
9. Escalation creates a supervisor-visible record.
10. Call cleanup ends or drops the call.

Missing live guarantees:

- A real SIP participant may not expose the expected metadata names.
- Backend initialization failure currently needs provider-level fallback and supervisor notification evidence.
- `ctx.disconnect()` only occurs for missing DID; no provider-independent transfer state exists.
- Human escalation creates a record but does not perform a real SIP transfer.

## 7. Integration option evaluation

### Option A: LiveKit Cloud SIP integration

Required:

- LiveKit Cloud or self-hosted LiveKit project.
- LiveKit API credentials.
- SIP inbound trunk configuration.
- SIP dispatch rule.
- Inbound number/DID or forwarding route.
- ANVAYA worker deployment.
- Backend, STT, TTS, and LLM configuration.

Compatibility:

- Works if the endpoint/provider can deliver PSTN or SIP calls to LiveKit's SIP ingress.
- A PSTN number with no SIP forwarding capability requires a provider gateway or SIP trunk.

Pricing:

- UNKNOWN. LiveKit Cloud/SIP prices and trial limits must be confirmed from current provider documentation/account terms.
- This repository contains no verified cost evidence.

Failure modes:

- Trunk misrouting.
- SIP authentication failure.
- TLS/cipher mismatch.
- Unsupported codecs.
- Missing participant metadata.
- Dispatch-rule mismatch.
- Worker dispatch failure.

Security implications:

- Protect SIP credentials and LiveKit secrets.
- Restrict inbound sources or require authentication.
- Validate provider signatures/webhooks where supported.
- Enforce replay and duplicate-call protection.
- Keep transcripts and caller data tenant-scoped.

Classification: **PARTIALLY VERIFIED as an architecture option**.

### Option B: Existing endpoint/provider through a SIP trunk or SIP URI

Required:

- The provider must expose a SIP URI/trunk or forwarding route.
- A LiveKit SIP inbound trunk and dispatch rule.
- SIP credentials, IP ACL, or certificates.
- DID mapping.

Compatibility:

- UNKNOWN until provider and endpoint details are supplied.
- Likely suitable if the endpoint is already SIP-native or can forward SIP.

Pricing:

- UNKNOWN; trunk, DID, forwarding, and minutes may be billed separately.

Failure modes:

- Provider cannot forward to third-party SIP.
- NAT/firewall or transport mismatch.
- Codec mismatch.
- Caller-ID/DID metadata loss.

Security implications:

- IP ACL or digest/TLS controls.
- Secure trunk credential storage.
- Webhook/replay validation.

Classification: **BLOCKED BY EXTERNAL DEPENDENCY**.

### Option C: Provider forwarding or PSTN gateway

Required:

- A telephony provider with PSTN inbound and SIP forwarding.
- Existing test number/DID.
- Provider forwarding destination.
- LiveKit SIP or provider webhook gateway.

Compatibility:

- Suitable if the test number is PSTN only and cannot directly reach LiveKit.

Pricing:

- UNKNOWN. Number, forwarding, trunk, minutes, and gateway fees may apply.

Failure modes:

- Number cannot be reassigned.
- Forwarding latency or answer behavior.
- Caller-ID/DID normalization.
- Provider-dependent transfer limitations.

Security implications:

- Provider callback authentication.
- IP/trunk restrictions.
- Retention and recording consent.

Classification: **BLOCKED BY EXTERNAL DEPENDENCY**.

## 8. Recommended integration architecture

Recommended baseline:

```text
Inbound test number/DID
  -> provider/PBX forwarding or SIP trunk
  -> LiveKit SIP ingress
  -> inbound dispatch rule
  -> LiveKit room
  -> ANVAYA LiveKit worker
  -> STT -> deterministic safety/conversation -> backend tools -> PostgreSQL
  -> TTS -> SIP/PSTN caller
```

LiveKit Cloud is recommended for initial integration only if the test endpoint can forward to its SIP ingress or is itself provisioned as a SIP trunk. If the endpoint is PSTN-only and cannot forward SIP, an intermediary provider/PSTN gateway is required.

This recommendation is conditional because the endpoint type is unknown.

## 9. Required accounts, credentials and infrastructure

Before implementation:

- LiveKit account or self-hosted LiveKit deployment.
- LiveKit project URL/API key/API secret.
- LiveKit SIP trunk and inbound dispatch configuration.
- Provider/PBX account with controlled test endpoint.
- Non-secret SIP host/port/transport/codec details.
- Dialed-DID and caller-ID metadata contract.
- FastAPI deployment or local backend reachable by the worker.
- PostgreSQL database.
- STT provider credentials.
- TTS provider credentials.
- LLM provider credentials.
- Hospital/branch mapping for the DID.
- Approved reception and emergency transfer destinations.

No password or secret should be stored in repository files or chat.

## 10. Security requirements

- Use isolated test tenant/branch and synthetic patient data.
- Authenticate SIP trunk connections with ACL/digest/TLS/mTLS where supported.
- Store LiveKit, STT, TTS, LLM, and backend secrets outside Git.
- Do not treat caller ID as identity verification.
- Use short-lived voice-agent JWTs and tenant scoping.
- Minimize caller audio/transcript retention.
- Define call-recording consent before recording.
- Validate provider events and replay protection.
- Protect transfer configuration and prevent open relay use.
- Preserve audit logs without OTPs or raw PHI.

## 11. Implementation sequence

1. Obtain endpoint provider and exact endpoint type.
2. Determine whether the endpoint can forward to LiveKit SIP.
3. If LiveKit Cloud is chosen, create a project and use its current SIP setup.
4. Provision a test SIP trunk/DID without production hospital routing.
5. Add provider-specific metadata mapping in one isolated adapter.
6. Add a dispatch rule that maps the test DID to the ANVAYA room prefix.
7. Add a tenant/DID resolution test.
8. Connect the LiveKit worker to the local/backend test environment.
9. Verify session creation, language, STT, TTS, and call termination.
10. Add provider lifecycle events and duplicate protection.
11. Test missing metadata, disconnect, backend outage, and worker crash.
12. Add human transfer only after configured test destinations exist.
13. Re-run voice/backend/dashboard suites.
14. Perform controlled external call test.

No implementation step above should begin before endpoint data is known.

## 12. Test strategy

Local tests already available:

- Telephony context resolution.
- Missing DID fail-safe.
- Disabled/missing transfer destination.
- Backend call start/end and idempotency.
- Voice agent safety and outage recovery.
- Dashboard unit/build.

Required external test evidence:

1. Inbound test call reaches LiveKit SIP.
2. Participant and room IDs are captured.
3. Caller and dialed number metadata are correct.
4. DID resolves to the test hospital/branch.
5. FastAPI creates exactly one call and journey.
6. Repeated events do not create duplicate calls.
7. Bidirectional audio works.
8. STT, LLM, safety, TTS, and backend booking flows work with synthetic data.
9. Disconnect ends the call and revokes verification state.
10. Worker/backend/provider outage has safe fallback behavior.
11. Escalation is visible but not claimed as a phone transfer.
12. Any real transfer produces provider-initiated and provider-confirmed states before it is reported as connected.

## 13. Explicit blockers

- Endpoint type: **UNKNOWN**
- Endpoint provider: **UNKNOWN**
- SIP/LIVE connectivity: **UNKNOWN**
- LiveKit project: **NOT CONFIGURED**
- SIP trunk: **NOT CONFIGURED**
- Dispatch rule: **NOT CONFIGURED**
- Hospital DIDs: **UNKNOWN**
- Caller/DID metadata contract: **UNKNOWN**
- Transfer destinations: **UNKNOWN**
- STT/LLM/TTS live credentials: **NOT VERIFIED**
- Pricing: **NOT VERIFIED**
- External authorization: **NOT PROVIDED**

## 14. Classification summary

- Existing LiveKit worker: **PARTIALLY VERIFIED**
- Existing backend call lifecycle: **VERIFIED LOCALLY**
- Existing SIP participant metadata adapter: **PARTIALLY VERIFIED**
- Incoming SIP/PSTN endpoint: **UNKNOWN**
- LiveKit Cloud requirement: **PARTIALLY VERIFIED / DEPENDS ON ENDPOINT**
- Provider gateway requirement: **UNKNOWN**
- Real inbound call handling: **BLOCKED BY EXTERNAL DEPENDENCY**
- Human telephone transfer: **BLOCKED BY EXTERNAL DEPENDENCY**
