# ANVAYA — Single-Laptop Fresh-Clone, Startup, Demo Reset & Shutdown Runbook

> **Target Branch:** `integration/full-stack`
> **Services:** PostgreSQL 16 (`127.0.0.1:5432`), FastAPI (`http://127.0.0.1:8000/api/v1`), Supervisor Dashboard (`http://127.0.0.1:5173/`), Voice Agent (`voice_agent/` mock & live-backend modes)

---

## 1. Software Requirements

- **OS:** Windows 10/11 (PowerShell)
- **Python:** 3.12 (`py -3.12` on Windows)
- **Node.js & npm:** Node 24+ (or 20+) for `apps/supervisor-dashboard`
- **Docker:** Docker Desktop with Docker Compose v5+ (PostgreSQL `16.16` via [`docker-compose.yml`](../docker-compose.yml))

---

## 2. Fresh-Clone Installation (Reproducible on Any Developer Laptop)

### 2.1 Clone and Switch Branch
```powershell
git clone https://github.com/Aniketklsvpp/ANVAYA.git
cd ANVAYA
git switch integration/full-stack
```

### 2.2 Create Python 3.12 Virtual Environments & Install Dependencies
```powershell
# Backend virtual environment (reads C:\ANVAYA\backend\pyproject.toml)
cd C:\ANVAYA\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# Voice-agent virtual environment (reads C:\ANVAYA\voice_agent\pyproject.toml)
cd C:\ANVAYA\voice_agent
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
# Optional when real LiveKit/Gemini/Deepgram/Cartesia keys are available:
# .\.venv\Scripts\python.exe -m pip install -e ".[dev,livekit,gemini]"
```

### 2.3 Install Supervisor Dashboard Node Dependencies
```powershell
cd C:\ANVAYA\apps\supervisor-dashboard
npm install
```

### 2.4 Create Per-Developer Git-Ignored Environment Files
Each developer **must generate their own local secrets and signing keys**. Never commit `.env`, `.env.local`, API keys, JWT signing secrets, passwords, or bearer tokens, and never copy secrets between laptops via Git or documentation.

Generate a unique >=48-character local JWT signing key cleanly in PowerShell:
```powershell
C:\ANVAYA\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

1. **Root / Backend `.env` (copy [`C:\ANVAYA\.env.example`](../.env.example) -> `C:\ANVAYA\.env`):**
   - [`backend/app/core/config.py`](../backend/app/core/config.py) loads both `.env` and `../.env`, and `docker-compose.yml` reads root `.env`.
   - Set your local `POSTGRES_PASSWORD`, matching `DATABASE_URL=postgresql+asyncpg://anvaya_user:<local-password>@127.0.0.1:5432/anvaya`, your generated `JWT_SECRET_KEY`, `CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`, and `NOTIFICATION_PROVIDER_MODE=mock`.
2. **Voice Agent `.env` (copy [`voice_agent/.env.example`](../voice_agent/.env.example) -> `C:\ANVAYA\voice_agent\.env`):**
   - For local offline mock mode: `ANVAYA_MODE=local_mock`, `ANVAYA_BACKEND_MODE=mock`, `ANVAYA_STT_PROVIDER=mock`, `ANVAYA_TTS_PROVIDER=mock`.
   - For local live-backend mode: keep `ANVAYA_MODE=local_mock`, `ANVAYA_STT_PROVIDER=mock`, `ANVAYA_TTS_PROVIDER=mock`, and set `ANVAYA_BACKEND_MODE=live`, `ANVAYA_BACKEND_BASE_URL=http://127.0.0.1:8000/api/v1`, `ANVAYA_SERVICE_JWT_SECRET=<same-local-JWT_SECRET_KEY>`, `ANVAYA_SERVICE_JWT_ISSUER=anvaya-voice-agent`, `ANVAYA_SERVICE_JWT_AUDIENCE=anvaya-backend-api`, `ANVAYA_SERVICE_SUBJECT=anvaya-voice-worker`, `ANVAYA_HOSPITAL_ID=11111111-1111-1111-1111-111111111111`, `ANVAYA_BRANCH_ID=aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa`.
3. **Dashboard `.env.local` (copy [`apps/supervisor-dashboard/.env.example`](../apps/supervisor-dashboard/.env.example) -> `C:\ANVAYA\apps\supervisor-dashboard\.env.local`):**
   - Set `VITE_ANVAYA_DASHBOARD_MODE=live`, `VITE_ANVAYA_API_BASE_URL=http://127.0.0.1:8000/api/v1`, `VITE_ANVAYA_HOSPITAL_ID=11111111-1111-1111-1111-111111111111`, and `VITE_ANVAYA_SUPERVISOR_JWT=<short-lived-local-supervisor-jwt>` (never put `JWT_SECRET_KEY` in `VITE_*`).

---

## 3. Startup Procedure (Windows PowerShell)

### Terminal 1 — PostgreSQL 16, Alembic Migrations, Seeding & FastAPI Backend
Check that nothing else is bound to `5432` or `8000`, and start **only one** FastAPI instance:
```powershell
cd C:\ANVAYA
docker compose up -d postgres
docker compose ps postgres

cd C:\ANVAYA\backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current

# Safe idempotent baseline seed (preserves existing data):
.\.venv\Scripts\python.exe -m app.seed

# Start single localhost-bound FastAPI server:
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Mint Short-Lived Development Tokens (Without Exposing Secrets)
```powershell
cd C:\ANVAYA\backend
# 30-minute supervisor dashboard JWT (iss=anvaya-supervisor-auth, scopes=supervisor:read supervisor:write)
.\.venv\Scripts\python.exe scripts/mint_dev_token.py --role supervisor --ttl-seconds 1800

# Optional 10-minute voice-agent test JWT (iss=anvaya-voice-agent)
.\.venv\Scripts\python.exe scripts/mint_dev_token.py --role voice_agent --ttl-seconds 600
```
Paste only the generated `supervisor` bearer token into `VITE_ANVAYA_SUPERVISOR_JWT` inside `apps/supervisor-dashboard/.env.local`.

### Terminal 2 — Supervisor Dashboard (`http://127.0.0.1:5173/`)
```powershell
cd C:\ANVAYA\apps\supervisor-dashboard
npm run dev -- --host 127.0.0.1 --port 5173
```

### Terminal 3 — Voice Agent Mock / Local Text Startup
```powershell
cd C:\ANVAYA\voice_agent
# Local offline mock or live-backend text mode (uses voice_agent/.env)
.\.venv\Scripts\python.exe -m anvaya_voice.cli --local-text
```

---

## 4. Safe Seeding & Demo Reset

- **Non-destructive baseline (`python -m app.seed`):** Safe to re-run at any time; inserts missing baseline records idempotently without modifying existing bookings.
- **Explicit demo baseline reset (`python -m app.seed --reset-demo`):** Run only against a disposable local demo/test database (**never** against databases containing user data to preserve):
```powershell
cd C:\ANVAYA\backend
.\.venv\Scripts\python.exe -m app.seed --reset-demo
```
Restores open seeded slots (`SLOT_RAO_1_ID`, `SLOT_RAO_2_ID`, `SLOT_VERMA_1_ID`, `SLOT_IYER_1_ID`, `SLOT_LAB_1_ID`) and Demo 2 returning patient (`MRN-2026-00412`, `+919876500001`, booking `ANV-2026-SEED01`).

---

## 5. Health Verification Quick Check
```powershell
Invoke-WebRequest -Uri http://127.0.0.1:8000/api/v1/health -UseBasicParsing
Invoke-WebRequest -Uri http://127.0.0.1:8000/docs -UseBasicParsing
Invoke-WebRequest -Uri http://127.0.0.1:5173/ -UseBasicParsing
```

---

## 6. Three Core Backend Demonstrations (Synthetic Data Only)

1. **Demo 1 — New Patient Registration, Discovery, Booking, Reschedule & Call-End Revocation:**
   `resolve_hospital` (`did_number="+918040001100"` or `hospital_code="anvaya-blr"`) -> `POST /calls` -> `POST /safety/evaluate` (`ALLOW`) -> `POST /patients` (`verification_token` + `201`) -> `GET /departments` & `/doctors` -> `GET /appointments/availability` -> explicit confirmation -> `POST /appointments` -> `POST /notifications` -> `POST /appointments/{id}/reschedule` -> `POST /appointments/{id}/cancel` -> `POST /calls/{id}/end` -> confirm stale `X-Verification-Token` returns `403 PATIENT_NOT_VERIFIED`.
2. **Demo 2 — Returning Patient Lookup, Verification & Knowledge Retrieval:**
   `POST /calls` -> `POST /patients/lookup` (`+919876500001`, zero PHI) -> `POST /patients/verification/start` -> `POST /patients/verification/verify` (in-memory `app.state.otp_sink` test OTP; invalid OTP fails closed with `403 INVALID_OTP`) -> `GET /appointments` (`ANV-2026-SEED01`) -> `POST /appointments/{id}/reschedule` -> `POST /knowledge/query` (preparation instructions) -> `POST /calls/{id}/end` -> confirm token revoked. *(External SMS carrier delivery is mocked unless configured separately.)*
3. **Demo 3 — Urgent Red-Flag Deterministic Escalation, Supervisor Resolution & SSE:**
   `POST /calls` -> `POST /safety/evaluate` (`CRITICAL` / `IMMEDIATE_ESCALATION`) -> routine booking blocked -> `POST /escalations` -> supervisor `GET /dashboard/{overview,calls,escalations,audit-logs}` -> `POST /escalations/{id}/resolve` (`CLAIM` / `RESOLVE`) -> verify `GET /api/v1/events/stream` SSE event delivery and audit log.

---

## 7. Clean Shutdown Procedure (Preserving Database Data)
1. Stop Terminal 3 (`voice_agent`), Terminal 2 (`npm run dev`), and Terminal 1 (`uvicorn`) cleanly (`Ctrl+C`).
2. Stop PostgreSQL **without** removing volumes:
```powershell
cd C:\ANVAYA
docker compose stop postgres
```
> **NEVER** run `docker compose down -v` unless you intentionally want to wipe `anvaya_pgdata`.
