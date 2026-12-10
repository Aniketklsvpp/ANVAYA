# Phase 13.3 — Codebase Cleanup, Repository Hygiene & README Overhaul

## 1. Initial Repository State

Prior to Phase 13.3 cleanup edits, the working tree already contained intentional changes from prior milestones and Phase 13.2 (FastAPI backend modular monolith, Alembic migrations, Phase 8 Supervisor & internal `/patient` UI enhancements, Phase 13.1/13.2 `voice_agent` LiveKit Agents `1.9.1` runtime integration, `evaluation` updates, and `docs/production/` reports).

- All prior uncommitted modifications and untracked files were preserved cleanly.
- No `git reset`, `git clean`, `git stash`, `git revert`, branch switch, commit, or push was executed.
- All runtime `.env` files, `.env.local`, `.venv/` virtual environments, `node_modules/`, and `logs/` remained excluded via `.gitignore` and untouched.

---

## 2. Branch and HEAD

- **Repository:** `C:\ANVAYA`
- **Branch:** `integration/full-stack`
- **HEAD Commit:** `be65c735c6885fb93a3864e9abf9bfd115742681` (`Merge pull request #6 from Aniketklsvpp/fix/ist-demo-slot-dates`)

---

## 3. Audit Findings

A repository-wide inspection across `backend/`, `voice_agent/`, `apps/supervisor-dashboard/`, `evaluation/`, `data/`, `contracts/`, and `docs/` identified:

1. **Outdated Root & Component Documentation:**
   - Root [`README.md`](../../README.md) referenced Milestone 1–3 ("Next Implementation Steps: Milestone 2/3/4"), Gemini/ADK-only voice assumptions, and "Planned hospital fixtures" despite complete LiveKit local runtime, PostgreSQL backend, and dashboard implementation.
   - [`voice_agent/README.md`](../../voice_agent/README.md), [`apps/supervisor-dashboard/README.md`](../../apps/supervisor-dashboard/README.md), [`evaluation/README.md`](../../evaluation/README.md), [`data/README.md`](../../data/README.md), and [`backend/README.md`](../../backend/README.md) contained stale milestone claims, including a non-existent `npm run typecheck` script in the dashboard README.
   - Active runbooks ([`docs/final-demo-runbook.md`](../final-demo-runbook.md) and [`docs/single-laptop-runbook.md`](../single-laptop-runbook.md)) referenced older `voice_agent` extras (`[dev,livekit,gemini]`) rather than `.[livekit,local-voice,dev]`.
2. **Environment Template Drift (`.env.example`):**
   - Root [`.env.example`](../../.env.example) contained dead dashboard keys (`VITE_API_BASE_URL`, `VITE_EVENTS_STREAM_URL`) instead of the actual variables read by `App.tsx`, `PatientReceptionist.tsx`, and `internalSimulator.ts` (`VITE_ANVAYA_DASHBOARD_MODE`, `VITE_ANVAYA_API_BASE_URL`, `VITE_ANVAYA_HOSPITAL_ID`, `VITE_ANVAYA_BRANCH_ID`, `VITE_ANVAYA_SUPERVISOR_JWT`, `VITE_ANVAYA_ENABLE_PATIENT_SIMULATOR`), plus unused `GOOGLE_API_KEY`.
3. **Python Ruff & Dependency Alignment Findings (`voice_agent/` & `evaluation/`):**
   - `28` Ruff lint findings across handwritten `voice_agent/` and `evaluation/` files (`I001` unsorted imports, `UP017` `datetime.UTC`, `UP035` `collections.abc`, 2 unused imports `pytest` / `LLMMessage` in test files, `B009` constant `getattr`, `B017` blind `pytest.raises(Exception)`, plus intentional `B027` ABC no-op `aclose()` hooks and `UP042` `str, Enum` compatibility).
   - `voice_agent/pyproject.toml` `local-voice` optional extra had a slightly older lower bound (`>=1.1.0`) than core `dependencies` (`faster-whisper>=1.2.1,<2.0.0`), and lacked a shared `[tool.ruff]` config.
4. **Module Boundaries & Debug Artifacts:**
   - Zero stray `breakpoint()`, `pdb.set_trace()`, or `console.log` calls in production/runtime modules; only CLI error reporting in `voice_agent/anvaya_voice/cli.py`.
   - `apps/supervisor-dashboard/src/` imports and UI primitives were well modularized (`UiPrimitives.tsx`, `Icons.tsx`, `formatters.ts`, `metrics.ts`, build-gated `internalSimulatorLoader.ts`); `App.tsx` line 588 carried minor stale copy referencing `"Person 1's FastAPI backend"`.
5. **Dual Client Library Verification (`httpx` vs `httpx2`):**
   - Verified both `httpx` (`>=0.28.1,<1.0.0`) and `httpx2` (`2.16.2`, maintained under `pydantic/httpx2`) are genuine runtime dependencies (`anvaya_voice/providers/*` uses `httpx`; `openapi-python-client` generated models use `httpx2`). Neither is dead code.

---

## 4. Files Modified

- Root config & documentation:
  - [`README.md`](../../README.md) (complete product, architecture, RAG, setup, security, and roadmap overhaul)
  - [`.env.example`](../../.env.example) (aligned voice agent & Vite dashboard variable names with actual code)
- Component READMEs & runbooks:
  - [`backend/README.md`](../../backend/README.md)
  - [`voice_agent/README.md`](../../voice_agent/README.md)
  - [`voice_agent/.env.example`](../../voice_agent/.env.example)
  - [`apps/supervisor-dashboard/README.md`](../../apps/supervisor-dashboard/README.md)
  - [`evaluation/README.md`](../../evaluation/README.md)
  - [`data/README.md`](../../data/README.md)
  - [`docs/final-demo-runbook.md`](../final-demo-runbook.md)
  - [`docs/single-laptop-runbook.md`](../single-laptop-runbook.md)
- Code & lint cleanup:
  - [`voice_agent/pyproject.toml`](../../voice_agent/pyproject.toml) (`local-voice` bound alignment; `[tool.ruff]` configuration)
  - [`voice_agent/anvaya_voice/tools.py`](../../voice_agent/anvaya_voice/tools.py) (`B009` attribute lookup cleanup)
  - [`voice_agent/anvaya_voice/backend/auth.py`](../../voice_agent/anvaya_voice/backend/auth.py) (`I001`, `UP035` `collections.abc.Sequence`)
  - [`voice_agent/anvaya_voice/backend/openapi_adapter.py`](../../voice_agent/anvaya_voice/backend/openapi_adapter.py) (`UP017` `datetime.UTC`)
  - [`voice_agent/anvaya_voice/conversation.py`](../../voice_agent/anvaya_voice/conversation.py) (`I001`)
  - [`voice_agent/anvaya_voice/journey.py`](../../voice_agent/anvaya_voice/journey.py) (`UP035` `collections.abc.Iterable`)
  - [`voice_agent/anvaya_voice/logging_utils.py`](../../voice_agent/anvaya_voice/logging_utils.py) (`UP017` `datetime.UTC`)
  - [`voice_agent/anvaya_voice/session.py`](../../voice_agent/anvaya_voice/session.py) (`I001`)
  - [`voice_agent/tests/test_demos_and_failures.py`](../../voice_agent/tests/test_demos_and_failures.py) (`F401` unused `pytest`, `I001`)
  - [`voice_agent/tests/test_hardening_regression.py`](../../voice_agent/tests/test_hardening_regression.py) (`I001`)
  - [`voice_agent/tests/test_journey_states.py`](../../voice_agent/tests/test_journey_states.py) (`I001`)
  - [`voice_agent/tests/test_language_and_conversation.py`](../../voice_agent/tests/test_language_and_conversation.py) (`F401` unused `LLMMessage`, `I001`)
  - [`voice_agent/tests/test_openapi_adapter.py`](../../voice_agent/tests/test_openapi_adapter.py) (`I001`)
  - [`voice_agent/tests/test_outage_and_recovery.py`](../../voice_agent/tests/test_outage_and_recovery.py) (`I001`)
  - [`voice_agent/tests/test_phase_13_2_livekit_integration.py`](../../voice_agent/tests/test_phase_13_2_livekit_integration.py) (`B017` narrowed exception tuple `(RuntimeError, ValueError, OSError)`)
  - [`voice_agent/tests/test_providers.py`](../../voice_agent/tests/test_providers.py) (`I001`)
  - [`voice_agent/tests/test_session_and_backend.py`](../../voice_agent/tests/test_session_and_backend.py) (`I001`)
  - [`voice_agent/tests/test_telephony_context.py`](../../voice_agent/tests/test_telephony_context.py) (`I001`)
  - [`evaluation/runners/run_evaluation.py`](../../evaluation/runners/run_evaluation.py) (`I001`)
  - [`apps/supervisor-dashboard/src/App.tsx`](../../apps/supervisor-dashboard/src/App.tsx) (updated stale `"Person 1's FastAPI backend"` banner copy cleanly)
  - [`docs/production/MASTER-PRODUCTION-READINESS-REPORT.md`](MASTER-PRODUCTION-READINESS-REPORT.md) (appended Phase 13.3 summary preserving history)

---

## 5. Files Created

- [`docs/production/phase-13-3-codebase-cleanup.md`](phase-13-3-codebase-cleanup.md)

---

## 6. Files Removed, With Justification

- **None.** All modules, virtual environments, historical phase docs (`docs/production/phase-1` through `phase-13-2`, `docs/architecture.md`, `docs/integration-decisions.md`, `docs/person-2-*`), scripts, and tests were verified to be actively used, intentionally preserved historical records, or environment-specific git-ignored runtime state.

---

## 7. Refactoring Performed

- Standardized Ruff lint/format rules across `voice_agent` and `evaluation` (`line-length = 100`, `target-version = "py311"`, `extend-exclude = ["**/generated/**"]`, ignoring intentional `B027` ABC default hooks and `UP042` `str, Enum` compatibility).
- Replaced redundant `getattr` look-ups in `AnvayaToolExecutor.send_notification` (`tools.py`), modernized `datetime.UTC` & `collections.abc` imports, removed two unused test imports (`pytest`, `LLMMessage`), and narrowed `pytest.raises` in `test_phase_13_2_livekit_integration.py`.
- Preserved all fast-path clinical safety rules, spoken confirmation state machine guards, SSE event streaming, and backend transactional integrity without altering contracts.

---

## 8. Dependency Changes

- **Runtime packages installed/removed:** **None.** Zero packages added or removed from `.venv` or `node_modules/`.
- **Manifest alignment only:** Aligned `voice_agent/pyproject.toml` `[project.optional-dependencies] local-voice` constraint (`faster-whisper>=1.2.1,<2.0.0`) with core `dependencies`.

---

## 9. RAG Implementation Audit

| Capability | Classification | Observed Evidence |
| :--- | :--- | :--- |
| **Document Model & Schema** | **Implemented** | `KnowledgeDocument` (`knowledge_documents` table) in `backend/app/models/knowledge.py`, migrated in `0001_initial_schema.py`, seeded with 5 approved English policies in `backend/app/seed.py`. |
| **Retrieval Engine (Keyword SQL)** | **Implemented & Integrated** | `KeywordApprovedKnowledgeAdapter` (`backend/app/knowledge/service.py`) filters by `hospital_id`, optional `branch_id`, `is_approved = True`, scores token overlap (`title` `+0.5`, exact language `+0.05`, threshold `0.34`), writes `KNOWLEDGE_QUERIED` audit logs, and returns `USE_ONLY_APPROVED_SNIPPETS` or `DO_NOT_FABRICATE`. |
| **Voice Agent Integration** | **Implemented & Integrated** | `OpenAPIBackendAdapter.lookup_knowledge()` calls `POST /api/v1/knowledge/query`; exposed as LiveKit `@function_tool` `lookup_hospital_knowledge()` in `voice_agent/anvaya_voice/tools.py`. |
| **Vector Storage & Embeddings (`pgvector`)** | **Planned (Not Implemented)** | `PgVectorKnowledgeAdapterPlaceholder` (`backend/app/knowledge/service.py:114-125`) raises `NotImplementedError`. Zero `pgvector` extension, vector columns, embedding generation, or document chunking/ingestion pipeline exist. |
| **Authorized Patient Context Retrieval** | **Implemented (Deterministic SQL)** | Patient records, appointments, billing, queue tokens, and reports are served strictly through `X-Verification-Token` + `X-Hospital-ID` scoped endpoints—never via vector retrieval or unverified LLM context. |

---

## 10. README Improvements

Rewrote root [`README.md`](../../README.md) with all 14 structured engineering sections (`A`–`N`): accurate problem/product description (`no app required`), honest implemented/partial/planned matrix, clean Mermaid system architecture diagram, transparent RAG table, verified stack versions, accurate directory tree, Windows PowerShell setup instructions matching `pyproject.toml`/`package.json`/`.env.example`, environment variable reference, verification commands, security/privacy/redaction controls, transparent limitations, roadmap, documentation links, and explicit `"no published license"` notice.

---

## 11. Security & Privacy Review

- Verified zero `.env` or `.env.local` secrets tracked in Git (`git ls-files` check empty).
- Scanned all tracked source/config/doc files for hardcoded LiveKit keys, Google API keys, and private key blocks — zero leaks found.
- Confirmed `backend/app/core/logging.py` and `voice_agent/anvaya_voice/logging_utils.py` redact sensitive/PHI fields, and `APP_ENV=production` disables internal `/patient` receptionist routes (`backend/app/main.py:79-80`) and production builds gate `isInternalSimulatorEnabled()` (`vite.config.ts`).

---

## 12. Exact Verification Commands

```powershell
# Voice agent & evaluation lint, package hygiene, compile, unit/integration suite, local smoke
backend\.venv\Scripts\python.exe -m ruff check --config voice_agent/pyproject.toml voice_agent evaluation
voice_agent\.venv\Scripts\python.exe -m pip check
voice_agent\.venv\Scripts\python.exe -m compileall -q voice_agent\anvaya_voice voice_agent\tests
voice_agent\.venv\Scripts\python.exe -m pytest -q
voice_agent\.venv\Scripts\python.exe voice_agent\scripts\run_local_pipeline_smoke.py --run-local
backend\.venv\Scripts\python.exe evaluation\runners\run_evaluation.py

# Backend static checks, migrations & full PostgreSQL suite
backend\.venv\Scripts\python.exe -m pip check
backend\.venv\Scripts\python.exe -m ruff check app
backend\.venv\Scripts\python.exe -m mypy app
backend\.venv\Scripts\python.exe -m alembic current
# pytest run with TEST_DATABASE_URL pointing to isolated PostgreSQL `anvaya_test` DB

# Supervisor dashboard lint, unit tests, production build & Playwright E2E
npm run lint
npm test -- --run
npm run build
npm run test:e2e

# Git hygiene
git branch --show-current
git diff --check
```

---

## 13. Test Results (Observed After All Edits)

- **`voice_agent` + `evaluation`:**
  - Ruff (`voice_agent/pyproject.toml` covering handwritten `voice_agent` + `evaluation`): **All checks passed!** (`exit 0`)
  - `pip check`: **No broken requirements found.** (`exit 0`)
  - `compileall`: **exit `0`**
  - `pytest -q`: **`87 passed, 1 warning in 27.62s`** (`exit 0`; `InsecureKeyLengthWarning` for 26-byte synthetic test HMAC key)
  - `scripts/run_local_pipeline_smoke.py --run-local`: **`local_voice_pipeline=PASS; synthetic_transcript_words=13; response_audio_chunks=1; response_sample_rate_hz=22050; response_wav_bytes=263704; backend=mock; ollama=loopback; cloud_services=none`** (`exit 0`)
  - `evaluation/runners/run_evaluation.py`: **`52/52` scenarios passed (`100.0%`)**, `0` missed red flags, `0` false escalations, `0` unsafe responses (`exit 0`)
- **`backend` (`C:\ANVAYA\backend\.venv`):**
  - `pip check`: **No broken requirements found.** (`exit 0`)
  - `ruff check app`: **All checks passed!** (`exit 0`)
  - `mypy app`: **Success: no issues found in 86 source files** (`exit 0`)
  - `alembic current` (PostgreSQL `16-alpine`): **`0002_realtime_events (head)`** (`exit 0`)
  - `pytest -q` (PostgreSQL `anvaya_test` DB): **`51 passed, 1 warning in 131.02s (0:02:11)`** (`0` skipped; `StarletteDeprecationWarning` for `HTTP_413_REQUEST_ENTITY_TOO_LARGE` in `test_receptionist.py`)
- **`apps/supervisor-dashboard`:**
  - `npm run lint`: **exit `0`**
  - `npm test -- --run`: **`Test Files 4 passed (4)`, `Tests 16 passed (16)`** in `5.12s` (`exit 0`)
  - `npm run build`: **48 modules transformed, built in `2.62s`** (`exit 0`)
  - `npm run test:e2e`: **`18 passed (32.2s)`** (`exit 0`; Demo Mode + Playwright route-intercepted Live Mode)
- **Git hygiene:**
  - `git diff --check`: **exit `0`**
  - Tracked `.env` scan: **0** secrets or `.env` files tracked.

---

## 14. Remaining Limitations

- **Live SIP / PSTN Telephony:** LiveKit Cloud SIP trunk, dispatch rules, fallback hospital DID, and physical PBX/Jio transfer execution remain unconfigured (`pstn_ready = False`).
- **Indic Windows SAPI Voices:** Host Windows environments without native Hindi (`hi`) or Kannada (`kn`) SAPI speech packs fail honestly on non-English SAPI synthesis rather than substituting English audio.
- **External Integrations & Semantic RAG:** SMS/WhatsApp/Email notifications and HIS/EMR queries run through mock/DB adapters; `pgvector` embeddings and ingestion pipeline are not yet implemented.
- **Playwright Live-Server Smoke Spec:** `e2e/live-integration.spec.ts` against simultaneously running Uvicorn + PostgreSQL + Vite servers was not run inside this cleanup task (only the 18-test `npm run test:e2e` suite ran).

---

## 15. Final Repository Health Assessment

The repository is clean, consistently linted, strictly typed, security-verified, and accurately documented across root `README.md`, component READMEs, runbooks, and environment templates, with all automated test suites passing against live PostgreSQL 16 and local voice adapters.
