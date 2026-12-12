# ANVAYA — Provider-Neutral Telephony Integration Readiness

> **Scope & Status Boundary:** ANVAYA's provider-neutral backend/voice-agent abstractions, webhook HMAC + replay guards, caller-ID normalization, explicit capability matrix, and human-transfer state machine are **implemented and tested with local mocks/fixtures**. Live carrier PSTN calls, SIP trunks, Exotel/Ozonetel endpoints, LiveKit Cloud SIP dispatch rules, and Jio call forwarding remain **unconfigured / awaiting provider confirmation**.

---

## 1. Current Architecture

- **Backend (`backend/app/telephony/`):**
  - [adapters.py](file:///C:/ANVAYA/backend/app/telephony/adapters.py): `TelephonyProviderPort`, `TelephonyCapabilities`, `NullTelephonyAdapter` (`none`), `LocalSimulatedTelephonyAdapter` (`local_sim`), `CloudSipTelephonyAdapter` (`exotel`, `ozonetel`, `sip_trunk`, `indian_cloud_sip`), `LiveKitSipTelephonyAdapter` (`livekit_sip`), and fail-closed `UnknownTelephonyAdapter`.
  - [phone.py](file:///C:/ANVAYA/backend/app/telephony/phone.py): `strip_sip_uri_user`, `normalize_indian_phone`, `sanitize_caller_id`, and `did_lookup_candidates`.
  - [service.py](file:///C:/ANVAYA/backend/app/telephony/service.py) & [api/v1/telephony.py](file:///C:/ANVAYA/backend/app/api/v1/telephony.py): `GET /api/v1/telephony/readiness`, `POST /api/v1/telephony/webhooks/inbound`, `POST /api/v1/telephony/escalations/{escalation_id}/transfer`, and `POST /api/v1/telephony/webhooks/transfer-status`.
- **Voice Worker (`voice_agent/anvaya_voice/`):**
  - [telephony.py](file:///C:/ANVAYA/voice_agent/anvaya_voice/telephony.py): `resolve_call_telephony_context`, `validate_inbound_call_metadata`, `validate_livekit_sip_configuration`, `get_livekit_readiness_report`, and `TelephonyTransferAdapter`.
  - [livekit_runner.py](file:///C:/ANVAYA/voice_agent/anvaya_voice/livekit_runner.py): LiveKit Agents room entrypoint resolving SIP metadata (`sip.trunkPhoneNumber`, `sip.phoneNumber`), initializing `CallSession`, enforcing deterministic pre-LLM clinical safety, and cleaning up on disconnect/shutdown.

---

## 2. Target Jio-to-ANVAYA Call Flow

```text
Caller (Patient) dials existing Jio personal number (SIM 2)
  → Jio Unconditional Call Forwarding (CLI/ANI preserved; no forwarding change made yet)
  → Indian Cloud Telephony Provider DID (+91 10-digit DID, e.g. Exotel / Ozonetel)
  → Provider SIP Trunk (SIP INVITE + CLI + To DID)
  → LiveKit SIP Inbound Trunk + Dispatch Rule (anvaya-call-* room + SIP attributes)
  → ANVAYA Voice Worker (LiveKit Agents + STT/Safety/LLM/TTS)
  → FastAPI Backend (DID -> Hospital/Branch, unverified CLI -> CallSession, OTP Gate)
  → PatientJourney (PostgreSQL) + Supervisor Dashboard (SSE)
```

---

## 3. Provider-Neutral Interfaces

- `TelephonyProviderPort` isolates provider-specific SIP/API behavior from `CallSession`, `PatientJourney`, `SafetyEvaluation`, and booking transactions:
  - `capabilities() -> TelephonyCapabilities`: explicit boolean capability matrix (`inbound_did`, `sip_connectivity`, `livekit_compatible`, `caller_id_preservation`, `sip_refer_transfer`, `api_based_transfer`, `webhooks`, `call_recording_controls`, `call_lifecycle_events`). Unsupported features stay `False` and fail cleanly.
  - `verify_webhook_signature(...)`: adapter-extensible HMAC + bounded past/future timestamp validation before JSON body parsing.
  - `evaluate_readiness()`: requires both `TELEPHONY_ENABLED=true` and `LIVEKIT_SIP_INBOUND_ENABLED=true` before reporting configured status; populated env vars never assert live `sip_trunk_ready`, `inbound_dispatch_ready`, or `pstn_operational`.
  - Authoritative call correlation (`backend/app/calls/service.py`): deduplicates webhook-first and LiveKit worker-first initialization across `external_call_sid`, `provider_call_sid`, `sip_call_id`, and `livekit_room_name` while rejecting mismatched aliases (`409 CALL_CORRELATION_CONFLICT`).

---

## 4. LiveKit SIP Requirements

- Dedicated LiveKit Cloud **Inbound SIP Trunk** (`LIVEKIT_SIP_TRUNK_ID`) restricted to the provider's SIP signaling IPs / credentials.
- Dedicated **Inbound SIP Dispatch Rule** (`LIVEKIT_SIP_DISPATCH_RULE_ID`) creating `anvaya-call-*` rooms and dispatching `voice_agent`.
- Canonical SIP participant attributes exposed by LiveKit SIP (`sip.trunkPhoneNumber`, `sip.phoneNumber`) parsed cleanly alongside room metadata.
- Clean teardown via `ctx.add_shutdown_callback(_cleanup_call)` ending `CallSession` without leaving dangling active calls.
- Patient-journey services never read SIP trunk IDs or carrier headers directly.

---

## 5. Caller-ID Preservation Requirements

- Caller ID (`CLI`/`ANI`) is always treated as **untrusted metadata**: `CallSession.is_patient_verified` remains `False` until hospital-approved OTP / staff verification succeeds.
- `sanitize_caller_id()` normalizes unambiguous Indian 10/11/12-digit numbers and SIP URIs to `+91XXXXXXXXXX`, maps withheld labels (`anonymous`, `restricted`, `withheld`, `private`) cleanly to `None`, and drops malformed non-phone strings without crashing the call.
- `JsonLogFormatter` (`backend/app/core/logging.py`) and `log_event` (`voice_agent/anvaya_voice/logging_utils.py`) redact caller, dialed, forwarded, diversion, and Jio-related keys in logs. Never store your personal Jio number in code, `.env.example`, or logs.

---

## 6. Human-Transfer Requirements

ANVAYA enforces explicit stage separation on `EscalationRecord`:
1. **`TRANSFER_REQUESTED`**: Supervisor/escalation requested a transfer and provider accepted the async request (`provider_ref`).
2. **`TRANSFER_ACCEPTED`**: Signed provider webhook confirms transfer ring/handoff started.
3. **`TRANSFER_COMPLETED`**: Signed provider webhook confirms human answered/bridged (never inferred from request dispatch or LLM text).
4. **`TRANSFER_FAILED`**: Provider rejected, timed out (`TELEPHONY_TRANSFER_TIMEOUT_SECONDS`), lacks transfer capability, or destination is unconfigured — caller receives structured fallback instructions (`TELEPHONY_FALLBACK_DID` / reception desk).

---

## 7. Webhook Security Requirements

- **HMAC-SHA256 Verification:** Inbound (`/api/v1/telephony/webhooks/inbound`) and transfer-status (`/api/v1/telephony/webhooks/transfer-status`) webhooks verify `X-Anvaya-Signature` against `TELEPHONY_WEBHOOK_SECRET` (503 if secret unconfigured, 401 on missing/invalid signature).
- **Replay & Conflict Protection:** Enforces `TELEPHONY_REPLAY_TTL_SECONDS` freshness window (`401 WEBHOOK_TIMESTAMP_EXPIRED`) plus PostgreSQL unique constraint `uq_telephony_events_provider_id` on `(hospital_id, provider_name, provider_event_id)`. Identical retries return idempotent responses (`duplicate=True`); conflicting payloads for an already-seen event ID reject with `409 WEBHOOK_CONFLICT`.
- **Tenant & Out-of-Order Isolation:** Tenant is resolved strictly from active mapped DIDs (`did_lookup_candidates`), never trusting caller headers; out-of-order terminal events before `INBOUND_RINGING` record cleanly (`RECORDED`) without crashing.

---

## 8. Provider Capability Checklist & Acceptance Criteria

Before connecting **Exotel**, **Ozonetel**, or another Indian cloud telephony provider, confirm all items below in writing:

- [ ] **Indian Inbound DID Availability:** 10-digit Indian virtual/landline DID active & reachable from Jio mobile unconditional forwarding (`*401*<10-digit-DID>#`).
- [ ] **SIP Connectivity Compatible with LiveKit:** Supports direct SIP INVITE termination (`OPUS` / `PCMU`, UDP/TCP/TLS, IP ACL or digest auth) to LiveKit Cloud SIP Ingress without proprietary closed-SDK lock-in.
- [ ] **Original Jio Caller-ID (CLI) Preservation:** Preserves the original patient's `From` / `P-Asserted-Identity` across Jio → Cloud DID → SIP INVITE (`caller_id_preservation`).
- [ ] **Human Transfer Support:** Supports `SIP REFER` or documented REST call-transfer/bridge API with signed async status callbacks confirming answered vs failed handoff.
- [ ] **Webhook Documentation:** Signed event payloads (HMAC-SHA256 header format, retry policy, call-SID / event-ID uniqueness, disconnect/timeout codes).
- [ ] **Pricing & Billing:** Clear per-minute PSTN/SIP leg rates, concurrent channel limits, and monthly DID rental matching budget constraints.
- [ ] **KYC & Number Activation Requirements:** Required hospital/individual KYC, TRAI/telemarketing compliance, and activation turnaround time.

---

## 9. Configuration Required After Provider Selection

Update local `.env` / `voice_agent/.env` **only after provider approval** (templates exist in `.env.example` and `voice_agent/.env.example`):

| Variable | Example Placeholder | Purpose |
|---|---|---|
| `TELEPHONY_PROVIDER` | `exotel` / `ozonetel` / `livekit_sip` | Selects backend adapter (`none` or `local_sim` locally) |
| `TELEPHONY_ENABLED` | `false` (enable only live) | Master switch for external provider readiness |
| `TELEPHONY_DID` | `+91XXXXXXXXXX` | Allocated Indian 10-digit cloud DID (never personal Jio) |
| `TELEPHONY_SIP_URI` | `sip:<tenant>.sip.livekit.cloud` | LiveKit/provider SIP ingress URI |
| `TELEPHONY_WEBHOOK_SECRET` | `<32+ char secret>` | HMAC secret for inbound & transfer callbacks |
| `LIVEKIT_SIP_INBOUND_ENABLED` | `false` (enable only live) | Enables LiveKit SIP compatibility flag |
| `LIVEKIT_SIP_TRUNK_ID` | `ST_...` | LiveKit Inbound SIP Trunk ID |
| `LIVEKIT_SIP_DISPATCH_RULE_ID` | `SDR_...` | LiveKit Inbound SIP Dispatch Rule ID |

---

## 10. Local Testing Instructions (Offline / Zero-Budget)

```powershell
# Backend telephony + orchestration + security suite
cd C:\ANVAYA\backend
.\.venv\Scripts\ruff.exe check app
.\.venv\Scripts\mypy.exe app
.\.venv\Scripts\pytest.exe -v app/tests/test_telephony_phase15.py app/tests/test_e2e_phase15_17_orchestration.py

# Voice-agent SIP metadata & redaction tests
cd C:\ANVAYA\voice_agent
.\.venv\Scripts\pytest.exe -v tests/test_telephony_context.py tests/test_realtime_pipeline.py
```

---

## 11. Production Deployment Blockers

1. **Provider Selection & Commercial Confirmation:** Exotel/Ozonetel capability confirmation, KYC, and DID allocation pending.
2. **SIP Execution & Transfer Implementation:** `CloudSipTelephonyAdapter` / `LiveKitSipTelephonyAdapter` dispatch and live `SIP REFER`/API transfer calls remain intentionally unimplemented until exact provider SIP/API contract is chosen.
3. **LiveKit SIP Resources & Speech Pipeline:** `LIVEKIT_SIP_TRUNK_ID`, `LIVEKIT_SIP_DISPATCH_RULE_ID`, and non-mock voice worker STT/TTS/LLM config must be supplied before running `anvaya_voice.cli --livekit`.
4. **Live Jio Forwarding Verification:** Do not dial `*401*...` on SIM 2 until direct calls to the cloud DID succeed end-to-end; restore normal Jio calls anytime via `*402`.
