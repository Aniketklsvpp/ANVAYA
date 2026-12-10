# ANVAYA Voice Agent

Multilingual hospital voice receptionist runtime built on **LiveKit Agents (`1.9.1`)**, local speech/LLM providers (**faster-whisper**, **Ollama**, **Windows SAPI**), optional cloud providers, and a typed **OpenAPI Backend Adapter** (`OpenAPIBackendAdapter`).

---

## 1. Installation (Python 3.12)

From `voice_agent/`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[livekit,local-voice,dev]"
```

Optional hosted provider extras (when external credentials are supplied):

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[livekit,local-voice,gemini,dev]"
```

---

## 2. Environment Variables

Copy `voice_agent/.env.example` to `voice_agent/.env` and configure only what is required. **Never commit `.env` or hardcode secrets.**

| Variable | Default | Purpose |
|---|---|---|
| `ANVAYA_MODE` | `local_mock` | `local_mock` for offline/text dev, `livekit` for LiveKit `AgentSession` worker |
| `ANVAYA_LOG_LEVEL` | `INFO` | Structured JSON logging level (redacts PHI, OTPs, tokens) |
| `LIVEKIT_URL` | *(empty)* | LiveKit WebSocket URL (`wss://...`) |
| `LIVEKIT_API_KEY` | *(empty)* | LiveKit API key |
| `LIVEKIT_API_SECRET` | *(empty)* | LiveKit API secret |
| `LIVEKIT_ROOM_PREFIX` | `anvaya-call-` | Prefix for hospital reception rooms |
| `LIVEKIT_SIP_TRUNK_ID` | *(empty)* | Inbound SIP trunk ID (unconfigured locally) |
| `LIVEKIT_SIP_DISPATCH_RULE_ID` | *(empty)* | SIP dispatch rule ID (unconfigured locally) |
| `ANVAYA_LLM_PROVIDER` | `auto` | `auto`, `ollama`, `gemini`, or `mock` (`livekit` rejects `mock`) |
| `ANVAYA_LOCAL_LLM_BASE_URL` | `http://127.0.0.1:11434` | Loopback Ollama endpoint (non-loopback hosts rejected) |
| `ANVAYA_LOCAL_LLM_MODEL` | `qwen2.5:1.5b` | Local CPU/GPU Ollama model |
| `ANVAYA_LOCAL_LLM_TIMEOUT_SECONDS` | `45` | Ollama request timeout (`> 10s` for local CPU inference) |
| `ANVAYA_STT_PROVIDER` | `mock` | `mock`, `faster_whisper`, `deepgram`, or `google` |
| `ANVAYA_LOCAL_STT_MODEL` | `tiny` | Whisper model size (`tiny`, `base`, etc.) |
| `ANVAYA_LOCAL_STT_COMPUTE_TYPE` | `int8` | CPU quantization compute type |
| `ANVAYA_TTS_PROVIDER` | `mock` | `mock`, `windows_sapi`, `cartesia`, `elevenlabs`, or `google` |
| `ANVAYA_LOCAL_TTS_LANGUAGE` | `en` | Default local speech synthesis language (`en`, `hi`, `kn`) |
| `ANVAYA_BACKEND_MODE` | `mock` | `mock` (`MockBackendClient`) or `live` (`OpenAPIBackendAdapter`) |
| `ANVAYA_BACKEND_BASE_URL` | *(empty)* | Backend API URL (`http://127.0.0.1:8000/api/v1` in `live` mode) |
| `ANVAYA_SERVICE_JWT_SECRET` | *(empty)* | Shared HS256 signing key when `ANVAYA_BACKEND_MODE=live` |
| `ANVAYA_HOSPITAL_ID` / `ANVAYA_BRANCH_ID` | *(empty)* | Target hospital and branch UUIDs for live calls |

---

## 3. Running & Verifying

### Local Speech Pipeline Smoke Test (Whisper + Loopback Ollama + Windows SAPI)

```powershell
cd C:\ANVAYA\voice_agent
.\.venv\Scripts\python.exe scripts\run_local_pipeline_smoke.py --run-local
```

### Automated Test Suite

```powershell
cd C:\ANVAYA\voice_agent
.\.venv\Scripts\python.exe -m pytest -q
```

### Local Interactive Text Simulation (Mock Audio/Echo Mode)

```powershell
cd C:\ANVAYA\voice_agent
.\.venv\Scripts\python.exe -m anvaya_voice.cli --local-text
```

---

## 4. Architecture & Safety Controls

- **LiveKit Entrypoint (`anvaya_voice/livekit_runner.py`):** `create_livekit_session_bundle()` wires `SafetyGatedANVAYAAgent`, `livekit.agents.AgentSession`, and `AnvayaToolExecutor` with `TurnHandlingOptions`, closing session/providers/`OpenAPIBackendAdapter` idempotently on shutdown.
- **Local LiveKit Adapters (`anvaya_voice/providers/livekit_local.py`):** `LiveKitFasterWhisperSTT`, `LiveKitOllamaLLM`, and `LiveKitWindowsSapiTTS`. PCM WAV decoding in `stt.py` (`_wav_bytes_to_float32_16k_mono`) passes 1D `float32` 16 kHz mono NumPy audio directly to `faster-whisper`, avoiding PyAV 19 decoding conflicts.
- **Deterministic Safety First:** `SafetyGatedANVAYAAgent` runs deterministic red-flag triage in both `on_user_turn_completed` and `llm_node` before LLM generation, bypassing LLM calls and recording backend handoffs on emergencies across EN, HI, KN, Hinglish, and Kanglish.
- **Spoken Confirmation Gate (`anvaya_voice/tools.py`):** Booking/reschedule/cancel mutations stage immutable backend-grounded payloads (`_action_fingerprint`), require completed spoken summary playback (`COMPLETED` via `SpeechHandle.add_done_callback`), reject interrupted/ambiguous/negative replies, and block confirmation replay.
- **Honest SAPI & 5-Tier Readiness Reporting (`telephony.py`, `providers/tts.py`):** `get_livekit_readiness_report()` separates `local_runtime_ready` from `pstn_ready` via 5 explicit `readiness_tiers`, and Windows SAPI refuses unsupported target languages (e.g., `kn` without an installed Kannada SAPI voice) rather than substituting English speech.
- **Multilingual local speech limits:** Faster-Whisper uses multilingual models such as `tiny` (English-only `.en` models are rejected) and accepts `en`, `hi`, `kn`, or automatic language detection. This does not guarantee accurate code-switch transcription; Hindi/Kannada and mixed-language speech quality has not been measured on representative audio. Its `avg_logprob`-derived confidence is a heuristic, not a calibrated probability, and uncertain transcripts are not passed to routine LLM/tool handling. Windows SAPI uses installed language voices only; if Hindi/Kannada synthesis is unavailable it attempts an explicit English limitation message, and fails rather than claiming unsupported speech if no English voice is available.
