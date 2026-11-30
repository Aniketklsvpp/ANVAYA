# ANVAYA Backend (Person 1 Ownership)

FastAPI modular monolith serving as the deterministic system of record, hospital integration hub, safety engine, and real-time operational API for ANVAYA.

> **Milestone 1 Notice:** Architecture and API contracts are defined in `contracts/openapi.yaml` and `docs/architecture.md`. Full database models, Alembic migrations, and domain service implementations begin in Milestone 2 after contract review with Person 2.

## Planned Modular Monolith Layout (Milestone 2+)

```text
backend/
├── pyproject.toml
├── alembic.ini
├── alembic/                 # Database migrations
└── app/
    ├── main.py              # FastAPI application entrypoint & middleware
    ├── core/                # Config, DB session, tenant context, auth, idempotency, audit
    ├── tenants/             # Hospital & branch resolution
    ├── calls/               # Call session lifecycle
    ├── patients/            # Lookup, OTP/KBA verification, registration
    ├── journey/             # Persistent patient-journey state machine
    ├── appointments/        # Department/doctor discovery, slot availability, booking/reschedule/cancel
    ├── knowledge/           # Approved hospital knowledge retrieval (grounded, non-fabricating)
    ├── safety/              # Deterministic, LLM-independent safety rules engine
    ├── escalations/         # Structured human handoff & supervisor resolution
    ├── operations/          # Queue, billing, and report-status hospital adapters
    ├── notifications/       # SMS/WhatsApp/Email notification dispatch
    ├── dashboard/           # Supervisor snapshot queries & SSE real-time event bus
    └── tests/               # Unit, integration, state-machine, and contract conformance tests
```
