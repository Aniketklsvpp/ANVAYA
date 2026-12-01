# ANVAYA — Final Full-Stack Demonstration & Deployment Runbook

> **Tagline:** *Every patient journey, connected.*
> **Target Branch:** `integration/full-stack`
> **Architecture:** PostgreSQL 16 + FastAPI Modular Monolith (`127.0.0.1:8000`) + Supervisor Dashboard (`http://127.0.0.1:5173`) + LiveKit Voice Agent (`voice_agent/`)

---

## 1. Software Prerequisites & Fresh-Clone Setup (Windows 10/11)

- **Python:** 3.12 (`py -3.12` -> `C:\ANVAYA\backend\.venv` and `C:\ANVAYA\voice_agent\.venv`)
- **Node.js & npm:** Node 24+ (for Vite 6 / Vitest / headless Chromium E2E)
- **Docker Desktop & Compose v5+:** Runs PostgreSQL `16.16` via [`docker-compose.yml`](../docker-compose.yml)
- **Browser (optional UI E2E):** Google Chrome (`chrome.exe`) or Microsoft Edge (`msedge.exe`)

```powershell
# 1. Clone and check out integration/full-stack
git clone https://github.com/Aniketklsvpp/ANVAYA.git
cd ANVAYA
git switch integration/full-stack

# 2. Backend Python 3.12 virtualenv (reads backend/pyproject.toml)
cd C:\ANVAYA\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 3. Voice-agent Python 3.12 virtualenv (reads voice_agent/pyproject.toml)
cd C:\ANVAYA\voice_agent
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
# Optional when real LiveKit/Gemini/Deepgram/Cartesia keys are available:
# .\.venv\Scripts\python.exe -m pip install -e ".[dev,livekit,gemini]"

# 4. Supervisor Dashboard dependencies (reads apps/supervisor-dashboard/package.json)
cd C:\ANVAYA\apps\supervisor-dashboard
npm install
```

Generate a fresh local JWT signing secret on each developer machine (never share secrets across machines or commit `.env`):
```powershell
C:\ANVAYA\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

---

## 2. Environment Files (Git-Ignored — Never Commit Secrets)

1. **Backend `.env` ([`.env.example`](../.env.example)):**
   Create `C:\ANVAYA\.env` (loaded by [`backend/app/core/config.py`](../backend/app/core/config.py) via `(".env", "../.env")`):
   - `POSTGRES_DB=anvaya`, `POSTGRES_USER=anvaya_user`, `POSTGRES_PASSWORD=<local-password>`
   - `DATABASE_URL=postgresql+asyncpg://anvaya_user:<local-password>@127.0.0.1:5432/anvaya`
   - `JWT_SECRET_KEY=<cryptographically-random-48+-char-secret>`
   - `CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`
   - `NOTIFICATION_PROVIDER_MODE=mock`
2. **Voice Agent `.env` ([`voice_agent/.env.example`](../voice_agent/.env.example)):**
   Create `C:\ANVAYA\voice_agent\.env`:
   - **Shared Backend Settings:**
     - `ANVAYA_BACKEND_MODE=live`
     - `ANVAYA_BACKEND_BASE_URL=http://127.0.0.1:8000/api/v1`
     - `ANVAYA_SERVICE_JWT_SECRET=<same-secret-as-JWT_SECRET_KEY>`
     - `ANVAYA_SERVICE_JWT_ISSUER=anvaya-voice-agent`
     - `ANVAYA_SERVICE_JWT_AUDIENCE=anvaya-backend-api`
     - `ANVAYA_SERVICE_SUBJECT=anvaya-voice-worker`
     - `ANVAYA_HOSPITAL_ID=11111111-1111-1111-1111-111111111111`
     - `ANVAYA_BRANCH_ID=aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa`
   - **Local Text / Mock Audio Mode:** `ANVAYA_MODE=local_mock`, `ANVAYA_STT_PROVIDER=mock`, `ANVAYA_TTS_PROVIDER=mock`.
   - **Full Live Voice Room Mode (External Provider Credentials Required):**
     `ANVAYA_MODE=livekit`, `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `GEMINI_API_KEY`, `ANVAYA_STT_PROVIDER=deepgram` + `DEEPGRAM_API_KEY`, `ANVAYA_TTS_PROVIDER=cartesia` + `CARTESIA_API_KEY`.
3. **Supervisor Dashboard `.env.local` ([`apps/supervisor-dashboard/.env.example`](../apps/supervisor-dashboard/.env.example)):**
   Create `C:\ANVAYA\apps\supervisor-dashboard\.env.local`:
   - `VITE_ANVAYA_DASHBOARD_MODE=live`
   - `VITE_ANVAYA_API_BASE_URL=http://127.0.0.1:8000/api/v1`
   - `VITE_ANVAYA_HOSPITAL_ID=11111111-1111-1111-1111-111111111111`
   - `VITE_ANVAYA_SUPERVISOR_JWT=<short-lived-30m-token-from-mint_dev_token.py>` *(never put `JWT_SECRET_KEY` in `VITE_*`)*

---

## 3. Provider Readiness Matrix

| Provider / Capability | Offline Mock (`local_mock`) | Live Backend + Text (`live` backend + mock audio) | Full Live Voice Room (`livekit`) | Production Carrier / PSTN |
| :--- | :--- | :--- | :--- | :--- |
| **PostgreSQL + FastAPI (`OpenAPIBackendAdapter`)** | Mocked (`MockBackendClient`) | **Live PostgreSQL 16 + FastAPI REST/SSE** | Live PostgreSQL 16 + FastAPI REST/SSE | Requires hardened cloud Postgres + secrets manager |
| **LiveKit WebRTC** | Off | Off | Requires `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `anvaya-voice[livekit]` | Requires LiveKit SIP trunk |
| **Gemini LLM** | `MockLLMProvider` | `MockLLMProvider` (or `GeminiLLMProvider` with key) | Requires `GEMINI_API_KEY` + `livekit-plugins-google` | Requires production quota & monitoring |
| **Deepgram STT** | `MockSTTProvider` | `MockSTTProvider` | Requires `ANVAYA_STT_PROVIDER=deepgram` + `DEEPGRAM_API_KEY` | Same (`nova-3`, `language="multi"`) |
| **Cartesia TTS** | `MockTTSProvider` | `MockTTSProvider` | Requires `ANVAYA_TTS_PROVIDER=cartesia` + `CARTESIA_API_KEY` | Same (or ElevenLabs/Google) |
| **SMS / WhatsApp OTP & Booking Alerts** | Mocked in-memory | Mock backend notification log + `otp_sink` test mechanism | Requires external carrier adapter (Twilio / Gupshup / MSG91 — not yet wired) | External DLT / WhatsApp templates required |

---

## 4. Startup Procedure (Check Existing Processes First)

```powershell
# 1. Verify PostgreSQL 16 (never run docker compose down -v)
cd C:\ANVAYA
docker compose up -d postgres
docker compose ps postgres

# 2. Apply Alembic migrations & idempotent baseline seed
cd C:\ANVAYA\backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m app.seed

# Optional clean demo baseline reset (local demo/test DB only):
# .\.venv\Scripts\python.exe -m app.seed --reset-demo

# 3. Mint short-lived 30-min supervisor JWT & update apps/supervisor-dashboard/.env.local
.\.venv\Scripts\python.exe scripts/mint_dev_token.py --role supervisor --ttl-seconds 1800

# 4. Start FastAPI backend (Terminal 1)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 5. Start Supervisor Dashboard (Terminal 2)
cd C:\ANVAYA\apps\supervisor-dashboard
npm run dev -- --host 127.0.0.1 --port 5173

# 6. Start Voice Agent Worker (Terminal 3)
cd C:\ANVAYA\voice_agent
# Local text mode:
.\.venv\Scripts\python.exe -m anvaya_voice.cli --local-text
# Full LiveKit room mode (only when all live audio credentials are set):
# .\.venv\Scripts\python.exe -m anvaya_voice.cli --livekit
```

---

## 5. Health Checks & Complete Test Execution

```powershell
# Health checks
Invoke-WebRequest -Uri http://127.0.0.1:8000/api/v1/health -UseBasicParsing
Invoke-WebRequest -Uri http://127.0.0.1:5173/ -UseBasicParsing

# Backend SQLite & PostgreSQL tests + Alembic + OpenAPI + Pyrefly
cd C:\ANVAYA\backend
.\.venv\Scripts\python.exe -m pytest -v
# Set $env:TEST_DATABASE_URL="postgresql+asyncpg://anvaya_user:<pw>@127.0.0.1:5432/anvaya_test"
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\openapi-spec-validator.exe C:\ANVAYA\contracts\openapi.yaml

# Voice-Agent pytest
cd C:\ANVAYA\voice_agent
.\.venv\Scripts\python.exe -m pytest -v

# Dashboard Vitest, TypeScript, Vite build, Playwright E2E, and Chrome Smoke
cd C:\ANVAYA\apps\supervisor-dashboard
npm test
npx tsc --noEmit
npm run build
npm run test:e2e
npm run test:e2e:smoke

# 52-Scenario Mock Evaluation
cd C:\ANVAYA
.\voice_agent\.venv\Scripts\python.exe evaluation/runners/run_evaluation.py
```

---

## 6. Three Scripted Hackathon Scenarios & Dashboard Observations (Synthetic Data)

### Demo 1 — New Patient Registration & Appointment Booking
- **Scripted Flow:**
  1. Caller dials `+918040001100` (`Bannerghatta Road Campus`): *"Hello, I am a new patient and want to book a cardiology appointment."*
  2. Safety check passes (`ALLOW`); agent discovers departments (`Cardiology`) and doctors (`Dr. Rao`), checks real slot availability (`IN_PERSON`), registers patient (`POST /patients`, obtaining call-bound `X-Verification-Token`), repeats slot details for **explicit confirmation**, books slot (`POST /appointments` -> `201 CONFIRMED`), and triggers mock confirmation notification.
  3. Call ends (`POST /calls/{id}/end`); stale `X-Verification-Token` is immediately revoked (`403 PATIENT_NOT_VERIFIED`).
- **Expected Dashboard Observations (`http://127.0.0.1:5173/`):**
  - Header badge reads `LIVE · connected`.
  - KPI bar increments `Total Calls` and `Appointments Booked`.
  - Selecting the new call row under **Live Call Monitoring** displays `CALL_STARTED` -> `APPOINTMENT_CONFIRMED` and **Patient Journey** progress.

### Demo 2 — Returning Patient Verification & Rescheduling
- **Scripted Flow:**
  1. Returning caller (`+919876500001`, `MRN-2026-00412`) asks to reschedule appointment `ANV-2026-SEED01`.
  2. Zero-PHI lookup (`POST /patients/lookup`) returns `match_found=true` (`+91******0001`); caller ID is never treated as verification.
  3. OTP verification starts (`POST /patients/verification/start`). Invalid OTP fails closed (`403 INVALID_OTP`); test OTP unlocks `GET /appointments`, reschedules slot (`POST /appointments/{id}/reschedule`), and retrieves preparation instructions (`POST /knowledge/query`).
  4. On call termination and reconnect, prior verification token is rejected (`403 PATIENT_NOT_VERIFIED`); new call requires fresh verification.
- **Expected Dashboard Observations:**
  - KPI bar stays consistent; **Audit History** logs lookup, verification challenge/success, and reschedule event.

### Demo 3 — Critical Red-Flag & Supervisor Escalation Resolution
- **Scripted Flow:**
  1. Caller says *"I have severe chest pain and shortness of breath."*
  2. Deterministic safety engine (`POST /safety/evaluate`) returns `CRITICAL` + `ESCALATE`; `AnvayaToolExecutor` blocks routine booking (`SAFETY_ESCALATED`), gives safe emergency-routing guidance without diagnosing/prescribing, and creates structured escalation (`POST /escalations`).
- **Expected Dashboard Observations:**
  - **Escalation Centre** badge and KPI `Pending Escalations` increment live via SSE.
  - Escalation card shows `CRITICAL`, call summary, and `queued` handoff status.
  - Clicking **Acknowledge & Assign to Me** transitions status to `CLAIMED`; clicking **Resolve Escalation** transitions to `RESOLVED` and appends supervisor actions to **Audit History**.

---

## 7. Authentication, Recovery & Safe Shutdown

- **Demo Login / Auth Requirements:**
  - Voice agent mints 10-minute HS256 JWTs (`iss=anvaya-voice-agent`, `aud=anvaya-backend-api`, `role=voice_agent`, scopes `calls:write`, `patients:verify`, `patients:write`, `appointments:write`).
  - Supervisor dashboard authenticates via `VITE_ANVAYA_SUPERVISOR_JWT` (`iss=anvaya-supervisor-auth`, scopes `supervisor:read`, `supervisor:write`). Mint a fresh 30-min token before starting the demo (`mint_dev_token.py --role supervisor --ttl-seconds 1800`).
- **Service Recovery Procedures:**
  - **`401 UNAUTHORIZED` in Dashboard:** Mint a fresh 30-min supervisor JWT, update `VITE_ANVAYA_SUPERVISOR_JWT` in `apps/supervisor-dashboard/.env.local`, and Vite auto-reloads.
  - **PostgreSQL or FastAPI Interrupted:** Run `docker compose up -d postgres` and restart single `uvicorn app.main:app --host 127.0.0.1 --port 8000` (Alembic & `anvaya_pgdata` persist cleanly).
  - **SSE Stream Interrupted:** Dashboard `sseClient.ts` reconnects automatically with exponential backoff and `Last-Event-ID`.
  - **AI / Backend Outage Fails Safe:** Gemini outage still runs deterministic safety escalation; `OpenAPIBackendAdapter` timeout/outage returns `BACKEND_TIMEOUT` / `BACKEND_UNAVAILABLE` and fail-safe `ESCALATE` without false bookings.
  - **`403 PATIENT_NOT_VERIFIED` / `409 SLOT_TYPE_MISMATCH`:** Expected security/integrity checks — re-verify on the active call or pass the slot's exact `consultation_type`.
- **Safe Shutdown:** Stop `voice_agent`, `npm run dev`, and `uvicorn` (`Ctrl+C`), then run `docker compose stop postgres` (**never** run `docker compose down -v`).

---

## 8. Concise 3–5 Minute Hackathon Presentation Walkthrough

- **0:00–0:45 — Problem & Architecture:** Inbound voice-first AI receptionist (`ANVAYA`) without requiring a mobile app: LiveKit/Silero/Deepgram/Gemini/Cartesia abstractions orchestrated by deterministic FastAPI safety & 15-state journey PostgreSQL engine + live React Supervisor Console over SSE.
- **0:45–1:45 — Demo 1 (New Patient Booking):** Show health + `LIVE · connected` dashboard -> run new-patient registration, doctor/slot discovery, explicit confirmation, `201 CONFIRMED` booking, and post-end token revocation (`403`).
- **1:45–2:30 — Demo 2 (Returning Patient Security):** Highlight zero-PHI lookup (`+91******0001`), fail-closed OTP (`INVALID_OTP` / test `otp_sink`), rescheduling, and cross-call verification isolation.
- **2:30–3:30 — Demo 3 (Emergency Escalation & Supervisor Dashboard):** Trigger chest-pain red flag -> deterministic `CRITICAL`/`ESCALATE` overrides booking -> show live escalation arriving in **Escalation Centre** -> click **Acknowledge & Assign to Me** (`CLAIM`) and **Resolve Escalation** (`RESOLVE`) -> verify **Audit History**.
- **3:30–4:15 — Honest Boundaries & Closing:** Summarize real PostgreSQL + REST/SSE + Playwright Chromium verification vs. mock audio/SMS providers awaiting production credentials.
