# ANVAYA Backend (Person 1 Ownership)

FastAPI modular monolith serving as the deterministic system of record, tenant boundary, patient identity & verification gate, persistent 15-state journey engine, and transactional appointment engine for ANVAYA.

---

## Current Implementation Status (Milestone 2)

Implemented in `backend/app/`:
- **FastAPI Foundation (`app/main.py`, `app/core/`, `app/database/`, `app/middleware/`):** Lifespan startup/shutdown, Pydantic `Settings`, async SQLAlchemy 2.x + `asyncpg`, structured JSON logging with secret/OTP/JWT redaction, CORS, `RequestContextMiddleware`, centralized `ErrorResponse` exception handling, and `GET /api/v1/health` with DB readiness check.
- **PostgreSQL Schema & Migrations (`app/models/`, `alembic/`):** 27 ORM tables across tenant/hospital, identity/verification, journeys/calls, appointments/slots, safety/escalations, notifications, idempotency, audit logs, knowledge, and operations fixtures, with Alembic initial migration (`0001_initial_schema`).
- **Tenant & Auth Layer (`app/core/security.py`, `app/core/dependencies.py`):** Short-lived service & supervisor JWT verification (`iss`, `aud`, `sub`, `iat`, `exp`, `hospital_id`, `branch_id`, `scopes`, explicit algorithm allowlist), `X-Hospital-ID` / `X-Branch-ID` isolation, and `X-Verification-Token` PHI gate.
- **Idempotency & Audit (`app/core/idempotency.py`, `app/audit/`):** Tenant-scoped `Idempotency-Key` storage/replay (`409 IDEMPOTENCY_KEY_CONFLICT` on payload mismatch) and append-only `audit_logs` writer.
- **Implemented API Domains (`app/api/v1/`):**
  - Hospitals & branches: `GET /api/v1/hospitals/resolve`, `GET /api/v1/hospitals/{hospital_id}/branches`
  - Call sessions: `POST /api/v1/calls`, `GET /api/v1/calls/{call_id}`, `POST /api/v1/calls/{call_id}/end`
  - Patient lookup, OTP verification & registration: `POST /api/v1/patients/lookup`, `POST /api/v1/patients/verification/start`, `POST /api/v1/patients/verification/verify`, `GET /api/v1/patients/{patient_id}`, `POST /api/v1/patients`
  - Persistent 15-state journeys: `GET /api/v1/journeys/{journey_id}`, `POST /api/v1/journeys/{journey_id}/transitions`, `GET /api/v1/journeys/{journey_id}/history`
  - Discovery & transactional appointments: `GET /api/v1/departments`, `GET /api/v1/doctors`, `GET /api/v1/appointments/availability`, `GET /api/v1/appointments`, `POST /api/v1/appointments`, `GET /api/v1/appointments/{appointment_id}`, `POST /api/v1/appointments/{appointment_id}/reschedule`, `POST /api/v1/appointments/{appointment_id}/cancel`
- **Synthetic Seed Data (`app/seed.py`):** Idempotent seeding for `Anvaya Multispecialty Hospital` (`anvaya-blr`), 2 branches, 4 departments, 4 doctors, slots, synthetic returning & provisional patients, knowledge docs, and queue/billing/report samples.

*Phase 7 modules (`safety/`, `escalations/`, `knowledge/`, `operations/`, `notifications/`, and dashboard SSE endpoints) have their database models and module boundaries ready and will be exposed in the next milestone.*

---

## Windows PowerShell Setup & Commands

### 1. Python Environment & Dependencies (Python 3.12)
```powershell
cd C:\ANVAYA
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
cd C:\ANVAYA\backend
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

### 2. Environment Variables
Copy the root `.env.example` to `.env` and set local development credentials:
```powershell
cd C:\ANVAYA
Copy-Item .env.example .env
```

Key backend variables in `.env`:
- `DATABASE_URL` (`postgresql+asyncpg://anvaya_user:change_me_local_only@localhost:5432/anvaya`)
- `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_ALLOWED_ALGORITHMS`
- `VOICE_AGENT_JWT_ISSUER`, `SUPERVISOR_JWT_ISSUER`, `VOICE_AGENT_JWT_AUDIENCE`
- `OTP_LENGTH`, `OTP_TTL_SECONDS`, `OTP_MAX_ATTEMPTS`, `VERIFICATION_TOKEN_TTL_SECONDS`
- `CORS_ALLOWED_ORIGINS`

### 3. Local PostgreSQL via Docker Compose
```powershell
cd C:\ANVAYA
docker compose up -d postgres
docker compose ps
```

### 4. Alembic Migrations
```powershell
cd C:\ANVAYA\backend
alembic upgrade head
```
To inspect generated PostgreSQL DDL offline without a running DB:
```powershell
alembic upgrade head --sql
```

### 5. Seed Synthetic Demonstration Data
```powershell
cd C:\ANVAYA\backend
python -m app.seed
```

### 6. Start FastAPI Development Server
```powershell
cd C:\ANVAYA\backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 7. Run Automated Tests
By default, tests run against an isolated temporary async SQLite database when `TEST_DATABASE_URL` is unset. To run integration tests against PostgreSQL:
```powershell
cd C:\ANVAYA\backend
# Isolated default test DB
pytest -v

# Or against a dedicated PostgreSQL test database
$env:TEST_DATABASE_URL = "postgresql+asyncpg://anvaya_user:change_me_local_only@localhost:5432/anvaya_test"
pytest -v
```
