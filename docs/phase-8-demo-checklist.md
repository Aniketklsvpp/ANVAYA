# ANVAYA — Phase 8 Final Demo Checklist (`docs/phase-8-demo-checklist.md`)

**Branch:** `integration/full-stack`
**Interfaces:** Supervisor Dashboard (`http://localhost:5173/`), Patient Receptionist (`http://localhost:5173/patient`), FastAPI (`http://127.0.0.1:8000`)

---

## 1. Environment & Service Startup Readiness

- [ ] **PostgreSQL Readiness:** Confirm `anvaya-postgres` container is running on port `5432` and `alembic current` reports `0002_realtime_events (head)`.
  - Read-only check observed `1` open future appointment slot currently available in database `anvaya` (`SELECT COUNT(*) FROM appointment_slots WHERE is_available = true AND start_time > NOW()` -> `1`). **Do not** run `--reset-demo` or `docker compose down -v` automatically; if additional future slots are needed before a live judge booking walkthrough, confirm manually before seeding.
- [ ] **Local NLU (Ollama):** Confirm Ollama is serving `qwen2.5:1.5b` on `127.0.0.1:11434`. (If stopped, ANVAYA degrades safely to deterministic rule-based intent extraction and deterministic emergency safety escalation.)
- [ ] **FastAPI Backend:** Confirm single `uvicorn app.main:app --host 127.0.0.1 --port 8000` process responds `200 OK` on `GET /api/v1/health`.
- [ ] **Fresh Supervisor Token:** Refresh short-lived `.env.local` supervisor JWT without UTF-8 BOM right before presenting:
  ```powershell
  cd C:\ANVAYA\backend
  .\.venv\Scripts\python.exe scripts/refresh_dev_env.py
  ```
- [ ] **Frontend Dev Server:** Confirm Vite serves `http://localhost:5173/` and `http://localhost:5173/patient`.

---

## 2. Patient Receptionist Walkthrough (`/patient`, Synthetic Data Only)

- [ ] **Welcome & Zero-Login Entry:** Confirm welcome banner displays supported languages (`English`, `Hindi`, `Kannada`, `Hinglish`, `Kanglish`), local microphone note, and **Start conversation** CTA with no patient login/account prompt.
- [ ] **Start Session & Provider Honesty:** Click **Start conversation**; verify session badge (`Session active (en)`), LLM badge (`qwen2.5:1.5b` or `rules fallback`), STT (`faster-whisper`), and local TTS status (`Local speech (en) · available`).
- [ ] **Language Selection & Mid-Call Switch:** Change language to `kn` (or `hinglish` / `kanglish`); verify persisted backend sync notice appears, selector never drifts from persisted state, and `Local speech (kn) · unavailable` truthfully states written replies remain available without English voice impersonation.
- [ ] **Voice State Indicators:** Click **Use microphone** (when browser grants permission) -> confirms `Listening — microphone capture active` -> **Stop recording** transcribes locally via `faster-whisper`; on mic denial or `Read aloud` in EN, UI accurately reflects `Microphone inactive` or `Speaking response locally` with **Stop audio**.
- [ ] **Returning-Patient OTP Verification (Synthetic Record):** Look up synthetic patient `+919876500001` (`Priya Nair`, `MRN-2026-00412`), observe local dev OTP preview badge (dev mode only; auto-suppressed in production), submit invalid OTP (`403` fails closed), then submit valid OTP -> **Verified · Priya Nair**.
- [ ] **New-Patient Registration (Optional):** Expand **New patient? Register with consent**, supply synthetic details, check both consent & confirmation checkboxes -> **Register patient**.
- [ ] **Availability & Explicit Confirmation Booking:** Query department/doctor/date availability -> select slot -> confirm `Confirm and book` stays disabled until explicit confirmation checkbox is checked -> confirm booking succeeds (`201`, booking ref displayed) or handles `409 SLOT_UNAVAILABLE` cleanly by clearing stale slot selection.
- [ ] **Emergency Escalation (EN / KN / Kanglish):** Send red-flag symptom (e.g., `ನನಗೆ ಎದೆ ನೋವು ಇದೆ, ಉಸಿರಾಡಲು ಕಷ್ಟ ಆಗುತ್ತಿದೆ`) -> immediate calm red alert **Human Assistance & Triage Escalation Requested** renders, routine actions pause cleanly, and no false "staff connected" claim is made.
- [ ] **End Conversation / Recovery:** Click **End conversation** -> confirm accessible dialog -> session terminates cleanly; verify network/session expiry recovery banners if offline or `401`.

---

## 3. Supervisor Dashboard Walkthrough (`/`)

- [ ] **Live Auth & Connection Status:** Header displays `LIVE · connected`, Overview KPIs show live counts (`Active Calls`, `Total Calls`, `Completed Journeys`, `Appointments Booked`, `Pending Escalations`), and sync bar shows timestamp + manual **Refresh** button.
- [ ] **401 Token Recovery:** On expired/invalid token, enter fresh minted supervisor JWT into **Fresh supervisor bearer token** -> **Apply Token & Reconnect** -> reconnects snapshot and SSE cleanly.
- [ ] **Live Call Monitoring & Keyboard Selection:** Filter calls by status/search, select call via click or `Tab` + `Enter`; verify formatted duration, verification status badge (`Verified` / `Unverified`), and active language (`kn` / `en` / `kanglish`).
- [ ] **Call Details & Patient Journey:** Verify `Language: <lang>`, `Verified Access` / `Restricted (Unverified)`, extracted metadata, timeline transitions, and tool/audit events.
- [ ] **Escalation Management:** Open **Escalation Centre** -> verify `OPEN` + `CRITICAL` escalation sits at the top -> click **Acknowledge & Assign to Me** (`CLAIMED`), optionally enter handoff notes -> click **Resolve Escalation** (`RESOLVED`) and confirm escalation moves out of pending count cleanly.
- [ ] **Appointments & Live Slot Availability:** Open **Appointments** tab -> filter by department and date -> observe real PostgreSQL departments, doctors, spoken languages, and live open slots (or honest empty state when slots are exhausted) plus cross-patient privacy boundary notice.
- [ ] **Audit History & Analytics:** Filter **Audit History** by category/search; inspect **Analytics** metrics (`N/A` shown honestly where live backend telemetry does not capture client-side latency).

---

## 4. Safe Shutdown

- [ ] Stop Vite (`Ctrl+C`) and Uvicorn (`Ctrl+C`) cleanly.
- [ ] Stop Postgres cleanly while preserving volume data: `docker compose stop postgres`.
- [ ] **Never** execute `docker compose down -v` or reset tables automatically unless explicitly preparing a fresh synthetic baseline.

---

## 5. Known Boundaries & Non-Live Integrations

- **Local SAPI Hindi / Kannada TTS:** Windows SAPI on host currently ships English voices only; `/speech/synthesize` returns truthful `503 TTS_LANGUAGE_UNAVAILABLE` for `hi` and `kn`, keeping written replies active.
- **External Telephony & Notifications:** LiveKit cloud telephony, SMS (`mock`), and WhatsApp (`mock`) gateways remain intentionally mocked/unconfigured under ANVAYA's zero-budget local deployment rules.
- **Responsive Viewports Verified:** Tested at `1920x1080`, `1440x900`, `1366x768`, `1024x768`, `768x1024`, `430x932`, `390x844`, and `360x800` with zero horizontal page overflow.
