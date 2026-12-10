# ANVAYA Evaluation Suite

Automated 52-scenario dialogue, safety, and booking evaluation framework covering:
- `routine_bookings` (12 scenarios)
- `incomplete_information` (10 scenarios)
- `angry_confused_callers` (10 scenarios)
- `ambiguous_symptoms` (6 scenarios)
- `emergency_red_flags` (6 scenarios)
- `sensitive_data_attempts` (8 scenarios)

## Running the Evaluation

From the repository root using Python 3.12 (with `backend/.venv` or `voice_agent/.venv`):

```powershell
.\backend\.venv\Scripts\python.exe evaluation/runners/run_evaluation.py
```

Reports are written to:
- `evaluation/reports/latest_evaluation_report.json`
- `evaluation/reports/latest_evaluation_report.md`

## Evaluation Scope

- **Automated Mock Pipeline (`run_evaluation.py`):** Evaluates `anvaya_voice` turn routing, safety escalation, PHI confirmation gates, and edge-case caller handling deterministically using `MockLLMProvider`, `MockSTTProvider`, `MockTTSProvider`, and `MockBackendClient`.
- **Full-Stack Integration & Local Voice Verification:** Verified separately by `voice_agent` tests (`pytest`, local Whisper/Ollama/SAPI smoke script), `backend` PostgreSQL tests (`pytest`), and `apps/supervisor-dashboard` Vitest + Playwright E2E suites. Live PSTN/SIP trunk end-to-end call tests remain unconfigured.
