# ANVAYA

**Inbound-call-first multilingual AI hospital receptionist and patient-journey orchestration platform.**

ANVAYA connects inbound patient telephone calls to deterministic hospital backend workflows, clinical safety rules, multilingual speech processing, and real-time supervisor oversight—while keeping all medical advice and consequential decisions under deterministic controls and human clinicians.

---

## A. Project Identity

- **Name:** ANVAYA (*Every patient journey, connected.*)
- **Problem Addressed:** Hospital reception lines suffer from long wait times, dropped calls, fragmented language support (English, Hindi, Kannada, code-mixed Hinglish/Kanglish), uncoordinated follow-ups, and unsafe ad-hoc triage when clinics rely only on web portals or general-purpose chatbots.
- **Solution:** A phone-first voice receptionist backed by an ACID PostgreSQL modular monolith (`FastAPI`), explicit patient verification gates, deterministic emergency triage, atomic appointment transactions, and a live React supervisor dashboard.

---

## B. Product Overview

Patients call their hospital's existing phone number—**no mobile app download, portal signup, or smartphone website is required for the caller**:

1. **Inbound Conversation:** ANVAYA greets the caller and adapts dynamically across **English (`en`)**, **Hindi (`hi`)**, **Kannada (`kn`)**, and code-mixed **Hinglish / Kanglish**.
2. **Doctor & Specialty Mapping:** Discovers hospital branches, departments, doctor schedules, and real-time slot availability scoped by hospital and branch (`X-Hospital-ID`, `X-Branch-ID`).
3. **Patient Verification & Registration:** Performs non-PHI phone lookup followed by hospital-approved OTP verification (`X-Verification-Token`) before disclosing PHI or booking appointments; new callers can be registered cleanly, or handed off for `STAFF_ASSISTED` verification.
4. **Appointment Coordination:** Performs atomic slot revalidation (`SELECT ... FOR UPDATE`), staged spoken summary playback, explicit caller confirmation checks, idempotent booking (`Idempotency-Key`), rescheduling, and cancellation.
5. **15-State Patient Journey Management:** Tracks durable cross-call patient-journey transitions (`CALL_STARTED` through `COMPLETED` and interruptible `ESCALATION`).
6. **Notifications & Post-Visit Follow-Up:** Records notification delivery attempts (`SMS`, `WHATSAPP`, `EMAIL`) and exposes patient queue/billing/report endpoints via a hospital integration port (`mock_his`).
7. **Deterministic Safety & Human Escalation:** Detects emergency symptoms and caller distress **before** LLM generation, bypasses autonomous booking workflows, records structured handoffs, and notifies reception supervisors immediately over Server-Sent Events (`SSE`).

*(Note: A development/testing-only browser patient receptionist at `/patient` inside `apps/supervisor-dashboard` is strictly gated off in production builds and when `APP_ENV=production`.)*

---

## C. Core Capabilities

### Implemented (Verified in Source & Tests)

- **FastAPI Modular Monolith (`backend/app/`):** Implements all 74 operations declared in [`contracts/openapi.yaml`](contracts/openapi.yaml), with JWT issuer/audience/scope enforcement, tenant header isolation, `Idempotency-Key` replay/conflict protection, append-only `audit_logs`, telephony webhooks/transfer endpoints, HIS/FHIR readiness, and messaging webhooks/preferences.
- **PostgreSQL 16 + Alembic Migrations:** Domain tables including `realtime_events`, `knowledge_chunks`, and `telephony_events` managed via `0001_initial_schema`, `0002_realtime_events`, `0003_rag_knowledge_chunks`, and `0004_phase15_17_integrations`.
- **Deterministic Clinical Safety Engine (`backend/app/safety/`, `data/safety_rules.json`):** LLM-independent red-flag, chest-pain, distress, verification-lockout, and human-request detection across EN, HI, KN, Hinglish, and Kanglish.
- **Hybrid Hospital Knowledge RAG (`backend/app/knowledge/`):** Safe TXT/Markdown ingestion, 5-state supervisor approval lifecycle (`UPLOADED`, `PENDING_APPROVAL`, `APPROVED`, `REJECTED`, `ARCHIVED`), heading/paragraph semantic chunking, local quantized CPU ONNX embeddings (`Xenova/multilingual-e5-small`, 384-dim), hybrid keyword + cosine retrieval with `KeywordApprovedKnowledgeAdapter` fallback, and prompt-injection defense boundaries.
- **Voice Agent LiveKit Runtime (`voice_agent/`):** `LiveKit Agents 1.9.1` `AgentSession` integration (`create_livekit_session_bundle`, `SafetyGatedANVAYAAgent`) wired to local **faster-whisper** STT, loopback **Ollama** (`qwen2.5:1.5b`) LLM, **Windows SAPI** (`pyttsx3`) TTS, `OpenAPIBackendAdapter` (with citation-rich `lookup_hospital_knowledge()`), and non-PHI `[REDACTED]` structured logging.
- **Spoken Booking Confirmation Gate (`voice_agent/anvaya_voice/tools.py`):** Binds backend-derived slot/appointment fingerprints, dispatches deterministic spoken summaries via `session.say`, verifies playback completion (`SpeechHandle.add_done_callback`), and rejects interrupted, negative, ambiguous, mutated, or replayed confirmations.
- **Supervisor Dashboard (`apps/supervisor-dashboard/`):** React 19 + TypeScript UI with Demo Mode (`MockSupervisorAdapter`) and Live Mode (`LiveSupervisorAdapter` + `SSE` `/api/v1/events/stream` reconnection with `Last-Event-ID`), escalation claim/resolve controls, appointments availability view, **Knowledge Base** ingestion/review/query panel, audit viewer, and analytics.
- **Automated Evaluation Harness (`evaluation/`):** 52-scenario dialogue/safety suite plus a 12-query multilingual hybrid RAG benchmark (`evaluation/runners/run_rag_evaluation.py`).

### Partially Implemented

- **Hospital Operations, HIS/EMR & Patient Messaging Adapters (`backend/app/his/`, `backend/app/notifications/`):** Includes `LocalDatabaseHISAdapter` (`mock_his`), HTTP `FhirR4HISAdapter` (Patient, PractitionerRole, HealthcareService, Slot, Appointment, Encounter), `WhatsAppCloudApiProvider` (Meta Graph API v21.0), `SmsGatewayProvider`, `EmailGatewayProvider`, consent/opt-out endpoints, delivery webhooks, and post-commit appointment triggers. Live external hospital FHIR servers and Meta WhatsApp / SMS / Email gateways are **unconfigured locally** until organization credentials & approved templates are supplied.
- **PostgreSQL `pgvector` Native Index:** Document ingestion, semantic chunking, 384-dim local ONNX vector generation, PostgreSQL `knowledge_chunks` storage, and NumPy cosine similarity over pre-filtered approved chunks are live; native PostgreSQL `pgvector` `<=>` HNSW indexing is **not active** on stock `postgres:16-alpine` (where the `vector` extension is unavailable) and automatically awaits `pgvector/pgvector:pg16`.
- **PDF Ingestion & Multilingual Voice Synthesis:** Only TXT and Markdown document ingestion are enabled (PDF uploads fail cleanly because no PDF parser library is installed); English SAPI synthesis works natively on Windows while Hindi/Kannada SAPI synthesis requires host OS voice packs.

### Planned / Not Yet Configured

- **Live SIP / PSTN Telephony:** LiveKit Cloud SIP inbound trunk provisioning, dispatch rules, hospital DID routing, and physical Jio/PBX call transfer execution (`pstn_ready = False`).
- **Native `pgvector` HNSW Extension Activation:** Running PostgreSQL with the `vector` extension (`pgvector/pgvector:pg16`) and applying `CREATE EXTENSION IF NOT EXISTS vector`.
- **Production External Integrations:** Live SMS/WhatsApp OTP & reminder gateways, PDF parser dependency if PDFs are needed, and live hospital HIS/EMR HL7/FHIR connectors.

### Phase 18 Verification Status (2026-12-04)

- Local backend, voice-agent, dashboard, and synthetic Phase 15-17 integration tests passed; the backend regression suite used isolated temporary SQLite because Docker/PostgreSQL was unavailable. PostgreSQL migration application, schema parity, and PostgreSQL-specific tests remain unverified.
- Telephony, FHIR/HIS, WhatsApp, SMS, and email have **no live integration verification**. Current mode is `local_sim` / `mock_his` / mock messaging; partial LiveKit credential presence does not establish connectivity, and SIP trunk/dispatch configuration is absent.
- The LiveKit adapter now fails closed for provider dispatch/transfer actions that it does not implement. The dashboard labels configuration separately from unverified connectivity.
- The 52-case local dialogue/safety evaluation passed. Phase 18.1 added a lexical-support guard for multi-term vector retrieval; the latest RAG benchmark passed **12/12**, including rejection of the prior irrelevant MRI/pet query. Voice Ruff import-order findings were fixed without weakening lint rules.
- The latest local suites passed: backend **69 passed, 1 PostgreSQL-only test skipped**, voice **89 passed**, dashboard **16 Vitest tests and 19 Playwright tests**. PostgreSQL remains unavailable and unverified; no live provider integration is verified.
- The internal `/patient` simulator and route-intercepted browser E2E tests are not evidence of a production patient portal or live backend connection.

See [`docs/production/PHASE_18_VERIFICATION_REPORT.md`](docs/production/PHASE_18_VERIFICATION_REPORT.md) for exact commands, results, limitations, and next steps.

---

## D. System Architecture

```mermaid
flowchart LR
    Caller["Patient Telephone Call<br/>(No App Needed)"] -->|"PSTN / SIP<br/>(Unconfigured Locally)"| SIP["Telephony / SIP Trunk<br/>[Planned]"]
    SIP -->|"WebRTC / Audio"| LK["LiveKit Agents 1.9.1<br/>(AgentSession)"]
    LK --> STT["STT<br/>(faster-whisper)"]
    STT --> Orch["Conversation Orchestration<br/>(SafetyGatedANVAYAAgent)"]
    Orch -->|"Hospital FAQ Tool"| RAG["Hybrid Knowledge RAG<br/>(Keyword + ONNX Vector / pgvector Opt.)"]
    Orch -->|"Before LLM Generation"| Safety["Deterministic Safety<br/>& Backend Checks"]
    Orch --> LLM["LLM<br/>(Local Ollama qwen2.5:1.5b / Gemini Opt.)"]
    LLM -->|"Confirmed Tool Calls"| Safety
    Safety --> DB[("PostgreSQL 16<br/>(Authoritative SoR)")]
    Orch --> TTS["TTS<br/>(Windows SAPI)"]
    TTS --> LK
    LK -->|"Spoken Response"| Caller

    DB -->|"REST + SSE<br/>/api/v1/events/stream"| Dash["React Supervisor Dashboard"]
    Staff["Hospital Reception / Triage Staff"] --> Dash
```

For historical milestone design notes and state transitions, see [`docs/architecture.md`](docs/architecture.md) and [`docs/production/phase-13-2-livekit-runtime-integration.md`](docs/production/phase-13-2-livekit-runtime-integration.md).

---

## E. RAG Architecture

| Layer | Current Status | Details in Repository |
| :--- | :--- | :--- |
| **Knowledge Storage & Lifecycle** | **Implemented** | [`KnowledgeDocument` & `KnowledgeChunk`](backend/app/models/knowledge.py) tables (`knowledge_documents`, `knowledge_chunks`) migrated via `0003_rag_knowledge_chunks`. Enforces 5-state lifecycle (`UPLOADED`, `PENDING_APPROVAL`, `APPROVED`, `REJECTED`, `ARCHIVED`), version increments on re-ingestion, SHA-256 duplicate protection, and TXT/Markdown validation (`.pdf` fails explicitly with `UNSUPPORTED_DOCUMENT_FORMAT`). |
| **Semantic Chunking** | **Implemented** | [`chunk_document_text`](backend/app/knowledge/chunking.py) splits normalized text on Markdown headings (`#`–`###`), page markers (`--- Page N ---`), and paragraph boundaries with configurable size (`700` chars) and overlap (`120` chars, never bleeding across headings), assigning deterministic UUIDv5 chunk IDs. |
| **Local-First Embeddings** | **Implemented (Local ONNX Ready)** | [`LocalOnnxEmbeddingProvider`](backend/app/knowledge/embeddings.py) runs quantized CPU `Xenova/multilingual-e5-small` (`onnx/model_int8.onnx`, ~113 MB, `384`-dim) via `onnxruntime` + `tokenizers` (`local_files_only=True` at runtime; downloaded explicitly via `python -m app.knowledge.cli download-model`), with loopback `OllamaEmbeddingProvider` support and model-version/dimension guards. |
| **PostgreSQL Vector Search (`pgvector`)** | **Partial (NumPy Cosine Active; `pgvector` Blocked on Host Image)** | [`inspect_pgvector_status`](backend/app/knowledge/pgvector_support.py) checks `pg_available_extensions`. On `postgres:16-alpine` (where `vector` extension is absent), vector search computes exact normalized NumPy cosine similarity over pre-filtered PostgreSQL `knowledge_chunks.embedding` rows; switching to `pgvector/pgvector:pg16` + running `get_pgvector_activation_sql()` activates native `pgvector` ANN indexes cleanly. |
| **Hybrid Retrieval & Keyword Fallback** | **Implemented & Integrated** | [`HybridApprovedKnowledgeAdapter`](backend/app/knowledge/service.py) combines calibrated E5 cosine + weighted keyword overlap strictly over `is_approved = True` AND `status = APPROVED` hospital/branch-scoped chunks, preserves `KeywordApprovedKnowledgeAdapter` fallback if embeddings are disabled/unavailable, emits `KNOWLEDGE_QUERIED` audit logs, and returns citations (`title`, `section_heading`, `page_number`). |
| **Prompt-Injection Defense & Context Grounding** | **Implemented & Integrated** | [`prompt_defense.py`](backend/app/knowledge/prompt_defense.py) detects override patterns, strips control/`<system>` tags, frames snippets in `[UNTRUSTED_HOSPITAL_DOCUMENT_EXCERPTS — DATA_ONLY]`, and integrates with `OpenAPIBackendAdapter.lookup_knowledge()` and `lookup_hospital_knowledge()` (`DO_NOT_FABRICATE` on misses). |
| **Patient Data Authorization** | **Implemented (Deterministic SQL)** | Patient profiles, appointments, billing, queue tokens, and report statuses are retrieved strictly from deterministic REST/SQL endpoints gated by `X-Verification-Token` + `X-Hospital-ID`—never via embeddings or unverified LLM context. |

---

## F. Technology Stack

| Area | Stack Verified in Workspace |
| :--- | :--- |
| **Frontend** | React `^19.0.0`, TypeScript `^5.7.2` (strict), Vite `^6.0.7`, `openapi-fetch` `^0.17.0`, `openapi-typescript` `^7.13.0` |
| **Backend** | Python `3.12`, FastAPI `>=0.115.0`, Pydantic v2 (`>=2.9.0`), `pydantic-settings`, Uvicorn, `pyjwt` (`>=2.9.0`), `httpx`, `tzdata` |
| **Database & Migrations** | PostgreSQL `16-alpine` (`docker-compose.yml`), SQLAlchemy `>=2.0.36` async, `asyncpg` `>=0.30.0`, Alembic `>=1.14.0` |
| **Voice & Telephony** | `livekit-agents==1.9.1`, `livekit==1.2.1`, `livekit-plugins-silero==1.9.1`, `httpx2==2.16.2`, `attrs` |
| **Local AI & Speech** | Ollama (`qwen2.5:1.5b` loopback), `faster-whisper==1.2.1` (`ctranslate2==4.9.1`), `pyttsx3==2.99` (Windows SAPI), optional `google-genai` / Deepgram / Cartesia extras |
| **Retrieval & Contracts** | Approved SQL keyword retrieval (`KnowledgeRetrieverPort`), OpenAPI 3.0.3 ([`contracts/openapi.yaml`](contracts/openapi.yaml)), `openapi-spec-validator` |
| **Testing & Quality** | `pytest`, `pytest-asyncio`, `aiosqlite`, `ruff`, `mypy`, Vitest `^5.1.2`, Playwright `^1.65.1`, ESLint `^10.16.0` |
| **Infrastructure** | Docker Compose (`anvaya-postgres` on `127.0.0.1:5432`), GitHub Actions PostgreSQL CI ([`.github/workflows/backend-ci.yml`](.github/workflows/backend-ci.yml)) |

---

## G. Repository Structure

```text
ANVAYA/
├── .env.example                      # Root configuration template (never commit .env)
├── .github/workflows/backend-ci.yml  # PostgreSQL 16 backend CI pipeline
├── .gitignore                        # Excludes .env*, .venv, node_modules, logs, build artifacts
├── docker-compose.yml                # Local PostgreSQL 16 service definition
├── README.md
├── apps/
│   └── supervisor-dashboard/         # React + TypeScript Supervisor UI & Vitest/Playwright suites
├── backend/                          # FastAPI modular monolith, Alembic migrations, seed & pytest suite
├── contracts/
│   └── openapi.yaml                  # Authoritative OpenAPI 3.0.3 contract
├── data/
│   ├── safety_rules.json             # Deterministic EN/HI/KN/Hinglish/Kanglish clinical triage rules
│   └── README.md
├── docs/                             # Architecture guides, runbooks & Phase 1–13.3 production reports
│   └── production/
├── evaluation/                       # 52-scenario mock dialogue & safety evaluation suite
└── voice_agent/                      # Canonical LiveKit Agents 1.9.1 voice runtime, adapters & tests
```

*(Excluded above: virtual environments `.venv/`, `node_modules/`, build artifacts `dist/`, caches, `.env` secrets, and generated `voice_agent/anvaya_voice/backend/generated/` OpenAPI client stubs.)*

---

## H. Getting Started (Windows PowerShell)

### 1. Prerequisites
- **Python 3.12** (`py -3.12`)
- **Node.js 20+** and `npm`
- **Docker Desktop** (for PostgreSQL `16-alpine`)
- **Ollama** (optional for local CPU LLM inference: `ollama pull qwen2.5:1.5b`)

### 2. Environment Setup
Create git-ignored environment files from templates and generate a cryptographically random local `JWT_SECRET_KEY`:

```powershell
C:\ANVAYA\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

```powershell
cd C:\ANVAYA
Copy-Item .env.example .env
Copy-Item voice_agent\.env.example voice_agent\.env
Copy-Item apps\supervisor-dashboard\.env.example apps\supervisor-dashboard\.env.local
```

### 3. Virtual Environments & Dependencies

```powershell
# Backend
cd C:\ANVAYA\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# Voice Agent (LiveKit + local faster-whisper/pyttsx3 + dev)
cd C:\ANVAYA\voice_agent
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[livekit,local-voice,dev]"

# Supervisor Dashboard
cd C:\ANVAYA\apps\supervisor-dashboard
npm install
```

### 4. Start PostgreSQL, Migrate & Seed Demo Data

```powershell
cd C:\ANVAYA
docker compose up -d postgres

cd C:\ANVAYA\backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
# Explicit one-time local ONNX embedding model download (~129 MB) & chunk backfill:
.\.venv\Scripts\python.exe -m app.knowledge.cli download-model
.\.venv\Scripts\python.exe -m app.knowledge.cli backfill
```

### 5. Run Local Development Services

- **Backend API (`http://127.0.0.1:8000`):**
  ```powershell
  cd C:\ANVAYA\backend
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
  ```
- **Supervisor Dashboard (`http://127.0.0.1:5173`):**
  ```powershell
  cd C:\ANVAYA\apps\supervisor-dashboard
  npm run dev
  ```
- **Voice Agent Local Pipeline Smoke Check (Whisper + Loopback Ollama + SAPI):**
  ```powershell
  cd C:\ANVAYA\voice_agent
  .\.venv\Scripts\python.exe scripts\run_local_pipeline_smoke.py --run-local
  ```

---

## I. Environment Variables

All defaults live in [`.env.example`](.env.example), [`voice_agent/.env.example`](voice_agent/.env.example), and [`apps/supervisor-dashboard/.env.example`](apps/supervisor-dashboard/.env.example). Never commit `.env` or real secrets.

### Required for Live Local Stack
| Variable | Scope | Purpose |
| :--- | :--- | :--- |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL` | Root / Backend | PostgreSQL connection credentials and async SQLAlchemy URL |
| `JWT_SECRET_KEY` | Root / Backend | HS256 signing key (`>=32` bytes recommended) |
| `CORS_ALLOWED_ORIGINS` | Root / Backend | Allowed browser dashboard origins (e.g. `http://localhost:5173,http://127.0.0.1:5173`) |
| `VITE_ANVAYA_DASHBOARD_MODE` | Dashboard | `demo_mock` (synthetic data) or `live` (FastAPI + SSE) |
| `VITE_ANVAYA_API_BASE_URL` | Dashboard | Backend API base URL (`http://127.0.0.1:8000/api/v1`) |
| `VITE_ANVAYA_HOSPITAL_ID`, `VITE_ANVAYA_SUPERVISOR_JWT` | Dashboard | Tenant UUID and short-lived supervisor JWT (`backend/scripts/mint_dev_token.py`) |

### Optional / Runtime Mode Specific
| Variable | Scope | Purpose |
| :--- | :--- | :--- |
| `APP_ENV`, `RECEPTIONIST_DEMO_OTP_ENABLED` | Backend | Rejects internal receptionist/demo OTP automatically when `APP_ENV=production` |
| `LOCAL_LLM_BASE_URL`, `LOCAL_LLM_MODEL`, `LOCAL_STT_MODEL` | Backend | Loopback Ollama & `faster-whisper` local configuration |
| `ANVAYA_MODE`, `ANVAYA_BACKEND_MODE`, `ANVAYA_SERVICE_JWT_SECRET` | Voice Agent | Switches `local_mock` vs `livekit` and `mock` vs `live` OpenAPI backend |
| `ANVAYA_LLM_PROVIDER`, `ANVAYA_STT_PROVIDER`, `ANVAYA_TTS_PROVIDER` | Voice Agent | Selects `ollama`/`gemini`/`mock`, `faster_whisper`/cloud/`mock`, `windows_sapi`/cloud/`mock` |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `LIVEKIT_SIP_*` | Voice Agent | External LiveKit room & SIP credentials (unconfigured for local verification) |
| `GEMINI_API_KEY`, `DEEPGRAM_API_KEY`, `CARTESIA_API_KEY`, `ELEVENLABS_API_KEY` | Voice Agent | Optional cloud AI/speech credentials |
| `VITE_ANVAYA_ENABLE_PATIENT_SIMULATOR` | Dashboard | Build flag enabling internal `/patient` route during dev only |

---

## J. Testing and Verification

```powershell
# Backend static checks & tests (isolated SQLite by default, or PostgreSQL when TEST_DATABASE_URL is set)
cd C:\ANVAYA\backend
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m ruff check app
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest -q

# Voice Agent checks & tests
cd C:\ANVAYA\voice_agent
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q anvaya_voice tests
.\.venv\Scripts\python.exe -m ruff check --config pyproject.toml . ../evaluation
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\run_local_pipeline_smoke.py --run-local

# Supervisor Dashboard checks, unit tests, production build & Playwright E2E
cd C:\ANVAYA\apps\supervisor-dashboard
npm run lint
npm test -- --run
npm run build
npm run test:e2e

# Automated 52-scenario mock safety & dialogue evaluation
cd C:\ANVAYA
.\backend\.venv\Scripts\python.exe evaluation/runners/run_evaluation.py
.\backend\.venv\Scripts\python.exe evaluation/runners/run_rag_evaluation.py
```

---

## K. Security and Privacy

- **Strict PHI Access Gate:** Patient records, appointment lists, billing, and report statuses require a call-bound `X-Verification-Token` issued after hospital-approved OTP verification. Inbound caller ID is never treated as proof of identity.
- **Explicit Confirmation & Idempotency:** Slot bookings, reschedules, and cancellations enforce `explicit_confirmation: true`, `Idempotency-Key` duplicate/conflict detection, atomic row locking (`SELECT ... FOR UPDATE`), immutable payload fingerprinting, and completed spoken confirmation playback verification (`SpeechHandle.add_done_callback`).
- **Deterministic Clinical Safety:** Emergency triage runs deterministically before LLM calls via backend safety rules (`data/safety_rules.json`) and cannot be overridden by prompts or RAG content.
- **Role & Tenant Isolation:** Service JWTs are scoped to `anvaya-voice-agent` and lack `supervisor:*` scopes; every request validates `X-Hospital-ID` and `X-Branch-ID` boundaries.
- **Non-PHI Log Redaction:** Both backend logging (`app/core/logging.py`) and voice structured logs (`anvaya_voice/logging_utils.py`) redact tokens, secrets, passwords, OTPs, transcripts, utterances, names, phones, and emails (`[REDACTED]`).
- **RAG Grounding Controls:** Knowledge queries filter strictly on `hospital_id`, `branch_id`, and `is_approved = True`, enforce `DO_NOT_FABRICATE` on misses, and emit immutable `KNOWLEDGE_QUERIED` audit records.

---

## L. Current Limitations

- **Telephony / SIP / PSTN:** Inbound LiveKit SIP trunks, dispatch rules, hospital fallback DID provisioning, and Jio/PBX warm call transfer hardware integration are not configured or tested against live carrier networks.
- **Indic TTS on Windows Hosts:** `WindowsSapiTTSProvider` fails honestly when Hindi (`hi`) or Kannada (`kn`) SAPI voices are not installed on the host OS; no synthetic English fallback is substituted.
- **Notification & HIS Providers:** Outbound SMS/WhatsApp/Email gateways and hospital HIS/EMR integrations run through DB-backed mock adapters (`notification_provider_mode=mock`, `hospital_adapter_mode=mock_his`).
- **RAG Semantic Search Index:** Quantized ONNX embeddings (`Xenova/multilingual-e5-small`) and exact NumPy cosine retrieval over PostgreSQL chunks work out of the box, while native PostgreSQL `pgvector` HNSW indexing requires running a `pgvector/pgvector:pg16` Postgres image (stock `postgres:16-alpine` lacks the `vector` extension).
- **PDF Ingestion:** Only UTF-8 `.txt` and `.md` policy documents are ingested cleanly; `.pdf` uploads fail explicitly unless a PDF parser dependency is added.

---

## M. Roadmap

1. Provision and test LiveKit SIP inbound trunks, dispatch rules, fallback hospital DID, and PBX transfer flows.
2. Implement `pgvector` embeddings, chunking, and hospital policy ingestion behind `KnowledgeRetrieverPort`.
3. Add offline Indic neural TTS (e.g., Coqui/Piper) or host Indic SAPI voice provisioning for production Hindi/Kannada voice output.
4. Connect production SMS/WhatsApp OTP providers and HL7/FHIR hospital adapters behind existing service boundaries.
5. Expand CI workflows beyond `backend` to run `voice_agent` and `apps/supervisor-dashboard` checks cleanly on pull requests.

---

## N. Contributing and Documentation Index

### Key Documentation
- [`docs/architecture.md`](docs/architecture.md) — Core modular monolith design and 15-state journey specification
- [`docs/api-contracts.md`](docs/api-contracts.md) — Endpoint specifications and OpenAPI mapping
- [`docs/single-laptop-runbook.md`](docs/single-laptop-runbook.md) & [`docs/final-demo-runbook.md`](docs/final-demo-runbook.md) — Developer startup and demo runbooks
- [`docs/production/MASTER-PRODUCTION-READINESS-REPORT.md`](docs/production/MASTER-PRODUCTION-READINESS-REPORT.md) — Cumulative Phase 1–13.3 readiness ledger
- [`docs/production/phase-13-2-livekit-runtime-integration.md`](docs/production/phase-13-2-livekit-runtime-integration.md) — Phase 13.2 LiveKit local runtime integration report
- [`docs/production/phase-13-3-codebase-cleanup.md`](docs/production/phase-13-3-codebase-cleanup.md) — Phase 13.3 cleanup, hygiene, and RAG audit report
- [`docs/production/phase-14-rag-implementation.md`](docs/production/phase-14-rag-implementation.md) — Phase 14 production-grade RAG, chunking, local ONNX embeddings & evaluation report
- [`docs/production/phase-15-17-real-world-integrations.md`](docs/production/phase-15-17-real-world-integrations.md) — Phase 15–17 Telephony, HIS/EMR (FHIR R4), and Patient Messaging (WhatsApp Cloud API / SMS / Email) integrations report

### Contributing Guidelines
- Keep `.env` files, real JWT secrets, bearer tokens, and real patient PHI out of version control and logs.
- Treat `contracts/openapi.yaml` as authoritative—regenerate typed frontend (`npm run generate:api`) and voice (`openapi_adapter.py`) clients whenever contracts change.
- Run Ruff, Mypy, pytest, ESLint, Vitest, Vite build, and Playwright checks before proposing changes.

### License
This repository currently has **no published license**. All rights remain with the repository authors until a license is explicitly added.
