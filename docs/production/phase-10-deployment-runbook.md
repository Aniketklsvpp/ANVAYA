# Phase 10 - Deployment and Hospital Onboarding Runbook

## Deployment is not active

No public deployment or hospital infrastructure change was made.

## Required services

- FastAPI backend
- PostgreSQL 16
- Supervisor dashboard static application
- Voice-agent LiveKit worker
- LiveKit SIP/room infrastructure
- Reverse proxy/TLS
- Secrets manager or protected environment variables
- Monitoring and log aggregation

Docker Compose currently defines PostgreSQL only.

## Backend and migration

1. Back up PostgreSQL.
2. Configure isolated production database credentials.
3. Apply Alembic migrations explicitly.
4. Seed only approved hospital configuration and synthetic/dev data where required.
5. Start FastAPI with production JWT and CORS settings.
6. Verify `/health`.

No automatic reseed or destructive migration is authorized.

## Voice and telephony

1. Obtain PBX/SIP architecture details.
2. Configure hospital DID and branch mappings.
3. Configure LiveKit SIP trunk and dispatch.
4. Configure one STT, one TTS, and one LLM provider.
5. Configure backend JWT and hospital/branch IDs.
6. Keep transfer disabled until destinations are tested.

## Supervisor dashboard

- Set `VITE_ANVAYA_DASHBOARD_MODE=live`.
- Set backend/SSE URLs.
- Set supervisor JWT separately and securely.
- Confirm production build blocks `/patient`.
- Serve with SPA fallback.

## Hospital onboarding

Collect:

- DID and PBX model
- SIP trunk/provider details
- Reception transfer number
- Emergency desk transfer number
- Fallback route and policy
- Branch and department directory
- Doctor schedules/HIS integration
- Verification and consent method
- Notification providers/templates
- Staff roles and accounts
- Retention and privacy policy
- Network, firewall, TLS requirements

## Stop conditions

Do not deploy publicly or configure real routing until hospital IT approves the exact network, privacy, transfer, and emergency policy.
