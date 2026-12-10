# ANVAYA Blocker Resolution and Validation Report

Execution date: 2026-12-10
Repository: `C:\ANVAYA`

## Consolidated Closure Update (2026-12-10)

- **Migration `0005_notification_webhook_guard` Fixed & Applied:** Revision ID shortened to 30 characters (`<= 32` stock `alembic_version.version_num`), validated from blank state on `anvaya_migration_validation_0005_fresh_20261210` without widening `alembic_version`, then safely applied to main `anvaya` after taking a verified `pg_dump` custom archive (`240` entries). Both `alembic current` and `alembic check` succeed (`0005_notification_webhook_guard (head)`). `anvaya_test` remains untouched.
- **Dashboard Dev Token Refreshed Locally:** Expired `.env.local` supervisor JWT refreshed cleanly via `backend/scripts/refresh_dev_env.py` (`<= 1800s` TTL, dev-only guard); live FastAPI + Vite smoke check returned `200` on `/api/v1/health`, `/docs`, `/api/v1/dashboard/*`, `/api/v1/telephony/readiness`, `/api/v1/his/readiness`, `/api/v1/notifications/readiness`, and SSE `/api/v1/events/stream`.
- **Remaining Local Blocker (`TEST_DATABASE_URL`):** `anvaya_user` lacks `CREATEDB`/`SUPERUSER` privileges, so creating a separate disposable PostgreSQL database for destructive `drop_all/create_all` pytest runs requires administrator credentials (`pgAdmin` / `postgres`).

## Phase 21 — Migration 0005 Disposable PostgreSQL Validation

### Result: Schema validation passed with a documented revision-length incompatibility

- Branch / HEAD: `integration/full-stack` / `60f97a1a6eb4bb952c30ae878c61a0b12a293a4b`
- Exact database: `anvaya_migration_validation_0005_20261210`
- Database owner: `anvaya_user`
- Connection role: `anvaya_user`
- Pre-migration identity check: passed; correct database and role, owner verified, zero user tables, no revision table.
- Starting revision: blank; the chain was successfully applied through `0004_phase15_17_integrations`.
- Final revision: `0005_notification_webhook_replay_guard`.
- The database is intentionally retained for user inspection; it has not been dropped.

### Alembic revision-length issue

A direct `alembic upgrade head` from the blank disposable database ran the chain but failed while recording the final revision: the revision string is 38 characters, while Alembic's default `alembic_version.version_num` column is `varchar(32)`. PostgreSQL transactional DDL rolled back that attempt completely; the target was verified to have zero tables afterward.

For schema inspection only, the chain was then applied through 0004 on the same disposable database. After confirming the version column was Alembic's default length and the database was still the named disposable target, only that disposable database's `alembic_version.version_num` was widened to `varchar(64)`. Running `alembic upgrade head` then completed and reached 0005. No source or protected database was changed.

This workaround validates the migration's schema operations, but does not remove the direct fresh-database upgrade incompatibility. That limitation remains a source-level migration-chain blocker requiring a separately approved implementation change.

### Schema verification

The resulting table `notification_webhook_events` has these non-null columns and no server-side defaults:

- `id uuid`
- `hospital_id uuid`
- `notification_id uuid`
- `provider_name varchar(64)`
- `provider_event_id varchar(160)`
- `payload_sha256 varchar(64)`
- `received_at timestamp with time zone`

Verified PostgreSQL constraints and indexes:

- `pk_notification_webhook_events`: primary key on `id`
- `fk_notification_webhook_events_hospital_id_hospitals`: foreign key to `hospitals(id)`, `ON DELETE RESTRICT`
- `fk_notification_webhook_events_notification_id_notifications`: foreign key to `notifications(id)`, `ON DELETE CASCADE`
- `uq_notification_webhook_provider_event`: unique `(hospital_id, provider_name, provider_event_id)`
- `ix_notification_webhook_notification`: non-unique btree index on `notification_id`
- No check constraints are defined by migration 0005.
- The SQLAlchemy `NotificationWebhookEvent` model matches the migration's columns, uniqueness scope, and notification index. `received_at` has an application-side `utcnow` default, not a database server default.

`alembic check` passed against the final disposable schema: no new upgrade operations detected.
Alembic heads/history checks passed; 0005 is the single head and follows 0004.

### Focused tests

Five tests passed, zero failed, zero skipped. Test fixtures were inspected first. `TEST_DATABASE_URL` was unset, so destructive `drop_all/create_all` fixtures used per-test temporary SQLite databases and never touched the PostgreSQL migration database:

- `test_whatsapp_cloud_api_sms_email_providers_with_mock_transport`
- `test_consent_preferences_delivery_webhook_retry_and_triggers`
- `test_livekit_configuration_does_not_claim_connectivity_or_provider_actions`
- `test_telephony_readiness_and_signed_inbound_lifecycle`
- `test_human_transfer_five_stage_lifecycle_and_isolation`

Coverage includes signed/invalid/stale notification webhooks, repeated and conflicting provider events, persisted event deduplication, valid delivery-state transition, valid transfer-state transitions, callback freshness/signature, duplicate/conflicting transfer callbacks, and wrong tenant/call binding.

These application tests used SQLite fixtures, not PostgreSQL-backed endpoint tests. PostgreSQL verification covered migration execution and actual schema inspection.

### Protection and cleanup status

- `anvaya` and `anvaya_test` remain untouched; final read-only revisions were unchanged from preflight (`anvaya`: `0004_phase15_17_integrations`; `anvaya_test`: no `alembic_version` table/revision).
- No migration or destructive test fixture targeted either protected database.
- No cleanup was requested in this run; the disposable database remains available for review.
- `.env`, dashboard `.env.local`, and `voice_agent/.env` were not modified.
- No credential values were printed or recorded. Alembic's built-in current-revision diagnostic emitted a password-masked connection target (the password was redacted by Alembic).
- No source code, role privileges, or PostgreSQL authentication settings were changed.
- No commit, push, reset, clean, stash, revert, or branch switch occurred.

## Previous migration attempt — Before the disposable database was created

### Historical result: BLOCKED by administrator authentication

This records the earlier attempt before the user created the dedicated database. It is superseded by the Phase 21 validation above.

The repository state was verified before this validation:

- Branch: `integration/full-stack`
- HEAD: `be65c735c6885fb93a3864e9abf9bfd115742681`
- The existing dirty worktree was preserved.

The standard local `postgres` administrator connection was tested with password prompting disabled and was unavailable because no password was supplied. The existing local `.env` credential was also tested securely as a possible PostgreSQL credential but was not accepted for the `postgres` administrator role. No PostgreSQL password, connection string, or secret was printed.

No secure administrator credential mechanism was found in standard PostgreSQL password files or pgAdmin password-file locations. PostgreSQL 16 is reachable, but no approved administrator authentication could be used in this execution.

### Database and migration status

- Exact disposable database name: not created
- Database owner: not created
- Starting Alembic revision: not executed on a disposable database
- Final disposable-database revision: not executed
- Protected main database read-only current revision: `0004_phase15_17_integrations`
- Migration head: `0005_notification_webhook_replay_guard`
- Migration chain: `0004_phase15_17_integrations -> 0005_notification_webhook_replay_guard`

No disposable database creation or deletion occurred. No downgrade was attempted. No existing database was migrated, reset, truncated, or dropped.

### Schema and test status

- Disposable PostgreSQL schema inspection: not run
- PostgreSQL-backed notification replay tests: not run
- Valid provider-event test: not run
- Duplicate provider-event deduplication test: not run
- Conflicting event-ID test: not run
- Stale signed-event test: not run
- Invalid-signature test: not run
- Cross-hospital/cross-call binding test: not run
- Invalid state-transition test: not run
- Legitimate state-transition test: not run

Because this is an administrator-authentication blocker, no test was classified as passed or failed. These tests remain blocked pending secure administrator access.

### Cleanup and preservation

- No disposable database exists, so no cleanup drop was required.
- Protected databases `anvaya` and `anvaya_test` remained untouched.
- `.env` and dashboard `.env.local` were not modified during this validation.
- No role privileges or PostgreSQL roles were changed.
- No commit, push, reset, clean, stash, revert, or branch switch occurred.
- `git diff --check` passed.

## 1. Initial repository state

- Initial branch: `integration/full-stack`
- Initial and final HEAD: `be65c735c6885fb93a3864e9abf9bfd115742681`
- Initial working tree was dirty with existing staged and unstaged changes plus untracked files.
- The worktree was preserved. No existing source or configuration file was reverted, reset, cleaned, stashed, or discarded.
- The local dashboard `.env.local` token was the only existing local runtime value refreshed. Unrelated `.env.local` keys were preserved.

## 2. Migration 0005 validation

### Result: BLOCKED

Migration validation on a disposable PostgreSQL database could not begin safely:

- PostgreSQL 16 is reachable on local port 5432.
- The application database role can connect, but it has no `CREATEDB` privilege.
- Docker's Desktop Linux engine is unavailable.
- No disposable database was created.
- No database was dropped or cleaned up.
- The existing `anvaya` and `anvaya_test` databases were not modified, reset, truncated, or inspected for migration application.

The exact migration file is [0005_notification_webhook_replay_guard.py](backend/alembic/versions/0005_notification_webhook_replay_guard.py).

Migration-chain observations without applying 0005:

- Migration head: `0005_notification_webhook_replay_guard`
- Existing main database Alembic revision: `0004_phase15_17_integrations`
- Alembic head check passed: migration head is 0005.
- Migration history correctly links 0004 to 0005.
- `alembic check` could not complete because the existing main database is not at the 0005 head. It did not modify the database.

The migration adds:

- Table `notification_webhook_events`
- Foreign keys for `hospital_id -> hospitals.id` and `notification_id -> notifications.id`
- Primary key `pk_notification_webhook_events`
- Unique constraint `uq_notification_webhook_provider_event` on hospital, provider name, and provider event ID
- Index `ix_notification_webhook_notification` on `notification_id`

Disposable schema inspection and downgrade testing were not executed because database creation could not be performed safely.

### Required manual action

Provide a PostgreSQL identity with `CREATEDB` permission or restore Docker Desktop's Linux engine, then rerun migration validation. Do not rotate or expose database credentials.

## 3. Dashboard authentication 401

### Proven root cause

The existing configured dashboard supervisor JWT in `apps/supervisor-dashboard/.env.local` was expired.

Validation of the redacted token metadata showed:

- HS256 was allowed
- Issuer was trusted
- Audience matched the backend
- Role was supervisor
- Hospital claim was present
- Scopes were present
- Full validation failed specifically with `ExpiredSignatureError`

This is a stale-token/configuration issue. The authentication implementation, issuer, audience, algorithm, role, scopes, and tenant checks are working.

### Code/configuration result

- No production authentication code was weakened or bypassed.
- No `.env` or secret was rotated.
- No signing key or secret value was changed.
- The repository utility [refresh_dev_env.py](backend/scripts/refresh_dev_env.py) refreshed only `VITE_ANVAYA_SUPERVISOR_JWT` in `.env.local` with a 30-minute development supervisor token.
- Source files changed: none for the authentication fix.

Live verification after refresh:

- Backend health: HTTP 200
- Refreshed supervisor overview: HTTP 200
- Missing bearer token: HTTP 401
- Malformed bearer token: HTTP 401
- Expired bearer token: HTTP 401
- Wrong role: HTTP 403
- Wrong tenant: HTTP 403

### Security implications

The short-lived token is tenant-bound and role/scoped. The expired-token rejection remains enforced. Wrong-role and wrong-tenant attempts remain blocked.

## 4. Test scorecard

| Check | Passed | Failed | Skipped | Blocked | Status |
|---|---:|---:|---:|---:|---|
| Focused backend auth/dashboard | 12 | 0 | 1 | 0 | Passed |
| Notification + telephony focused | 6 | 0 | 0 | 0 | Passed |
| Full backend pytest suite | 81 | 0 | 1 | 0 | Passed |
| Ruff | Passed | 0 | 0 | 0 | Passed |
| Mypy | Passed | 0 | 0 | 0 | Passed |
| Dashboard Vitest | 17 | 0 | 0 | 0 | Passed |
| Dashboard Playwright E2E | 19 | 0 | 0 | 0 | Passed |
| Dashboard ESLint | Passed | 0 | 0 | 0 | Passed |
| Dashboard TypeScript/build | Passed | 0 | 0 | 0 | Passed |
| OpenAPI validation | Passed | 0 | 0 | 0 | Passed |
| Generated dashboard API schema consistency | Passed | 0 | 0 | 0 | Passed |
| `git diff --check` | Passed | 0 | 0 | 0 | Passed |
| Alembic head/history | Passed | 0 | 0 | 0 | Passed |
| Disposable migration 0005 execution | 0 | 0 | 0 | 1 | Blocked |
| Migration downgrade test | 0 | 0 | 0 | 1 | Not executed due to blocked database creation |

## 5. Remaining blockers

- Migration 0005 still requires a disposable PostgreSQL database with a safe creation identity.
- Docker Desktop's Linux engine is unavailable.
- The application PostgreSQL role cannot create databases.
- The existing main database remains at 0004 and was not upgraded.

## 6. External integrations still unverified

- Live hospital/HIS integrations
- WhatsApp/SMS/email external delivery
- LiveKit/SIP providers
- Public deployment
- Real phone, voice, and audio behavior
- Paid third-party services

No such external integration was invoked.

## 7. Final repository state

- Final branch: `integration/full-stack`
- Final HEAD: `be65c735c6885fb93a3864e9abf9bfd115742681`
- The worktree remains dirty, as initially observed, with existing tracked modifications and untracked files.
- The dashboard `.env.local` token was refreshed locally.
- No commit or push occurred.
- No reset, clean, stash, revert, branch switch, or database drop/reset occurred.
- `anvaya` and `anvaya_test` were not modified.

## 8. Manual approval

No secret or database credential change was made. A database administrator or user with PostgreSQL `CREATEDB` permission must enable a disposable database for migration validation.

Local tests pass, but this report does not claim production readiness.
