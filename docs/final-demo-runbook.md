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
# Install LiveKit Agents 1.9.1 + local faster-whisper/pyttsx3 adapters + dev test tools:
.\.venv\Scripts\python.exe -m pip install -e ".[livekit,local-voice,dev]"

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

### Local Patient Receptionist (No Paid Providers)

The patient-facing browser workflow is available at `http://127.0.0.1:5173/patient`. It uses the existing FastAPI/PostgreSQL services and never sends patient data to a hosted LLM. Ollama provides local intent classification; deterministic rules remain available when the model is stopped. The local demo OTP is explicitly displayed as **not sent** and must not be enabled in production.

Install the optional CPU-compatible speech adapters and lightweight local model:

```powershell
cd C:\ANVAYA\backend
.\.venv\Scripts\python.exe -m pip install -e ".[dev,local-speech]"

# Install Ollama for Windows from https://ollama.com/download, then open a new PowerShell:
ollama pull qwen2.5:1.5b
ollama list
```

Ollama downloads the quantized model (about 1 GB on disk; plan for roughly 2–3 GB of RAM while running). It can run on CPU and does not require the GTX 1650. `faster-whisper` downloads the `tiny` model on first microphone use (about 75 MB on disk; CPU/int8 is configured). The `local-speech` extra constrains PyAV to `<19` for compatibility with faster-whisper. Windows SAPI provides local speech output without a separate model download. If Ollama or either speech adapter is unavailable, typed chat and rule-based intent handling remain usable; microphone transcription and spoken output report their own unavailable state.

The browser's booking conversation requests real availability for the identified department/date and displays returned slots. Booking is not created until the patient is verified, selects a slot, and explicitly confirms. Appointment notification records use the existing notification tables; without an SMS provider their status is `FAILED` and clearly says no external message was sent. Reminders are recorded attempts, not scheduled future deliveries.

#### Multilingual Support, Safety & Speech Limits (Local Demo)
- **Supported Input Languages:** English (`en`), Hindi (`hi`), Kannada (`kn`), plus common Hinglish and Romanized Kanglish phrasing in typed chat (`backend/app/receptionist/intent.py`, `backend/app/receptionist/language.py`). Mid-call switching preserves session verification and booking context (`PATCH /receptionist/sessions/language`). Spoken/typed language detection relies on script and curated marker words; short English words inside active Hindi/Kannada sessions preserve the active language, while unrecognized scripts prompt the caller for language preference instead of guessing.
- **Deterministic Kannada & Kanglish Safety:** Emergency cardiac, respiratory, neurological, severe bleeding, self-harm, anaphylaxis, pediatric red flags, and staff-request phrases in `data/safety_rules.json` (including Kannada script like `"ಎದೆ ನೋವು"`, `"ಉಸಿರಾಡಲು ಕಷ್ಟ"` and Romanized Kanglish like `"ede novu"`, `"usiradoke aagtilla"`) run **before** Ollama or language switching and cannot be downgraded by the LLM.
- **Local LLM Behavior:** `classify_intent` avoids Ollama's slow schema-constrained decoding parameter and merges fields cleanly (preserving valid LLM outputs without overwriting them; falling back safely to deterministic EN/HI/KN rules on timeout/error).
- **STT & Honest Per-Language TTS Availability:** `faster-whisper` (`tiny`, CPU/int8) accepts explicit `en`, `hi`, `kn`, and `auto` hints; `tiny` has not yet been benchmarked for Kannada dialect/Kanglish audio accuracy. Windows SAPI (`pyttsx3`) inspects installed OS voices per language (`GET /receptionist/providers`): unless Windows Hindi/Kannada speech packs are installed, `hi` and `kn` TTS remain **unavailable** (`HTTP 503 TTS_LANGUAGE_UNAVAILABLE`) while written responses continue cleanly.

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

# 3. Mint short-lived supervisor JWT & refresh apps/supervisor-dashboard/.env.local (UTF-8 without BOM)
.\.venv\Scripts\python.exe scripts/refresh_dev_env.py

# 3b. Ensure local Ollama NLU daemon is running with qwen2.5:1.5b
# ollama serve
# ollama pull qwen2.5:1.5b

# 4. Start FastAPI backend (Terminal 1)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 5. Start Supervisor Dashboard (Terminal 2)
cd C:\ANVAYA\apps\supervisor-dashboard
npm run dev -- --host 127.0.0.1 --port 5173

# 6. Optional Voice Agent Worker (Terminal 3 — standalone CLI demo/LiveKit worker)
cd C:\ANVAYA\voice_agent
# Local text mode:
.\.venv\Scripts\python.exe -m anvaya_voice.cli --local-text
# Full LiveKit room mode (only when all live audio credentials are set):
# .\.venv\Scripts\python.exe -m anvaya_voice.cli --livekit
```

Open `http://127.0.0.1:5173/` for the Supervisor Dashboard and `http://127.0.0.1:5173/patient` for the live browser Patient Receptionist backed by PostgreSQL, Ollama (`qwen2.5:1.5b`), deterministic safety rules, `faster-whisper` local STT, and Windows SAPI English TTS. Note that `voice_agent --local-text` is a mock audio/text worker, and optional external LiveKit/Deepgram/Cartesia/cloud adapters remain disabled under the zero-budget constraint.

---

## 5. Health Checks & Complete Test Execution

```powershell
# Health checks
Invoke-WebRequest -Uri http://127.0.0.1:8000/api/v1/health -UseBasicParsing
Invoke-WebRequest -Uri http://127.0.0.1:5173/ -UseBasicParsing

# Backend lint, static typing, OpenAPI validation, and PostgreSQL integration tests
cd C:\ANVAYA\backend
.\.venv\Scripts\python.exe -m ruff check app
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\openapi-spec-validator.exe C:\ANVAYA\contracts\openapi.yaml
# Set $env:TEST_DATABASE_URL="postgresql+asyncpg://anvaya_user:<pw>@127.0.0.1:5432/anvaya_test"
.\.venv\Scripts\python.exe -m pytest -v

# Voice-Agent pytest
cd C:\ANVAYA\voice_agent
.\.venv\Scripts\python.exe -m pytest -v

# Dashboard ESLint, Vitest unit tests, TypeScript build, mocked E2E, and live E2E
cd C:\ANVAYA\apps\supervisor-dashboard
npm run lint
npm test
npm run build
npm run test:e2e          # Mocked Chromium E2E suite (uses Playwright route interception)
npm run test:e2e:live     # Real non-mocked Chromium E2E against live :5173 + :8000 + PostgreSQL

# 52-Scenario Mock Evaluation
cd C:\ANVAYA
.\voice_agent\.venv\Scripts\python.exe evaluation/runners/run_evaluation.py
```

---

## 6. Live Demo Scenarios & Dashboard Observations (Synthetic Data)

### Demo 1 — New Patient Registration & Appointment Booking
- **Scripted Flow:**
  1. Caller dials `+918040001100` (`Bannerghatta Road Campus`): *"Hello, I am a new patient and want to book a cardiology appointment."*
  2. Safety check passes (`ALLOW`); agent discovers departments (`Cardiology`) and doctors (`Dr. Rao`), checks real slot availability (`IN_PERSON`), registers patient (`POST /patients`, obtaining call-bound `X-Verification-Token`), repeats slot details for **explicit confirmation**, books slot (`POST /appointments` -> `201 CONFIRMED` or receptionist idempotent `POST /receptionist/appointments`), and triggers mock confirmation notification.
  3. Conflict protection: re-booking the same slot in the same session returns idempotently (`201`), whereas another session attempting to claim that slot fails cleanly with `409 SLOT_UNAVAILABLE` and the UI clears stale selection.
  4. Call ends (`POST /calls/{id}/end` or `/receptionist/sessions/end`); stale session/`X-Verification-Token` is immediately revoked (`401`/`403 PATIENT_NOT_VERIFIED`).
- **Expected Dashboard Observations (`http://127.0.0.1:5173/`):**
  - Header badge reads `LIVE · connected`.
  - KPI bar increments `Total Calls` and `Appointments Booked`.
  - Selecting the call row under **Live Call Monitoring** displays `CALL_STARTED` -> `APPOINTMENT_CONFIRMED`, `Language: <lang>`, and **Patient Journey** progress.

### Demo 2 — Returning Patient Verification, Mid-Call Language Switch & Rescheduling
- **Scripted Flow:**
  1. Returning caller (`+919876500001`, `MRN-2026-00412`) verifies via phone + OTP (invalid OTP fails closed with `403 INVALID_OTP`). In dev demo mode (`APP_ENV=development` and `RECEPTIONIST_DEMO_OTP_ENABLED=true`), a dev OTP preview badge helps judges verify quickly; it is automatically suppressed in production.
  2. Mid-call language switch via `/patient` language selector (`PATCH /api/v1/receptionist/sessions/language`, supporting `en`, `hi`, `kn`, `hinglish`, `kanglish`) updates `CallSession.language` and active `PatientJourney` checkpoints atomically in PostgreSQL while preserving verification state and unaffected calls.
  3. On supervisor console refresh/call selection, `Language: kn` renders immediately in **Call Details**.
- **Expected Dashboard Observations:**
  - KPI bar stays consistent; **Audit History** logs verification challenge/success, `CALL_LANGUAGE_UPDATED`, and appointment updates.

### Demo 3 — Critical Red-Flag (EN/HI/KN/Kanglish) & Supervisor Escalation Resolution
- **Scripted Flow:**
  1. Caller utters a red flag in English, Hindi, Kannada (`ತೀವ್ರ ಎದೆ ನೋವು ಮತ್ತು ಉಸಿರಾಟದ ತೊಂದರೆ`), or Kanglish (`ede novu`) — even mid-call after switching languages or if local Ollama is unreachable.
  2. Deterministic safety rules execute prior to LLM booking flows (`CRITICAL` + `ESCALATE`), block further appointment booking (`SAFETY_ESCALATED`), provide safe emergency guidance in the active language without diagnosing/prescribing, and persist a structured `EscalationRecord` (`OPEN` / `queued`).
- **Expected Dashboard Observations:**
  - **Escalation Centre** badge and KPI `Pending Escalations` increment live via SSE.
  - Escalation card shows `CRITICAL`, call summary, language badge, and `queued` handoff status.
  - Clicking **Acknowledge & Assign to Me** transitions status to `CLAIMED`; clicking **Resolve Escalation** transitions to `RESOLVED` and appends supervisor actions to **Audit History**.

---

## 7. Authentication, Failure Recovery, Known Boundaries & Safe Shutdown

- **Demo Login / Auth Requirements:**
  - Voice agent mints 10-minute HS256 JWTs (`iss=anvaya-voice-agent`, `aud=anvaya-backend-api`, `role=voice_agent`, least-privilege scopes).
  - Supervisor dashboard authenticates via `VITE_ANVAYA_SUPERVISOR_JWT` (`iss=anvaya-supervisor-auth`, scopes `supervisor:read`, `supervisor:write`). Refresh anytime via `backend\.venv\Scripts\python.exe backend\scripts\refresh_dev_env.py` without modifying source files or resetting the database.
- **Service Recovery Procedures:**
  - **`401 UNAUTHORIZED` / `403` in Dashboard:** Either run `refresh_dev_env.py` (Vite hot-reloads `.env.local`) OR paste a freshly minted supervisor JWT directly into the dashboard's in-page Auth Recovery banner/modal (stored in tab-scoped `sessionStorage`, clearable back to `.env.local`).
  - **Ollama Unavailable:** `/receptionist/turns` falls back cleanly (`llm_provider=FALLBACK`) and deterministic safety escalation for English, Hindi, Kannada, and Kanglish stays 100% operational.
  - **Speech Failures (`STT_UNAVAILABLE` / Corrupt Audio / `TTS_LANGUAGE_UNAVAILABLE`):** Unsupported MIME types return `415 UNSUPPORTED_AUDIO`, corrupt/empty recordings return `422 VALIDATION_ERROR` rather than `500`, and offline STT/TTS outages return `503` while the browser receptionist remains usable via text.
  - **PostgreSQL or FastAPI Interrupted:** Run `docker compose up -d postgres` and start a single `uvicorn app.main:app --host 127.0.0.1 --port 8000` (`anvaya_pgdata` preserves existing data).
  - **SSE Stream Interrupted:** Dashboard `sseClient.ts` reconnects automatically with exponential backoff and `Last-Event-ID`.
- **Voice Pipeline Scope & Zero-Budget TTS Boundaries:**
  - Local `faster-whisper` (`tiny`, CPU `int8`) accepts `en`, `hi`, and `kn` language hints offline, though quantized `tiny` accuracy on accented code-switched Kannada/Hindi speech is limited compared to GPU models.
  - Local Windows SAPI (`pyttsx3`) currently has English voices only (`en-US`/`en-GB`). Requesting `hi` or `kn` audio intentionally returns `503 TTS_LANGUAGE_UNAVAILABLE` so ANVAYA never impersonates Hindi/Kannada with garbled English phonetics; written responses remain available in `hi`/`kn`.
  - Free offline TTS options evaluated under zero-budget CPU constraints: **Windows OneCore Indic voices** (free via Windows Speech Settings, requires SAPI5 registry bridging for `pyttsx3`), **Piper TTS** (MIT license, fast CPU ONNX with official `hi_IN` voices, no stock `kn_IN` voice), and **AI4Bharat Indic-TTS / Meta MMS** (heavy CPU latency/RAM and `CC-BY-NC-4.0` non-commercial restrictions on Meta MMS).
- **Safe Shutdown (Preserve Data):** Stop `npm run dev` and `uvicorn` (`Ctrl+C`), then run `docker compose stop postgres`. **Never** run `docker compose down -v` or `--reset-demo` during teardown unless explicitly performing a clean local demo reset.

---

## 8. Concise 3–5 Minute Hackathon Presentation Walkthrough

- **0:00–0:45 — Problem & Architecture:** Inbound voice-first AI receptionist (`ANVAYA`) without requiring a mobile app: local `faster-whisper` STT, Ollama (`qwen2.5:1.5b`), deterministic FastAPI safety & 15-state journey PostgreSQL engine + live React Supervisor Console over SSE.
- **0:45–1:45 — Demo 1 (New Patient Booking & Conflict Safety):** Show `LIVE · connected` dashboard -> register new patient on `/patient` -> discover doctors/slots -> explicitly confirm booking (`201`) -> highlight `409 SLOT_UNAVAILABLE` conflict safety and post-end token revocation (`401`/`403`).
- **1:45–2:30 — Demo 2 (Returning Patient & Mid-Call Kannada Switch):** Highlight zero-PHI lookup (`+91******0001`), OTP verification, mid-call switch to `kn` persisting to `CallSession.language` and live **Call Details** (`Language: kn`).
- **2:30–3:30 — Demo 3 (Kannada/EN Emergency Escalation & Supervisor Resolution):** Trigger Kannada red flag (`ತೀವ್ರ ಎದೆ ನೋವು`) -> deterministic `CRITICAL`/`ESCALATE` overrides booking even without LLM -> live escalation arrives in **Escalation Centre** -> **Acknowledge & Assign to Me** (`CLAIMED`) and **Resolve Escalation** (`RESOLVED`) -> **Audit History**.
- **3:30–4:15 — Honest Boundaries & Closing:** Highlight verified live PostgreSQL, FastAPI, Ollama, Chromium (`test:e2e:live`), and speech roundtrip vs. offline SAPI `hi`/`kn` TTS availability and mock telephony/SMS adapters awaiting production credentials.
