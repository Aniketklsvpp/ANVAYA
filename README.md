# ANVAYA — Every Patient Journey, Connected

ANVAYA is an autonomous, multilingual hospital receptionist and patient-journey orchestration platform built for **CodeRed '26 (Track 2: The Autonomous Hospital Receptionist)**.

The system will interact with hospital systems, maintain patient context, and safely escalate urgent situations to human staff, while keeping medical decisions in the hands of healthcare professionals.

---

## Project Overview

ANVAYA connects inbound patient voice interactions with deterministic hospital backend operations across a strict contract boundary:

- **Person 1 (Backend & Hospital Systems Lead):** Owns FastAPI backend architecture, PostgreSQL schema/migrations, tenant isolation, identity lookup & verification, persistent patient-journey state machine, appointment orchestration, approved knowledge retrieval, deterministic safety engine, human escalation, hospital operations adapters, notifications, audit logs, and API contracts.
- **Person 2 (Voice Agent, Supervisor UI & Evaluation Lead):** Owns the LiveKit voice agent, Gemini + Google ADK integration, STT/TTS, multilingual conversation, voice interruption handling, React supervisor dashboard, and evaluation framework.

---

## Architecture Overview

ANVAYA uses a **Modular Monolith** backend (`FastAPI` + `PostgreSQL`) paired with an independent conversational voice agent and a real-time React supervisor dashboard:

- **Deterministic Backend Core:** All PHI access, slot locking, idempotent booking, journey state transitions, and safety red-flag rules are enforced deterministically in the backend—never delegated to an LLM.
- **Tenant-Scoped Operations:** Every hospital operation is scoped by `X-Hospital-ID` (and `X-Branch-ID` where branch-specific).
- **Explicit Verification & Confirmation Gates:** Caller ID is never treated as verification; PHI requires `VERIFIED` session state, and bookings/reschedules/cancellations require explicit confirmation plus atomic slot revalidation.
- **Persistent Patient Journey:** A 15-state lifecycle (`CALL_STARTED` through `COMPLETED`, with interruptible `ESCALATION`) persists across calls and disconnections.

For full architectural diagrams, state machine rules, and security boundaries, see [docs/architecture.md](docs/architecture.md).

---

## Repository Structure

```text
ANVAYA/
├── .env.example                    # Environment configuration template (no real secrets)
├── .gitignore                      # Git ignore rules for Python, Node, env, and local artifacts
├── README.md                       # Project overview and handover guide
├── contracts/
│   └── openapi.yaml                # Authoritative OpenAPI 3.0.3 API & SSE contract
├── docs/
│   ├── architecture.md               # System architecture, state machine & safety design
│   ├── api-contracts.md              # Human-readable API contract guide with JSON examples
│   ├── integration-decisions.md      # Cross-team auth, SSE, verification & client decisions
│   └── person-2-integration-handoff.md # Integration guide & review checklist for Person 2
├── backend/                          # [Person 1] FastAPI modular monolith (scaffolded for Milestone 2)
│   ├── pyproject.toml
│   └── README.md
├── data/                             # [Person 1] Planned hospital fixtures, safety rules & knowledge corpus
│   └── README.md
├── voice_agent/                      # [Person 2] Canonical Python LiveKit + Gemini/ADK voice agent workspace
├── apps/
│   └── supervisor-dashboard/         # [Person 2] React supervisor dashboard workspace
└── evaluation/                       # [Person 2] Voice, multilingual & safety evaluation workspace
```

---

## Technology Direction

- **Backend & API:** Python 3.11+, FastAPI, Pydantic v2, Uvicorn
- **Persistence & Migrations:** PostgreSQL, SQLAlchemy 2.x (async), `asyncpg`, Alembic
- **Contract & Tooling:** OpenAPI 3.0.3 (`contracts/openapi.yaml`), `openapi-spec-validator`, `pytest`, `ruff`
- **Voice & Dashboard (Person 2):** LiveKit, Gemini + Google ADK, React + Vite (consuming `/api/v1/*` and SSE `/api/v1/events/stream`)

---

## Current Milestone

**Milestones 1, 2 & 3 — Complete Backend Implementation & OpenAPI Parity (Ready for Integration)**

Implemented on `feature/backend-platform`:
- Complete architecture, 15-state journey spec, integration decisions, and validated OpenAPI 3.0.3 contract ([contracts/openapi.yaml](contracts/openapi.yaml))
- FastAPI modular monolith (`backend/app/`) implementing all **36 / 36** OpenAPI operations: Hospitals, Calls, Patient Lookup/OTP Verification/Registration, 15-state Journeys, Discovery, Atomic Appointments, Deterministic Safety (`data/safety_rules.json`), Escalations, Approved Knowledge (`DO_NOT_FABRICATE`), Operations (Queues/Billing/Reports), Notifications (mock provider + retry attempts), Supervisor Dashboard, and persistent DB-backed SSE (`GET /api/v1/events/stream` with `Last-Event-ID` replay)
- PostgreSQL 16 Docker Compose (`docker-compose.yml`), Alembic migrations (`0001_initial_schema`, `0002_realtime_events`), repeatable seed script (`backend/app/seed.py`), and PostgreSQL 16 CI workflow (`.github/workflows/backend-ci.yml`)

*Note: External SMS/WhatsApp/Email gateways and live HIS/EMR integrations run through mock/DB-backed adapters for development and testing.*

---

## Next Implementation Steps

1. **Contract Review with Person 2:** Confirm request/response DTOs, headers (`X-Hospital-ID`, `X-Branch-ID`, `X-Verification-Token`, `Idempotency-Key`), and SSE event payloads so Person 2 can generate typed backend tool clients.
2. **Milestone 2 — Backend Core & PostgreSQL Schema:** Implement FastAPI app skeleton, SQLAlchemy models, Alembic migrations, tenant/auth middleware, idempotency store, and immutable audit logging.
3. **Milestone 3 — Core Clinical/Receptionist Flows:** Implement Call Session, Patient Lookup & OTP Verification, 15-state Journey Engine, Department/Doctor/Slot discovery, and atomic Appointment Booking/Reschedule/Cancel.
4. **Milestone 4 — Safety, Escalations, Knowledge & Operations:** Implement deterministic Safety Rules Engine, Escalation handoff + SSE event bus, grounded Approved Knowledge search, Mock HIS operations (queues, billing, reports), and automated pytest contract tests.
