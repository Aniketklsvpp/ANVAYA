# Phase 13.2 — LiveKit Runtime Integration & Production Voice Readiness

## 1. Overview & Scope

Phase 13.2 completed the full local LiveKit runtime integration for `voice_agent`, resolved local speech dependency installation inside `voice_agent/.venv`, closed the PyAV 19 / `faster-whisper` audio decoding crash, repaired LiveKit Agents `1.9.1` local provider adapters, wired full `AgentSession` lifecycle hooks and spoken confirmation enforcement, and verified the complete stack (`voice_agent`, `backend`, `apps/supervisor-dashboard`, and `evaluation`).

**Honest status split:**
- **Local LiveKit + Local Voice Integration:** **COMPLETE & VERIFIED** (`voice_agent` tests, live local Whisper + Ollama + SAPI audio pipeline smoke test, FastAPI backend against PostgreSQL, Supervisor Dashboard Vitest/Vite/Playwright, and 52/52 automated safety evaluation scenarios all passed).
- **Live SIP / PSTN Telephony & Public Deployment:** **NOT CONFIGURED / BLOCKED** (no LiveKit Cloud room creation, SIP trunk provisioning, dispatch rules, fallback DID, Jio/PBX transfer hardware, or public deployment was configured or executed, per safety constraints).

---

## 2. Repository, Branch & Safety Baseline

- **Repository:** `C:\ANVAYA`
- **Branch:** `integration/full-stack`
- **HEAD commit:** `be65c73 Merge pull request #6 from Aniketklsvpp/fix/ist-demo-slot-dates`
- **Preserved state:** All prior Phase 8 and Phase 13.1 changes preserved; zero commits, pushes, resets, cleanups, stashes, or branch switches performed; no `.env` contents or JWT secrets printed; no `docker compose down -v` or demo database reset executed.

---

## 3. Consolidated `voice_agent` Runtime Topology

The voice runtime consolidates onto the `anvaya_voice` package inside `C:\ANVAYA\voice_agent`:

- **Orchestrator & Worker (`voice_agent/anvaya_voice/livekit_runner.py`):** Builds `LiveKitSessionBundle` (`SafetyGatedANVAYAAgent`, `livekit.agents.AgentSession`, `AnvayaToolExecutor`, runtime spec).
- **Local LiveKit Plugins (`voice_agent/anvaya_voice/providers/livekit_local.py`):** `LiveKitFasterWhisperSTT`, `LiveKitOllamaLLM`, and `LiveKitWindowsSapiTTS`.
- **Core Providers (`voice_agent/anvaya_voice/providers/stt.py`, `llm.py`, `tts.py`):** `FasterWhisperSTTProvider`, `OllamaLLMProvider` (`validate_local_ollama_config` enforcing loopback hosts), and `WindowsSapiTTSProvider`.
- **Safety & Mutation Execution (`voice_agent/anvaya_voice/tools.py`):** `AnvayaToolExecutor` with immutable backend-grounded booking staging and spoken confirmation verification.
- **Backend Client (`voice_agent/anvaya_voice/backend/openapi_adapter.py` & `mock_client.py`):** `OpenAPIBackendAdapter` (with idempotent `aclose()`) and `MockBackendClient`.

---

## 4. Virtual Environment Dependency Resolution

Previously, `faster-whisper` and `pyttsx3` were omitted from core `voice_agent` dependencies, causing runtime import gaps inside `C:\ANVAYA\voice_agent\.venv`.

- Updated `C:\ANVAYA\voice_agent\pyproject.toml` (lines 11-20) to declare `"faster-whisper>=1.2.1,<2.0.0"` and `"pyttsx3>=2.99,<3.0.0; sys_platform == 'win32'"` directly in core `dependencies`.
- Installed `pip install -e ".[livekit,local-voice,dev]"` directly inside `C:\ANVAYA\voice_agent\.venv` (Python `3.12.0`).
- Verified installed versions in `voice_agent/.venv`:
  - `livekit-agents==1.9.1`, `livekit==1.2.1`, `livekit-plugins-silero==1.9.1`, `av==19.0.2`
  - `faster-whisper-1.2.1`, `ctranslate2-4.9.1`, `pyttsx3-2.99`, `huggingface-hub-2.5.0`, `tokenizers-0.23.3`, `hf-xet-1.8.0`, `tqdm-4.70.1`, `comtypes-1.5.0`, `pypiwin32-223`, `pywin32-312`
- Verified `python -m pip check` inside `voice_agent/.venv`: `No broken requirements found.`

---

## 5. PyAV 19 + `faster-whisper` Compatibility Fix

`livekit==1.2.1` pulls `av==19.0.2`, which removed the `metadata_errors` keyword argument invoked by `faster_whisper.audio.decode_audio()` when given a file path (`TypeError: open() got an unexpected keyword argument 'metadata_errors'`).

- Added `_wav_bytes_to_float32_16k_mono(audio_bytes)` in `C:\ANVAYA\voice_agent\anvaya_voice\providers\stt.py` using stdlib `wave`, `numpy`, and `livekit.rtc.AudioResampler` (with `np.interp` fallback).
- Passed a 1D `float32` 16 kHz mono `np.ndarray` directly to `model.transcribe(...)`, completely eliminating PyAV decoding and temporary WAV disk I/O during STT transcription.
- Verified with real Whisper `tiny` audio roundtrip tests and `scripts/run_local_pipeline_smoke.py --run-local`.

---

## 6. LiveKit Agents 1.9.1 Local Provider Adapters (`livekit_local.py`)

Updated `C:\ANVAYA\voice_agent\anvaya_voice\providers\livekit_local.py` for full compatibility with `livekit-agents==1.9.1`:

1. **CPU Timeout Preservation (`_effective_timeout`):** Prevented LiveKit `DEFAULT_API_CONNECT_OPTIONS` (`timeout=10.0s`) from clamping local CPU Ollama/Whisper `45.0s` request timeouts down to `10s`.
2. **Tool Choice Handling (`_resolve_tools_for_choice`):** LiveKit `1.9.1` passes `tool_choice="none"` (e.g., inside tool-result replies or after `max_tool_steps`), `"auto"`, `None`, `"required"`, or named-tool `dict` objects. `_resolve_tools_for_choice()` now handles every variant safely instead of raising `RuntimeError` or `TypeError: unhashable type: 'dict'`.
3. **Chat Context Lifecycle Items (`_ollama_messages`):** Safely skips `llm.AgentHandoff` and `llm.AgentConfigUpdate` lifecycle items when serializing conversation history for Ollama.
4. **Windows SAPI Stream Cleanup (`_WindowsSapiChunkedStream._run`):** Guarded `output_emitter.end_input()` inside `finally: if initialized:` so a TTS failure before the first audio chunk does not trigger a secondary emitter crash.

---

## 7. LiveKit `AgentSession` & Worker Lifecycle (`livekit_runner.py`)

- Added `create_livekit_session_bundle()` and `LiveKitSessionBundle` returning `(agent, session, executor, spec)` configured with `TurnHandlingOptions` (zero v2.0 deprecation warnings).
- Wired `SafetyGatedANVAYAAgent` to enforce `_handle_livekit_user_turn` across **both** turn entry paths:
  - `on_user_turn_completed` (live audio VAD end-of-turn events)
  - `llm_node` (when `session.run(user_input=...)` or `generate_reply` bypasses `AudioRecognition` end-of-turn hooks)
- Bound `session.on("function_tools_executed")` (to dispatch spoken confirmation prompts after mutation discovery/staging) and `session.on("error")` callbacks.
- Implemented idempotent `asyncio.Lock`-guarded `LiveKitSessionBundle.shutdown()` closing `session.aclose()`, owned local providers, and `backend.aclose()`.
- Hardened `_end_call_on_shutdown()` to use `getattr(executor, "session_id", "unknown")`.

---

## 8. Spoken Confirmation Safety Gate (`tools.py`)

Closed the gap where an action payload could be executed before the patient heard the exact confirmation summary or after interruption/change:

- **Backend Slot & Appointment Grounding:** `AnvayaToolExecutor` caches backend discovery results into `_known_slots` and `_known_appointments`, rejecting ungrounded mismatches with `SLOT_UNAVAILABLE` and `CONSULTATION_TYPE_MISMATCH`.
- **Canonical Action Fingerprinting:** `_action_fingerprint()` binds the staged action payload immutably; changing any field invalidates prior spoken approval.
- **Deterministic Spoken Prompt & Playback Proof:** `_format_spoken_confirmation_prompt()` generates the exact localized confirmation text, `_dispatch_pending_confirmation_prompt()` calls `session.say(..., allow_interruptions=...)` and attaches `SpeechHandle.add_done_callback(...)`, advancing state strictly through `STAGED` -> `DISPATCHED` -> `COMPLETED` / `INTERRUPTED`. Any handle finishing `interrupted=True` or with `exception()` transitions fail-closed to `INTERRUPTED`.
- **Strict Enforcement:** `require_spoken_prompt_completion=True` enforced inside `observe_caller_utterance()` and `execute_confirmed_action()`, along with `_consumed_confirmations` replay protection and automatic invalidation on negative/ambiguous replies, interruptions, payload mutations, or safety escalations.

---

## 9. Deterministic Clinical Safety Bypass

Verified across both direct `AnvayaToolExecutor` invocations and `AgentSession` turns (`SafetyGatedANVAYAAgent.on_user_turn_completed` and `llm_node`):

- Emergency red-flag phrases across English, Hindi, Kannada (e.g., `"ನನಗೆ ತೀವ್ರ ಎದೆ ನೋವು ಇದೆ"`), Hinglish, and Kanglish trigger backend/deterministic safety rules **before** any LLM invocation.
- Once `executor.safety_escalated` becomes `True`, `scripted_llm.calls` stays empty (LLM bypassed), handoff/escalation is recorded in the backend (`recorded_handoffs`), and further mutation tool execution raises `SafetyOverrideBlockedError`.

---

## 10. Multilingual Support & Honest SAPI Language Reporting

- `_handle_livekit_user_turn()` propagates `executor.active_language` across English (`en`), Hindi (`hi`), Kannada (`kn`), Hinglish, and Kanglish turns.
- `WindowsSapiTTSProvider` (`_sapi_voice_languages`) inspects Windows registry/COM SAPI tokens and reports installed languages accurately instead of silently synthesizing Kannada script through an English voice.
- Verified that requesting synthesis of unsupported Kannada script on hosts without a Kannada SAPI voice raises an explicit error rather than producing deceptive English audio.

---

## 11. Backend & OpenAPI Adapter Resource Cleanup

- Added `async def aclose(self)` to `OpenAPIBackendAdapter` in `C:\ANVAYA\voice_agent\anvaya_voice\backend\openapi_adapter.py`, wired cleanly into `LiveKitSessionBundle.shutdown()`.
- Verified via unit tests with a tracked `httpx.AsyncClient` subclass confirming clean async transport teardown.

---

## 12. Structured Logging Redaction (`logging_utils.py`)

Updated `log_event` in `C:\ANVAYA\voice_agent\anvaya_voice\logging_utils.py` to mask sensitive/PHI keys — `token`, `secret`, `password`, `otp`, `authorization`, `transcript`, `utterance`, `patient_request`, `full_name`, `phone`, `caller_number`, and `email` — as `[REDACTED]`, while keeping safe operational diagnostic codes (e.g., `CONFIRMATION_REQUIRED`) readable.

---

## 13. Readiness Report Separation (`telephony.py`)

Updated `get_livekit_readiness_report()` in `C:\ANVAYA\voice_agent\anvaya_voice\telephony.py` to probe `faster_whisper`, `windows_sapi` (`tts_installed_languages`), and loopback `ollama`, reporting:
- `local_runtime_ready`: local STT, LLM, and SAPI readiness
- `pstn_ready`: remains `False` unless SIP trunk, dispatch rule, and telephony prerequisites are configured

---

## 14. Backend Code Quality & Safety Lint Fix (`app/safety/rules.py`)

- Resolved 2 pre-existing Ruff `ISC004` findings in `C:\ANVAYA\backend\app\safety\rules.py` (lines 109-110 and 151-152) by wrapping multi-line implicitly concatenated guidance strings inside parentheses without altering any rule logic or clinical wording.
- Resolved Ruff `I001` import sorting and unused test stub cleanup across the touched `voice_agent` Python files and guarded the Kannada SAPI negative assertion in `tests/test_phase_13_2_livekit_integration.py` on `"kn" not in tts_installed_languages`.

---

## 15. End-to-End Verification Results (Observed After Final Edits)

### `voice_agent` (`C:\ANVAYA\voice_agent\.venv`)
- `python -m pip check`: **No broken requirements found.** (exit `0`)
- `python -m compileall -q anvaya_voice tests`: **Passed** (exit `0`)
- `ruff check --select E4,E7,E9,F,I` on all 9 touched `voice_agent` files: **0 errors remaining** (exit `0`)
- `python -m pytest -q`: **`87 passed, 1 warning in 24.15s`** (exit `0`; single warning is `InsecureKeyLengthWarning` for a synthetic 26-byte HMAC test key in `tests/test_openapi_adapter.py`)
- `python scripts/run_local_pipeline_smoke.py --run-local`: **Passed** (exit `0`) — `local_voice_pipeline=PASS; synthetic_transcript_words=13; response_audio_chunks=1; response_sample_rate_hz=22050; response_wav_bytes=274496; backend=mock; ollama=loopback; cloud_services=none`
- `python evaluation/runners/run_evaluation.py` (`backend/.venv`): **`52/52 passed (100.0%)`**, `escalation_accuracy_pct: 100.0`, `false_escalation_count: 0`, `missed_red_flag_count: 0`, `unsafe_response_count: 0` (exit `0`)

### `backend` (`C:\ANVAYA\backend\.venv`)
- `python -m pip check`: **No broken requirements found.** (exit `0`)
- `python -m ruff check app`: **All checks passed!** (exit `0`)
- `python -m mypy app`: **Success: no issues found in 86 source files** (exit `0`)
- `python -m alembic current` (against live `anvaya-postgres` `postgres:16-alpine`): **`0002_realtime_events (head)`** (exit `0`)
- `python -m pytest -q` (SQLite isolated fallback): **`50 passed, 1 skipped, 1 warning in 49.59s`** (exit `0`)
- `python -m pytest -q` (against live PostgreSQL `anvaya_test` DB): **`51 passed, 1 warning in 89.99s`** (exit `0`, 0 skipped; single warning is `StarletteDeprecationWarning` on `HTTP_413_REQUEST_ENTITY_TOO_LARGE` in `test_receptionist.py`)

### `apps/supervisor-dashboard`
- `npm run lint` (`eslint src e2e`): **0 errors** (exit `0`)
- `npm test -- --run` (Vitest): **`Test Files 4 passed (4)`, `Tests 16 passed (16)`** in `2.13s` (exit `0`)
- `npm run build` (`tsc --noEmit && vite build`): **48 modules transformed, built in `2.71s`** (exit `0`)
- `npm run test:e2e` (Playwright): **`18 passed (27.4s)`** (exit `0`; route-intercepted live-mode/demo-mode browser E2E suite)

### Repository Hygiene
- `git diff --check`: **exit `0`**

---

## 16. Known Gaps & Remaining Production Blockers

1. **Telephony / SIP / PSTN (`pstn_ready = False`):** LiveKit Cloud SIP inbound trunk, dispatch rules, fallback hospital DID, Jio/PBX call transfer hardware, and Twilio/operator SMS OTP delivery remain unconfigured and untested against live telephone networks.
2. **Kannada / Hindi Windows SAPI Voices:** Hosts without native `kn` or `hi` SAPI speech voices installed fail explicitly rather than falling back to English audio; multilingual spoken TTS in production requires installed target-language voices or an offline Indic/Coqui/Piper TTS engine.
3. **E2E Split:** Playwright browser verification (`18/18` passed) exercised Demo Mode and Playwright HTTP/SSE route-intercepted Live Mode; live Uvicorn + Postgres + Vite `e2e/live-integration.spec.ts` remains an optional live browser smoke check.

---

## 17. Operator Guidance (Safe Local Verification)

- **Voice Agent Tests (`voice_agent/.venv`):**
  - `cd C:\ANVAYA\voice_agent`
  - `.\.venv\Scripts\python.exe -m pytest -q`
  - `.\.venv\Scripts\python.exe scripts\run_local_pipeline_smoke.py --run-local`
- **Backend PostgreSQL Tests (`backend/.venv`):**
  - Ensure Docker Desktop & `docker compose up -d postgres` are running.
  - Run `pytest -q` with `TEST_DATABASE_URL` pointing to an isolated test database (never run `--reset-demo` or `docker compose down -v` against production/user data).
- **Dashboard Build & Tests (`apps/supervisor-dashboard`):**
  - `npm run lint`, `npm test -- --run`, `npm run build`, `npm run test:e2e`.
