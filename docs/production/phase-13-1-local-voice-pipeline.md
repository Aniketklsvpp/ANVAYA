# ANVAYA Phase 13.1 — Local Voice Pipeline

## Executive summary

The existing voice-agent provider architecture now has explicit local adapters for
cached faster-whisper STT, loopback-only Ollama/Qwen inference, and Windows SAPI
TTS. A synthetic WAV was generated locally, transcribed, sent through the local
Ollama model, and answered with a valid SAPI WAV using an isolated
`MockBackendClient`. This verified real local waveform processing, not just
provider construction.

The LiveKit-specific adapters are wired into the existing worker and their
interfaces and boundaries are covered by offline tests. However, the actual
`voice_agent/.venv` lacks faster-whisper and pyttsx3, so the existing worker
environment is **not ready** to initialize this local pipeline. No worker,
`AgentSession`, microphone, speaker playback, LiveKit Cloud, SIP/PSTN, or real
backend was used.

## Repository state and scope

- Branch before and after: `integration/full-stack`
- HEAD before and after: `be65c735c6885fb93a3864e9abf9bfd115742681`
- The worktree already contained numerous modified and untracked files before
  Phase 13.1. They were preserved; no branch, commit, push, reset, stash, clean,
  or revert was performed.
- `voice_agent/.env` exists and is excluded by Git. It was not edited, and its
  contents and credential values were not printed.
- No dependencies were installed and no Whisper model was downloaded.

## Local provider availability

| Component | Result | Evidence and limitation |
|---|---|---|
| Ollama / configured Qwen model | **VERIFIED** | The loopback service and configured model answered synthetic local requests, including the pipeline smoke test. Requests were restricted to `127.0.0.1`; no cloud model endpoint was used. |
| faster-whisper | **PARTIALLY VERIFIED** | Version 1.2.1 and the cached `tiny` model are available in `backend/.venv`; real synthetic WAV transcription succeeded. The package is missing from `voice_agent/.venv`, so the worker cannot initialize this provider there. |
| Windows SAPI / pyttsx3 | **PARTIALLY VERIFIED** | pyttsx3 2.99 and Windows SAPI are available in `backend/.venv`. English synthetic audio generation succeeded. Only English SAPI voices were available; Hindi and Kannada voices were not. pyttsx3 is missing from `voice_agent/.venv`. |
| LiveKit SDK | **VERIFIED** | `livekit-agents` 1.9.1, `livekit` 1.2.1, and `livekit-plugins-silero` 1.9.1 are installed in `voice_agent/.venv`. |
| LiveKit worker readiness with local providers | **BLOCKED** | The worker venv is missing faster-whisper and pyttsx3. The worker was not started, so worker startup, room connection, and `AgentSession.start` remain unverified. |

The installed local speech packages in `backend/.venv` were used only to run the
isolated local smoke test; the backend server was not started. The LiveKit SDK
was not installed into or copied into another environment.

## Architecture and configuration

The existing single LiveKit worker remains the production entry point. Its
configured local path is:

```text
LiveKit room audio
  -> AgentSession with Silero VAD
  -> faster-whisper final transcript via LiveKit StreamAdapter
  -> deterministic safety gate
  -> streaming Ollama/Qwen adapter with existing authorized tools
  -> Windows SAPI buffered WAV, resampled to 24 kHz mono PCM for LiveKit
```

The adapters reuse the existing local Ollama service/model, cached Whisper model,
and Windows SAPI engine while implementing the existing voice-agent provider
interfaces. Whisper is final-transcript rather than streaming, so the worker uses
LiveKit's `StreamAdapter` with VAD. SAPI produces buffered WAV rather than
streaming audio. It is rendered off the event loop, validated as mono 16-bit PCM
at 8–48 kHz, and resampled for LiveKit. Ollama is loopback-only, uses streamed
responses in the LiveKit adapter, and reports timeouts/provider failures
explicitly.

Local selection is explicit:

- `ANVAYA_LLM_PROVIDER=ollama`
- `ANVAYA_LOCAL_LLM_BASE_URL` (default: `http://127.0.0.1:11434`)
- `ANVAYA_LOCAL_LLM_MODEL` (default: `qwen2.5:1.5b`)
- `ANVAYA_LOCAL_LLM_TIMEOUT_SECONDS`
- `ANVAYA_STT_PROVIDER=faster_whisper`
- `ANVAYA_LOCAL_STT_MODEL`, `ANVAYA_LOCAL_STT_COMPUTE_TYPE`,
  `ANVAYA_LOCAL_STT_TIMEOUT_SECONDS`
- `ANVAYA_TTS_PROVIDER=windows_sapi`
- `ANVAYA_LOCAL_TTS_LANGUAGE`, `ANVAYA_LOCAL_TTS_TIMEOUT_SECONDS`

The synthetic harness constructs an explicit `local_mock` configuration with
`BackendConfig(mode="mock")`; it does not call `VoiceAgentConfig.from_env`, load
`.env`, or contact the hospital backend. Local providers are rejected for
non-LiveKit sessions unless the backend is mock. Live LiveKit mode rejects mock
LLM/STT/TTS selections and does not silently fall back to them. When live LLM
selection is `auto`, a missing Gemini configuration resolves to mock and is
rejected rather than silently used.

`voice_agent/pyproject.toml` now declares `httpx>=0.28.1,<1.0.0` and an optional
`local-voice` extra containing `faster-whisper>=1.1.0,<2.0.0` and Windows-only
`pyttsx3>=2.99,<3.0.0`. These dependencies were **not installed** in this phase.
The worker startup command defined by the CLI is
`python -m anvaya_voice.cli --livekit`; it was inspected but not run.

## Safety and confirmation

- The LiveKit worker's existing turn hook evaluates deterministic safety before
  model generation; the tool executor blocks routine tools after escalation.
- The local `ConversationManager` previously continued after an exception from
  backend safety evaluation. It now fails closed for exceptions and structured
  unavailable/error results: it clears any pending action, returns a localized
  system-unavailable response, and does not generate a model response or submit
  routine work. A regression test covers both an exception and a structured
  unavailable result.
- Existing backend authorization and action execution remain authoritative.
  Booking/reschedule/cancellation still require explicit confirmation; LiveKit
  additionally matches the confirmed action type and payload against the staged
  action.
- **Confirmation-prompt limitation remains.** The system can bind an affirmative
  turn to the exact staged action payload, but it does not verify that the caller
  was actually told those exact action details before saying “yes.” The model's
  spoken wording is not tied to a validated confirmation prompt. No fix was made
  because the current path cannot reliably establish that link; a deterministic
  prompt/confirmation protocol is needed before claiming detail-specific
  confirmation.
- No changes enable diagnosis/treatment, bypass backend authorization, claim
  staff were reached, or represent an escalation record as a telephone transfer.

## Local test harness and observed result

The opt-in harness is
[`voice_agent/scripts/run_local_pipeline_smoke.py`](../../voice_agent/scripts/run_local_pipeline_smoke.py).
It uses a synthetic English utterance, local SAPI to generate its input WAV,
cached faster-whisper to transcribe it, local Ollama for inference, SAPI for
response audio, and only a mock backend. It prints counts and status, not speech
text, credentials, or environment contents.

Command used:

```powershell
Set-Location C:\ANVAYA\voice_agent
$env:PYTHONPATH = 'C:\ANVAYA\voice_agent'
& 'C:\ANVAYA\backend\.venv\Scripts\python.exe' `
  '.\scripts\run_local_pipeline_smoke.py' --run-local
```

Observed result:

```text
local_voice_pipeline=PASS; synthetic_transcript_words=13;
response_audio_chunks=1; response_sample_rate_hz=22050;
response_wav_bytes=125470; backend=mock; ollama=loopback; cloud_services=none
```

The result proves synthetic audio was generated, transcribed, answered, and
rendered to WAV locally. Input was generated speech, not a microphone. The
response WAV was validated but not played through speakers. It is not evidence
of a live microphone-to-speaker call or a running LiveKit `AgentSession`.

## Files changed for Phase 13.1

- `voice_agent/anvaya_voice/config.py`
- `voice_agent/anvaya_voice/agent.py`
- `voice_agent/anvaya_voice/cli.py`
- `voice_agent/anvaya_voice/conversation.py`
- `voice_agent/anvaya_voice/livekit_runner.py`
- `voice_agent/anvaya_voice/session.py`
- `voice_agent/anvaya_voice/providers/__init__.py`
- `voice_agent/anvaya_voice/providers/base.py`
- `voice_agent/anvaya_voice/providers/factory.py`
- `voice_agent/anvaya_voice/providers/llm.py`
- `voice_agent/anvaya_voice/providers/stt.py`
- `voice_agent/anvaya_voice/providers/tts.py`
- `voice_agent/anvaya_voice/providers/livekit_local.py` (new)
- `voice_agent/pyproject.toml`
- `voice_agent/.env.example`
- `voice_agent/scripts/run_local_pipeline_smoke.py` (new)
- `voice_agent/tests/test_local_voice_providers.py` (new)
- `docs/production/phase-13-1-local-voice-pipeline.md` (this report)

No application server, database, `.env`, or external telephony configuration
was changed.

## Regression and static checks

Commands and results:

| Command | Result |
|---|---|
| `Set-Location C:\ANVAYA\voice_agent; .\.venv\Scripts\python.exe -m pytest -q` | **79 passed**, 1 pytest-recorded warning (test JWT short key), 8.08 s. pytest-asyncio also printed its unset fixture-loop-scope deprecation notice. |
| `Set-Location C:\ANVAYA\voice_agent; .\.venv\Scripts\python.exe -m pytest -q tests\test_local_voice_providers.py` | **14 passed**, 8.51 s. |
| `Set-Location C:\ANVAYA\backend; .\.venv\Scripts\python.exe -m pytest -q app\tests\test_receptionist.py app\tests\test_safety_and_escalations.py app\tests\test_backend_hardening.py` | **30 passed**, 1 Starlette deprecation warning, 27.48 s. |
| Ruff core rules (`E4,E7,E9,F,I`) against the touched voice-agent Python files, using the installed Ruff and backend project configuration | **Passed**. The voice-agent project itself does not configure Ruff or mypy; no mypy run was claimed. |
| `git diff --check` | **Passed**. Git emitted existing LF-to-CRLF working-copy normalization warnings for other modified files. |

## Status and blockers

- **VERIFIED:** isolated synthetic WAV → faster-whisper → local Ollama/Qwen →
  SAPI WAV pipeline; mock backend only.
- **VERIFIED:** LiveKit SDK packages are installed, provider selection is
  explicit, mock providers fail closed in live mode, and local adapter
  boundaries are covered by tests.
- **PARTIALLY VERIFIED:** LiveKit-specific adapters; no worker or actual
  `AgentSession` was started.
- **BLOCKED:** running the local-provider LiveKit worker in its current venv
  until the declared local-voice dependencies are installed there and imports
  are revalidated. Hindi/Kannada SAPI output is also blocked by the lack of
  installed voices.
- **NOT VERIFIED:** microphone capture, speaker playback, LiveKit Cloud room
  join, deployed agent, SIP/PSTN ingress, inbound calls, Jio connectivity,
  human telephone transfer, or production backend/database behavior.

The next safe step is to obtain authorization to install the already-declared
`local-voice` extra into `voice_agent/.venv`, then verify provider initialization
there. Any later LiveKit Cloud resource/session test requires separate explicit
approval and an isolated temporary test room; no such operation occurred here.
