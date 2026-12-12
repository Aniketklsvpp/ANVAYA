# ANVAYA — Personal Jio Mobile + Indian Cloud-Telephony + LiveKit SIP Integration Guide

> **Safety & Privacy Notice:** Never commit, hardcode, or log your personal Jio SIM 2 mobile number anywhere in the repository, `.env.example`, or application logs. All examples below use synthetic placeholder formats (`+91XXXXXXXXXX`).

---

## 1. Architecture Overview

```text
Caller (Patient's phone)
  │ dials your existing personal Jio SIM 2 mobile number
  ▼
Jio Mobile Network (Unconditional Call Forwarding, CLI/ANI preserved)
  │ forwards call to your dedicated Indian cloud-telephony 10-digit DID
  ▼
Indian Cloud-Telephony Provider (DID / SIP Trunk / Webhook gateway)
  │ sends SIP INVITE + CLI/ANI + To DID to LiveKit SIP Ingress
  ▼
LiveKit Cloud SIP (Inbound Trunk + Dispatch Rule)
  │ creates room + SIP participant (sip.trunkPhoneNumber, sip.phoneNumber)
  ▼
ANVAYA Voice Worker (`voice_agent/anvaya_voice/livekit_runner.py`)
  │ resolves hospital & branch via normalized DID (does NOT verify patient via CLI)
  ▼
FastAPI Backend + PostgreSQL + Supervisor Dashboard (SSE)
```

- **Important:** A Jio consumer SIM is not a SIP endpoint. Jio forwards calls cleanly to an Indian 10-digit cloud-telephony DID while preserving the original patient's caller ID (`CLI`), and the cloud-telephony provider terminates SIP to LiveKit.

---

## 2. Type of Indian Cloud-Telephony Number & Required Capabilities

Obtain **one Indian virtual / landline DID number** (10-digit / `0XX-XXXXXXXX` / `+91...`) from an Indian cloud-telephony provider supporting SIP termination (do not purchase during offline dev until ready):

| Capability | Why Required |
|---|---|
| **Indian 10-digit DID (`+91...`)** | Target destination for Jio Unconditional Call Forwarding (`*401*<10-digit-DID>#`). |
| **Inbound SIP Trunking to External SIP URI** | Routes incoming DID calls via SIP INVITE (UDP/TCP/TLS + SRTP/RTP PCMU/OPUS) to LiveKit Cloud SIP Ingress. |
| **CLI / ANI Caller-ID Preservation** | Preserves original caller (`From` / `P-Asserted-Identity`) across Jio forwarding so `CallSession.caller_number` reflects the patient, not the Jio forwarding number. |
| **Called-Number / DID Delivery** | Sends dialed DID in SIP `To` (`sip.trunkPhoneNumber`) and/or signed webhook `dialed_number`. |
| **Signed HTTP Call Webhooks (Optional Dual/Lifecycle)** | Can hit `POST /api/v1/telephony/webhooks/inbound` with `X-Anvaya-Signature` (HMAC-SHA256) for `INBOUND_RINGING`, `CALL_INTERRUPTED`, `CALL_TIMEOUT`, `CALL_ENDED`. |
| **Human Transfer Support (SIP REFER or Provider API)** | Required for automated warm/blind transfer on critical escalations; without live SIP REFER/bridge, ANVAYA cleanly stays in `TRANSFER_FAILED` and gives human fallback callback instructions. |
| **Indian Regulatory Compliance (TRAI / DLT / KYC)** | Business/hospital KYC + TRAI caller-ID & DLT template registration if later enabling live outbound SMS/WhatsApp. |

---

## 3. Connecting the Cloud-Telephony DID to LiveKit SIP

1. **Provision LiveKit Cloud Inbound SIP Trunk:**
   - Restrict allowed origination IPs / auth credentials to your Indian cloud-telephony provider's SIP media/signaling IPs.
   - Bind your allocated cloud-telephony DID (e.g., `+91XXXXXXXXXX`) to the trunk (`LIVEKIT_SIP_TRUNK_ID`).
2. **Create a LiveKit Inbound SIP Dispatch Rule:**
   - Set room prefix to match `LIVEKIT_ROOM_PREFIX` (default `anvaya-call-`).
   - Configure agent dispatch to summon ANVAYA's worker (`voice_agent`).
   - Record the rule ID in `LIVEKIT_SIP_DISPATCH_RULE_ID`.
3. **Register the Cloud-Telephony DID in ANVAYA's Database:**
   - Ensure the hospital/branch `inbound_numbers` table row in PostgreSQL matches your cloud-telephony DID (e.g. `+91XXXXXXXXXX`, `active=true`). Backend DID resolution automatically handles `+91XXXXXXXXXX`, `91XXXXXXXXXX`, `0XXXXXXXXXX`, `XXXXXXXXXX`, and `sip:+91...@host`.
   - Do **not** store your personal Jio SIM number in `inbound_numbers` unless explicitly approved; `TELEPHONY_FALLBACK_DID` / `ANVAYA_FALLBACK_DID_NUMBER` must hold only the cloud-telephony DID.

---

## 4. Environment Variable Configuration (No Real Secrets or Numbers Here)

### Backend (`C:\ANVAYA\.env`)
```env
TELEPHONY_PROVIDER=livekit_sip
TELEPHONY_WEBHOOK_SECRET=<strong-random-hmac-secret>
TELEPHONY_REPLAY_TTL_SECONDS=300
TELEPHONY_FALLBACK_DID=+91XXXXXXXXXX
TELEPHONY_RECEPTION_DESTINATION=+91YYYYYYYYYY
TELEPHONY_APPOINTMENT_DESTINATION=
TELEPHONY_EMERGENCY_DESTINATION=+91ZZZZZZZZZZ
TELEPHONY_SUPERVISOR_DESTINATION=
TELEPHONY_TRANSFER_ENABLED=false

LIVEKIT_URL=wss://<your-project>.livekit.cloud
LIVEKIT_API_KEY=<livekit-api-key>
LIVEKIT_API_SECRET=<livekit-api-secret>
LIVEKIT_SIP_TRUNK_ID=<ST_...>
LIVEKIT_SIP_DISPATCH_RULE_ID=<SDR_...>
```

### Voice Agent (`C:\ANVAYA\voice_agent\.env`)
```env
ANVAYA_MODE=livekit
ANVAYA_BACKEND_MODE=live
ANVAYA_BACKEND_BASE_URL=http://127.0.0.1:8000/api/v1
ANVAYA_SERVICE_JWT_SECRET=<same-backend-jwt-secret>
ANVAYA_HOSPITAL_ID=<hospital-uuid>
ANVAYA_BRANCH_ID=<branch-uuid>

# Must be the Indian 10-digit cloud-telephony DID (never personal Jio SIM)
ANVAYA_FALLBACK_DID_NUMBER=+91XXXXXXXXXX

LIVEKIT_URL=wss://<your-project>.livekit.cloud
LIVEKIT_API_KEY=<livekit-api-key>
LIVEKIT_API_SECRET=<livekit-api-secret>
LIVEKIT_SIP_TRUNK_ID=<ST_...>
LIVEKIT_SIP_DISPATCH_RULE_ID=<SDR_...>
```

---

## 5. Jio Call Forwarding Setup & Emergency Restore

> **DO NOT ACTIVATE** until LiveKit SIP ingress, backend `/api/v1/telephony/readiness`, and a direct dial test to the 10-digit cloud-telephony DID have passed.

### Activate Forwarding (When Ready to Test)
On the phone carrying Jio SIM 2:
1. Dial using **SIM 2**: `*401*<10-digit-cloud-DID>#` (e.g. `*401*8040001100#` — do not include `+91` if dialing carrier MMI code).
2. Confirm Jio announcement confirms unconditional forwarding is active.

### Restore Normal Calls Immediately (Stop Testing Anytime)
On the phone carrying Jio SIM 2:
- Dial using **SIM 2**: `*402` (cancels Jio unconditional call forwarding immediately and restores normal mobile ringing).
- Alternatively, open **Phone App → Settings → Calling Accounts → Jio (SIM 2) → Call Forwarding → Always Forward → Turn Off / Disable**.

---

## 6. Safe Staged Verification Procedure

1. **Stage 1 (Offline / Webhook Simulation):**
   - Run `GET /api/v1/telephony/readiness` (Supervisor JWT) and verify `sip_trunk_ready=true`, `inbound_dispatch_ready=true`.
   - Test `POST /api/v1/telephony/webhooks/inbound` with an HMAC-signed payload matching your cloud DID and verify `CallSession` creation + caller ID masking in logs.
2. **Stage 2 (Direct DID Test — Before Touching Jio):**
   - Start PostgreSQL, FastAPI backend, Supervisor Dashboard, and `anvaya_voice.cli --livekit`.
   - Call the **cloud-telephony 10-digit DID directly** from a second test phone (not Jio SIM 2 yet).
   - Confirm LiveKit SIP dispatches the worker, `/hospitals/resolve` identifies the branch, patient verification/OTP and emergency escalation work, and Supervisor Dashboard receives live SSE updates.
3. **Stage 3 (Supervised Jio Forwarding Trial):**
   - Activate `*401*<10-digit-cloud-DID>#` on Jio SIM 2.
   - Place one supervised call from a separate phone to your Jio number; confirm original caller ID appears on `CallSession` (while remaining unverified until OTP), verify Supervisor Dashboard state, then immediately dial `*402` if ending the trial.
