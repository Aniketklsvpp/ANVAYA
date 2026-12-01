# ANVAYA — Single-Laptop Startup, Demo Reset & Shutdown Runbook

> **Target Branch:** `feature/backend-hardening` -> PR target `integration/full-stack`
> **Services:** PostgreSQL 16 (`127.0.0.1:5432`), FastAPI (`http://127.0.0.1:8000/api/v1`), Supervisor Dashboard (`http://127.0.0.1:5173/`), Voice Agent (`voice_agent/` mock & live adapter modes)

---

## 1. Software Requirements

- **OS:** Windows 10/11 (PowerShell)
- **Python:** 3.12 (`C:\ANVAYA\backend\.venv` and `C:\ANVAYA\voice_agent\.venv`)
- **Node.js & npm:** Node 20+ (`C:\ANVAYA\apps\supervisor-dashboard`)
- **Docker:** Docker Desktop with Docker Compose v5+ (PostgreSQL `16.16` via [`docker-compose.yml`](../docker-compose.yml))

---

## 2. Prerequisites & Git-Ignored Environment Files

Never commit `.env`, `.env.local`, API keys, JWT signing secrets, or bearer tokens.

1. **Backend `.env` ([`.env.example`](../.env.example)):** Place in `C:\ANVAYA\.env` or `C:\ANVAYA\backend\.env` (`backend/app/core/config.py` reads both `.env` and `../.env`). Set a random >=32-byte `JWT_SECRET_KEY`, `DATABASE_URL` pointing to `127.0.0.1:5432`, and `CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`.
2. **Voice Agent `.env` (`C:\ANVAYA\voice_agent\.env`):** Copy from [`voice_agent/.env.example`](../voice_agent/.env.example).
   - For local offline simulation: `ANVAYA_MODE=local_mock`, `ANVAYA_BACKEND_MODE=mock`.
   - For live backend calls: `ANVAYA_BACKEND_MODE=live`, `ANVAYA_BACKEND_BASE_URL=http://127.0.0.1:8000/api/v1`, matching `ANVAYA_SERVICE_JWT_SECRET`, `ANVAYA_HOSPITAL_ID=11111111-1111-1111-1111-111111111111`, and `ANVAYA_BRANCH_ID=aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa`.
3. **Dashboard `.env.local` (`C:\ANVAYA\apps\supervisor-dashboard\.env.local`):** Copy from [`apps/supervisor-dashboard/.env.example`](../apps/supervisor-dashboard/.env.example), set `VITE_ANVAYA_DASHBOARD_MODE=live`, `VITE_ANVAYA_API_BASE_URL=http://127.0.0.1:8000/api/v1`, `VITE_ANVAYA_HOSPITAL_ID=11111111-1111-1111-1111-111111111111`, and paste a short-lived supervisor JWT into `VITE_ANVAYA_SUPERVISOR_JWT` (never place signing secrets in `VITE_*`).

---

## 3. Startup Procedure (Windows PowerShell)

### Terminal 1 — PostgreSQL 16, Alembic Migrations, Seeding & FastAPI Backend
```powershell
cd C:\ANVAYA
docker compose up -d postgres
docker compose ps

cd C:\ANVAYA\backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current

# Safe idempotent baseline seed (preserves existing data):
.\.venv\Scripts\python.exe -m app.seed

# Start localhost-bound FastAPI server:
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Mint Short-Lived Development Tokens (Without Exposing Secrets)
```powershell
cd C:\ANVAYA\backend
# 30-minute supervisor dashboard JWT (iss=anvaya-supervisor-auth, scopes=supervisor:read supervisor:write)
.\.venv\Scripts\python.exe scripts/mint_dev_token.py --role supervisor --ttl-seconds 1800

# Optional 10-minute voice-agent test JWT (iss=anvaya-voice-agent)
.\.venv\Scripts\python.exe scripts/mint_dev_token.py --role voice_agent --ttl-seconds 600
```
Paste only the generated `supervisor` token into `VITE_ANVAYA_SUPERVISOR_JWT` inside `apps/supervisor-dashboard/.env.local`.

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
- **Explicit demo baseline reset (`python -m app.seed --reset-demo`):** Run only against a local demo/test database before clean demo walkthroughs (**never** against databases containing user data to preserve):
```powershell
cd C:\ANVAYA\backend
.\.venv\Scripts\python.exe -m app.seed --reset-demo
```
This restores:
- Seeded open slots (`SLOT_RAO_1_ID`, `SLOT_RAO_2_ID`, `SLOT_VERMA_1_ID`, `SLOT_IYER_1_ID`, `SLOT_LAB_1_ID`) to `is_available = true`.
- Demo 2 returning patient (`MRN-2026-00412`, `+919876500001`) active booking (`ANV-2026-SEED01`) on `SLOT_RAO_BOOKED_ID`.

---

## 5. Health Verification Quick Check
```powershell
Invoke-WebRequest -Uri http://127.0.0.1:8000/api/v1/health -UseBasicParsing
Invoke-WebRequest -Uri http://127.0.0.1:5173/ -UseBasicParsing
```

---

## 6. Three Core Backend Demonstrations

1. **Demo 1 — New Patient Registration, Discovery, Booking, Reschedule & Call-End Revocation:**
   `resolve_hospital` (`did_number="+918040001100"` or `hospital_code="anvaya-blr"`) -> `POST /calls` -> `POST /safety/evaluate` (`ALLOW`) -> `POST /patients` (`verification_token` + `201`) -> `GET /departments` & `/doctors` -> `GET /appointments/availability` -> explicit confirmation -> `POST /appointments` -> `POST /notifications` -> `POST /appointments/{id}/reschedule` -> `POST /appointments/{id}/cancel` -> `POST /calls/{id}/end` -> confirm stale `X-Verification-Token` returns `403 PATIENT_NOT_VERIFIED`.
2. **Demo 2 — Returning Patient Lookup, Verification & Knowledge Retrieval:**
   `POST /calls` -> `POST /patients/lookup` (`+919876500001`, zero PHI) -> `POST /patients/verification/start` -> `POST /patients/verification/verify` (in-memory `app.state.otp_sink` test OTP; invalid OTP fails closed with `403 INVALID_OTP`) -> `GET /appointments` (`ANV-2026-SEED01`) -> `POST /appointments/{id}/reschedule` -> `POST /knowledge/query` (preparation instructions) -> `POST /calls/{id}/end` -> confirm token revoked. *(Note: no external SMS carrier is wired; live SMS OTP delivery is not exercised.)*
3. **Demo 3 — Urgent Red-Flag Deterministic Escalation, Supervisor Resolution & SSE:**
   `POST /calls` -> `POST /safety/evaluate` (red-flag utterance returns deterministic `CRITICAL` / `IMMEDIATE_ESCALATION`) -> routine booking skipped -> `POST /escalations` -> supervisor `GET /dashboard/{overview,calls,escalations,audit-logs}` -> `POST /escalations/{id}/resolve` (`CLAIM` / `RESOLVE`) -> verify `GET /api/v1/events/stream` SSE event delivery and audit trail.

---

## 7. Clean Shutdown Procedure (Preserving Database Data)
1. Stop Terminal 3 (`voice_agent`), Terminal 2 (`npm run dev`), and Terminal 1 (`uvicorn`) cleanly (`Ctrl+C`).
2. Stop PostgreSQL **without** removing volumes:
```powershell
cd C:\ANVAYA
docker compose stop postgres
```
> **NEVER** run `docker compose down -v` unless you intentionally want to wipe `anvaya_pgdata`.
