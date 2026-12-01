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

# Dashboard Vitest, TypeScript, Vite build, and Headless Browser DOM E2E
cd C:\ANVAYA\apps\supervisor-dashboard
npm test
npm run typecheck
npm run build
npm run test:e2e

# 52-Scenario Mock Evaluation
cd C:\ANVAYA
.\voice_agent\.venv\Scripts\python.exe evaluation/runners/run_evaluation.py
```

---

## 6. Three Core Demonstration Flows (Synthetic Data Only)

1. **Demo 1 — New Patient Registration & Appointment Booking:**
   `resolve_hospital_context("+918040001100")` -> `start_call` -> `evaluate_safety` (`ALLOW`) -> `discover_departments` / `discover_doctors` -> `register_patient` -> `check_availability` (`IN_PERSON` | `TELECONSULTATION` | `DIAGNOSTIC_LAB`, matching `consultation_type`) -> explicit caller confirmation -> `book_appointment` (`201`) -> `send_appointment_notification` -> verify DB persistence & dashboard SSE update -> `end_call` (verify stale `X-Verification-Token` returns `403 PATIENT_NOT_VERIFIED`).
2. **Demo 2 — Returning Patient Verification & Rescheduling:**
   `start_call` -> zero-PHI `lookup_patient(phone_number="+919876500001")` -> `start_verification` -> OTP verification (`verify_patient`; invalid OTP fails closed with `403 INVALID_OTP`) -> `list_verified_appointments` (`ANV-2026-SEED01`) -> `reschedule_appointment` -> `lookup_knowledge("fasting preparation instructions")` -> `end_call` -> reconnect on new call requires fresh verification (`403 PATIENT_NOT_VERIFIED` if replayed across calls).
3. **Demo 3 — Critical Red-Flag & Supervisor Resolution:**
   Caller reports chest pain / breathlessness -> `evaluate_safety` returns `CRITICAL` / `ESCALATE` -> `AnvayaToolExecutor` blocks routine booking (`SafetyOverrideBlockedError` / `SAFETY_ESCALATED`) -> `escalate_to_human_staff` creates escalation -> dashboard receives real-time SSE update -> supervisor clicks **Acknowledge & Assign to Me** (`CLAIM`) and **Resolve Escalation** (`RESOLVE`) -> verified in Audit History.

---

## 7. Troubleshooting & Safe Shutdown

- **`401 UNAUTHORIZED` in Dashboard:** Re-run `mint_dev_token.py --role supervisor --ttl-seconds 1800`, update `VITE_ANVAYA_SUPERVISOR_JWT` in `apps/supervisor-dashboard/.env.local`, and Vite reloads automatically.
- **`403 PATIENT_NOT_VERIFIED` on Reconnect:** Expected hardening behavior after `end_call()` or cross-call replay; call `lookup_patient` -> `start_verification` -> `verify_patient` on the new call.
- **`409 SLOT_TYPE_MISMATCH`:** Forward the exact `consultation_type` returned for the selected `slot_id`.
- **Safe Shutdown:** Stop `voice_agent`, `npm run dev`, and `uvicorn` (`Ctrl+C`), then run `docker compose stop postgres` (never `docker compose down -v`).
