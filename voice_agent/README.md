# ANVAYA Voice Agent

Voice-first AI hospital receptionist foundation built for **LiveKit Agents**, **Gemini / Google ADK**, and **pluggable STT/TTS providers**.

> **Ownership boundary:** This workspace (`voice_agent/`) is owned by **Person 2 (Voice AI & Product Experience)**. It intentionally does **not** define or assume Person 1's backend HTTP endpoints or OpenAPI schemas. All backend calls currently go through `BackendClient` using `MockBackendClient`.

---

## 1. Installation

From `voice_agent/`:

```powershell
# Core package + test dependencies
python -m pip install -e ".[dev]"

# Optional: LiveKit Agents + Google/Silero plugins (for live rooms)
python -m pip install -e ".[livekit]"

# Optional: Gemini / Google ADK SDK
python -m pip install -e ".[gemini]"
```

Requires **Python 3.11+**.

---

## 2. Environment Variables

Copy `.env.example` to `.env` and populate only the credentials you need. **Never commit `.env` or hardcode secrets.**

| Variable | Default | Purpose |
|---|---|---|
| `ANVAYA_MODE` | `local_mock` | `local_mock` for offline testing, `livekit` for LiveKit worker |
| `ANVAYA_LOG_LEVEL` | `INFO` | Logging verbosity |
| `LIVEKIT_URL` | *(empty)* | LiveKit WebSocket URL (`wss://...`) |
| `LIVEKIT_API_KEY` | *(empty)* | LiveKit API key |
| `LIVEKIT_API_SECRET` | *(empty)* | LiveKit API secret |
| `LIVEKIT_ROOM_PREFIX` | `anvaya-call-` | Prefix for hospital reception call rooms |
| `GEMINI_API_KEY` | *(empty)* | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model ID |
| `ANVAYA_STT_PROVIDER` | `mock` | `mock`, `deepgram`, or `google` |
| `DEEPGRAM_API_KEY` | *(empty)* | Required when `ANVAYA_STT_PROVIDER=deepgram` |
| `GOOGLE_APPLICATION_CREDENTIALS` | *(empty)* | Required when using Google STT/TTS |
| `ANVAYA_TTS_PROVIDER` | `mock` | `mock`, `cartesia`, `elevenlabs`, or `google` |
| `CARTESIA_API_KEY` | *(empty)* | Required when `ANVAYA_TTS_PROVIDER=cartesia` |
| `ELEVENLABS_API_KEY` | *(empty)* | Required when `ANVAYA_TTS_PROVIDER=elevenlabs` |
| `ANVAYA_BACKEND_MODE` | `mock` | Kept as `mock` until Person 1's OpenAPI contract is published |

---

## 3. LiveKit Configuration & Running

### LiveKit Worker Mode (requires LiveKit + Gemini credentials)

```powershell
$env:ANVAYA_MODE="livekit"
python -m anvaya_voice.cli --livekit
```

If `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `GEMINI_API_KEY`, or `livekit-agents` are missing, `run_livekit_worker()` raises `ConfigurationError` with a clear message instead of failing silently.

### Local Text Simulation Mode (no credentials or audio hardware required)

```powershell
python -m anvaya_voice.cli --local-text
```

Supports interactive multi-turn conversation, Hinglish/Hindi/English detection, `/barge-in` simulation, confirmation prompts, and medical safety escalation.

---

## 4. Voice Architecture

```
Caller Audio / Text
        │
        ▼
┌───────────────────┐
│   STTProvider     │  (MockSTTProvider | DeepgramSTTProvider | GoogleSTTProvider)
└────────┬──────────┘
         │ STTTranscript
         ▼
┌───────────────────┐
│  VoiceSession     │  Tracks SessionState (IDLE, LISTENING, THINKING, SPEAKING,
│  (session.py)     │  INTERRUPTED, ESCALATED, CLOSED) + Barge-in cancellation
└────────┬──────────┘
         │
         ▼
┌───────────────────┐     ┌──────────────────────┐
│ConversationManager│────▶│ Language Detection   │  (en / hi / hinglish)
│(conversation.py)  │     │ & Safety Guardrails  │  (no diagnosis, 1-question rule,
└────────┬──────────┘     │                      │   explicit confirmation, handoff)
         │                └──────────────────────┘
         ▼
┌───────────────────┐     ┌──────────────────────┐
│   LLMProvider     │     │   BackendClient      │  (MockBackendClient until
│ (Gemini / Mock)   │     │ (backend/interface)  │   Person 1 OpenAPI is ready)
└────────┬──────────┘     └──────────────────────┘
         │ reply_text
         ▼
┌───────────────────┐
│   TTSProvider     │  (MockTTSProvider | Cartesia | ElevenLabs | Google)
└───────────────────┘
```

---

## 5. Provider Adapters

All providers implement abstract base classes in `anvaya_voice/providers/base.py`:

- **STT (`STTProvider`)**: `MockSTTProvider`, `DeepgramSTTProvider`, `GoogleSTTProvider`
- **TTS (`TTSProvider`)**: `MockTTSProvider`, `CartesiaTTSProvider`, `ElevenLabsTTSProvider`, `GoogleTTSProvider`
- **LLM (`LLMProvider`)**: `MockLLMProvider`, `GeminiLLMProvider`

Every provider exposes `is_live_service: bool`:
- Mock providers explicitly set `is_live_service = False` and tag outputs with `is_mock = True`.
- Live providers set `is_live_service = True` and validate required environment credentials at construction time.

---

## 6. Current Development Limitations

1. **No Live Backend Integration**: `MockBackendClient` records actions and handoffs in memory. No HTTP client or OpenAPI schema assumptions exist yet; awaiting Person 1's OpenAPI contract.
2. **Offline Mock Speech**: `MockSTTProvider` and `MockTTSProvider` are deterministic local test doubles and do not perform real speech recognition or audio synthesis.
3. **LiveKit Dependencies Optional**: `livekit-agents`, `livekit-plugins-google`, `google-genai`, and `google-adk` are declared as optional extras in `pyproject.toml` so the core package and tests run cleanly in minimal environments.
4. **Supervisor Dashboard Deferred**: The React supervisor dashboard is intentionally not started until the core voice foundation and backend contract are in place.

