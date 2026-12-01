"""LiveKit Agents real-time voice pipeline for ANVAYA.

Supports:
- Silero VAD for turn detection & barge-in interruption handling
- Streaming STT (Deepgram nova-3 multilingual for EN/HI/Hinglish, or Google)
- Gemini LLM orchestration (`livekit-plugins-google`)
- Streaming TTS (Cartesia Sonic, ElevenLabs, or Google)
- Configurable silence/timeout handling & deterministic safety hook
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from anvaya_voice.config import ConfigurationError, VoiceAgentConfig
from anvaya_voice.prompts.instructions import ANVAYA_SYSTEM_PROMPT
from anvaya_voice.tools import AnvayaToolExecutor

logger = logging.getLogger("anvaya_voice.livekit")


@dataclass(frozen=True)
class LiveKitPipelineSpec:
    """Resolved provider & audio pipeline specification for LiveKit."""

    stt_provider: str
    tts_provider: str
    llm_model: str
    allow_interruptions: bool = True
    silence_timeout_seconds: float = 12.0
    min_endpointing_delay: float = 0.5


def resolve_livekit_pipeline_spec(config: VoiceAgentConfig) -> LiveKitPipelineSpec:
    """Validate live credentials and return the resolved LiveKit pipeline spec."""
    config.livekit.require_configured()
    config.gemini.require_configured()

    stt = config.speech.stt_provider
    if stt == "deepgram" and not config.speech.deepgram_api_key:
        raise ConfigurationError("DEEPGRAM_API_KEY is required when ANVAYA_STT_PROVIDER=deepgram.")
    if stt == "google" and not config.speech.google_credentials_path:
        raise ConfigurationError("GOOGLE_APPLICATION_CREDENTIALS is required when ANVAYA_STT_PROVIDER=google.")
    if stt == "mock":
        raise ConfigurationError(
            "ANVAYA_STT_PROVIDER=mock cannot be used for live LiveKit audio rooms. "
            "Configure 'deepgram' or 'google', or run ANVAYA_MODE=local_mock."
        )

    tts = config.speech.tts_provider
    if tts == "cartesia" and not config.speech.cartesia_api_key:
        raise ConfigurationError("CARTESIA_API_KEY is required when ANVAYA_TTS_PROVIDER=cartesia.")
    if tts == "elevenlabs" and not config.speech.elevenlabs_api_key:
        raise ConfigurationError("ELEVENLABS_API_KEY is required when ANVAYA_TTS_PROVIDER=elevenlabs.")
    if tts == "google" and not config.speech.google_credentials_path:
        raise ConfigurationError("GOOGLE_APPLICATION_CREDENTIALS is required when ANVAYA_TTS_PROVIDER=google.")
    if tts == "mock":
        raise ConfigurationError(
            "ANVAYA_TTS_PROVIDER=mock cannot be used for live LiveKit audio rooms. "
            "Configure 'cartesia', 'elevenlabs', or 'google', or run ANVAYA_MODE=local_mock."
        )

    return LiveKitPipelineSpec(
        stt_provider=stt,
        tts_provider=tts,
        llm_model=config.gemini.model,
    )


def run_livekit_worker(config: VoiceAgentConfig | None = None) -> None:
    """Start the LiveKit Agents worker with streaming STT, Gemini LLM, TTS, and VAD."""
    cfg = config or VoiceAgentConfig.from_env()
    spec = resolve_livekit_pipeline_spec(cfg)

    try:
        from livekit import agents
        from livekit.agents import Agent, AgentSession
        from livekit.plugins import google as lk_google
        from livekit.plugins import silero
    except ImportError as exc:
        raise ConfigurationError(
            "LiveKit Agents SDK is not installed. Install with: "
            "pip install 'anvaya-voice[livekit]' "
            "or run local text mode: python -m anvaya_voice.cli --local-text"
        ) from exc

    stt_plugin = _build_livekit_stt(cfg, spec.stt_provider)
    tts_plugin = _build_livekit_tts(cfg, spec.tts_provider)

    async def entrypoint(ctx: agents.JobContext) -> None:
        from anvaya_voice.agent import build_backend_client

        await ctx.connect()
        backend = build_backend_client(cfg)
        executor = AnvayaToolExecutor(backend=backend, session_id=str(ctx.room.name))

        @agents.function_tool
        async def evaluate_safety(utterance: str) -> dict:
            """Run deterministic backend safety evaluation before any routine workflow."""
            res = await executor.evaluate_turn_safety(utterance)
            return {
                "decision": res.decision,
                "reason": res.reason,
                "urgency_classification": res.urgency_classification,
                "approved_escalation_message": res.approved_escalation_message,
            }

        @agents.function_tool
        async def check_slot_availability(department: str, preferred_date: str = "") -> dict:
            """Check available appointment slots for a department and date (YYYY-MM-DD)."""
            res = await executor.check_availability(
                department=department,
                preferred_date=preferred_date or None,
            )
            return {"accepted": res.accepted, "status": res.status_label, "message": res.message}

        @agents.function_tool
        async def lookup_hospital_knowledge(query: str) -> dict:
            """Retrieve approved hospital policy, timings, or preparation instructions."""
            res = await executor.lookup_knowledge(query=query)
            return {"accepted": res.accepted, "status": res.status_label, "message": res.message}

        @agents.function_tool
        async def escalate_to_human_staff(reason: str, patient_request: str) -> dict:
            """Transfer/escalate the call to human hospital staff with structured summary."""
            res = await executor.escalate_to_human(reason=reason, patient_request=patient_request)
            return {"accepted": res.accepted, "status": res.status_label, "message": res.message}

        session = AgentSession(
            vad=silero.VAD.load(),
            stt=stt_plugin,
            llm=lk_google.LLM(model=spec.llm_model, api_key=cfg.gemini.api_key),
            tts=tts_plugin,
            tools=[
                evaluate_safety,
                check_slot_availability,
                lookup_hospital_knowledge,
                escalate_to_human_staff,
            ],
            allow_interruptions=spec.allow_interruptions,
            min_endpointing_delay=spec.min_endpointing_delay,
            user_away_timeout=spec.silence_timeout_seconds,
        )
        await session.start(
            room=ctx.room,
            agent=Agent(instructions=ANVAYA_SYSTEM_PROMPT),
        )
        await session.generate_reply(
            instructions="Greet the caller warmly as ANVAYA Hospital Reception and ask how you can help."
        )

    agents.cli.run_app(
        agents.WorkerOptions(
            entrypoint_fnc=entrypoint,
            ws_url=cfg.livekit.url,
            api_key=cfg.livekit.api_key,
            api_secret=cfg.livekit.api_secret,
        )
    )


def _build_livekit_stt(config: VoiceAgentConfig, provider: str):
    if provider == "deepgram":
        from livekit.plugins import deepgram as lk_deepgram

        return lk_deepgram.STT(
            api_key=config.speech.deepgram_api_key,
            model="nova-3",
            language="multi",  # Supports English + Hindi + Hinglish code-switching
        )
    if provider == "google":
        from livekit.plugins import google as lk_google

        return lk_google.STT(languages=["en-IN", "hi-IN"])
    raise ConfigurationError(f"Unsupported LiveKit STT provider: {provider!r}")


def _build_livekit_tts(config: VoiceAgentConfig, provider: str):
    if provider == "cartesia":
        from livekit.plugins import cartesia as lk_cartesia

        return lk_cartesia.TTS(api_key=config.speech.cartesia_api_key)
    if provider == "elevenlabs":
        from livekit.plugins import elevenlabs as lk_elevenlabs

        return lk_elevenlabs.TTS(api_key=config.speech.elevenlabs_api_key)
    if provider == "google":
        from livekit.plugins import google as lk_google

        return lk_google.TTS(language="en-IN")
    raise ConfigurationError(f"Unsupported LiveKit TTS provider: {provider!r}")

