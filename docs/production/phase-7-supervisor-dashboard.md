# Phase 7 - Supervisor Dashboard Alignment

## Production frontend

The React supervisor dashboard is the only production frontend. The `/patient` simulator is excluded from production mode and is absent from supervisor navigation.

## Existing live operations

The dashboard uses backend REST snapshot and SSE sources in live mode. The backend computes:

- Active call count
- Open escalation count
- Critical escalation count
- Journeys by state
- Appointments booked today
- Tenant-scoped call and escalation lists

## Preserved capabilities

- Live operations table
- Call details
- Patient journey panel
- Escalation center
- Appointments panel
- Audit history
- Analytics
- Tenant-scoped live/SSE adapter

## Demo distinction

The UI exposes demo/mock mode clearly. Live mode may still require valid JWT and backend URLs; configuration failure falls back explicitly rather than presenting mock data as live.

## Status

- Dashboard implementation: **IMPLEMENTED AND TESTED LOCALLY**
- Live hospital operation data: **IMPLEMENTED BUT NOT LIVE-CONFIGURED**
- Production simulator separation: **IMPLEMENTED AND TESTED LOCALLY**
