# ANVAYA Supervisor Dashboard

Hospital operations command centre built with **React 19**, **TypeScript 5.7 (strict)**, and **Vite 6**, paired with a development-only internal patient receptionist workflow (`/patient`).

> **Data Modes:** Supports `demo_mock` (`src/api/mockAdapter.ts` with labelled synthetic records) and `live` (`src/api/liveAdapter.ts` + SSE `src/api/sseClient.ts` connected to the FastAPI backend `/api/v1/*` and `/api/v1/events/stream`).

## Setup & Commands (PowerShell)

From `apps/supervisor-dashboard/`:

```powershell
npm install
npm run lint
npm test
npm run build
npm run dev
```

For browser E2E verification (Demo Mode + Playwright route-intercepted Live Mode):

```powershell
npm run test:e2e
```

## Implemented Modules

1. **Overview Bar:** Active calls, total calls, completed journeys, appointments booked, pending escalations, failed operations, and average response latency.
2. **Live Call Monitoring:** Call ref, hospital/branch, start time, duration, language, journey stage, current operation, and status.
3. **Appointments Availability View (`AppointmentsPanel`):** Branch date & department schedule lookup.
4. **Patient Journey & Call Details:** 9-stage visualization, access-controlled transcript excerpt, tool-call history, latencies, and errors.
5. **Escalation Centre:** Urgency classification, reason, summary, verified patient status, supervisor claim/resolution (`POST /api/v1/escalations/{id}/resolve`), transfer lifecycle status, and `Request Desk Transfer` controls.
6. **Integrations & Comms (`IntegrationsPanel`):** 5-tier telephony readiness, HIS/EMR status, WhatsApp Cloud API / SMS / Email readiness, and durable notification delivery history + manual `Retry`.
7. **Audit History & Analytics:** Filterable audit viewer and dynamically computed session/alert metrics.
8. **Internal Patient Simulator (`/patient`):** Build-gated behind `VITE_ANVAYA_ENABLE_PATIENT_SIMULATOR=true` (disabled in production builds).
