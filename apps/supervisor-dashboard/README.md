# ANVAYA Supervisor Dashboard

Hospital operations command centre built with **React**, **TypeScript (strict)**, and **Vite**.

> **Current Data Mode:** Uses `MockSupervisorAdapter` (`src/api/mockAdapter.ts`) with clearly labelled demo records until Person 1 publishes `contracts/openapi.yaml` and the real-time event stream.

## Setup & Commands

From `apps/supervisor-dashboard/`:

```powershell
npm install
npm run typecheck
npm run build
npm run dev
```

## Modules Implemented

1. **Overview Bar**: Active calls, total calls, completed journeys, appointments booked, pending escalations, failed operations, average response latency.
2. **Live Call Monitoring**: Call ref, hospital/branch, start time, duration, language, journey stage, current operation, status.
3. **Patient Journey**: 9-stage pipeline (`identification` -> `escalation`) with stage history.
4. **Call Details**: Access-controlled transcript, extracted information, tool-call history, latencies, and errors.
5. **Escalation Centre**: Urgency classification, reason, summary, verified patient info, completed actions, and staff acknowledgement.
6. **Audit History**: Filterable log across verification, registration, appointments, safety triggers, escalations, and notifications.
7. **Analytics**: Metrics computed dynamically from actual session/alert records (never hardcoded).

