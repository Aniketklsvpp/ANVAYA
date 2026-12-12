"""LiveKit Agents real-time voice pipeline for ANVAYA.

Supports:
- Silero VAD for turn detection & barge-in interruption handling
- Streaming STT (Deepgram/Google) or final-only local faster-whisper via StreamAdapter
- Gemini or loopback-only streaming Ollama LLM orchestration
- Streaming TTS (Cartesia/ElevenLabs/Google) or buffered local Windows SAPI
- Deterministic safety hook and verified spoken confirmation prompt gating
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

from anvaya_voice.backend.interface import BackendClient
from anvaya_voice.config import ConfigurationError, VoiceAgentConfig
from anvaya_voice.conversation import ConversationManager
from anvaya_voice.language import (
    LanguageMode,
    detect_language,
    language_mode_from_value,
)
from anvaya_voice.logging_utils import get_structured_logger, log_event
from anvaya_voice.prompts.instructions import (
    ANVAYA_SYSTEM_PROMPT,
    build_turn_system_prompt,
)
from anvaya_voice.providers.base import (
    LOW_CONFIDENCE_SAFETY_MARKERS,
    LOW_CONFIDENCE_STT_PREFIX,
)
from anvaya_voice.telephony import (
    get_livekit_readiness_report,
    resolve_call_telephony_context,
    validate_inbound_call_metadata,
    validate_livekit_sip_configuration,
)
from anvaya_voice.tools import AnvayaToolExecutor, build_livekit_tool_handlers

logger: logging.Logger = get_structured_logger("anvaya_voice.livekit")


def _is_medical_escalation(reason: str, urgency: str | None) -> bool:
    normalized = reason.casefold()
    if any(marker in normalized for marker in ("human", "distress", "system", "unavailable")):
        return False
    return (
        urgency in {"HIGH", "CRITICAL"}
        or any(marker in normalized for marker in ("clinical", "medical", "red_flag", "emergency"))
    )


@dataclass(frozen=True)
class LiveKitPipelineSpec:
    """Resolved provider & audio pipeline specification for LiveKit."""

    stt_provider: str
    tts_provider: str
    llm_model: str
    llm_provider: str = "gemini"
    allow_interruptions: bool = True
    silence_timeout_seconds: float = 12.0
    min_endpointing_delay: float = 0.5


def _dispatch_pending_confirmation_prompt(
    executor: AnvayaToolExecutor,
    session: Any,
) -> Any | None:
    """Speak staged confirmation details deterministically and verify playback completion."""
    pending = executor.get_unspoken_confirmation_prompt()
    if pending is None:
        return None
    fingerprint, prompt_text = pending
    executor.mark_confirmation_prompt_dispatched(fingerprint)
    try:
        handle = session.say(
            prompt_text,
            allow_interruptions=True,
            add_to_chat_ctx=True,
        )
    except Exception as exc:
        executor.mark_confirmation_prompt_interrupted(fingerprint)
        log_event(
            logger,
            "livekit_confirmation_prompt_dispatch_failed",
            session_id=executor.session_id,
            error=type(exc).__name__,
        )
        return None

    def _on_prompt_done(done_handle: Any) -> None:
        interrupted = bool(getattr(done_handle, "interrupted", False))
        exc_fn = getattr(done_handle, "exception", None)
        exc = exc_fn() if callable(exc_fn) else None
        if not interrupted and exc is None:
            executor.mark_confirmation_prompt_completed(fingerprint)
            log_event(
                logger,
                "livekit_confirmation_prompt_completed",
                session_id=executor.session_id,
            )
        else:
            executor.mark_confirmation_prompt_interrupted(fingerprint)
            log_event(
                logger,
                "livekit_confirmation_prompt_interrupted",
                session_id=executor.session_id,
                interrupted=interrupted,
                error=type(exc).__name__ if exc is not None else None,
            )

    add_cb = getattr(handle, "add_done_callback", None)
    if callable(add_cb):
        add_cb(_on_prompt_done)
    else:
        executor.mark_confirmation_prompt_interrupted(fingerprint)
    return handle


def _attach_session_handlers(session: Any, executor: AnvayaToolExecutor) -> None:
    """Attach LiveKit AgentSession callbacks for spoken confirmations and runtime failures."""
    on_fn = getattr(session, "on", None)
    if not callable(on_fn):
        return

    def _on_function_tools_executed(_event: Any) -> None:
        _dispatch_pending_confirmation_prompt(executor, session)

    def _on_error(event: Any) -> None:
        err = getattr(event, "error", None)
        source = getattr(event, "source", None)
        recoverable = bool(getattr(err, "recoverable", False))
        log_event(
            logger,
            "livekit_session_error",
            session_id=executor.session_id,
            level=logging.ERROR,
            source=type(source).__name__ if source is not None else "unknown",
            error=type(err).__name__ if err is not None else "unknown",
            recoverable=recoverable,
        )
        if not recoverable:
            executor.pending_action_confirmation = None

    on_fn("function_tools_executed", _on_function_tools_executed)
    on_fn("error", _on_error)


async def _handle_livekit_user_turn(executor: AnvayaToolExecutor, session: Any, utterance: str) -> None:
    """Run safety before model generation, track language, and speak truthful escalations."""
    from livekit.agents import StopResponse

    low_confidence = utterance.startswith(LOW_CONFIDENCE_STT_PREFIX)
    caller_text = (
        utterance[len(LOW_CONFIDENCE_STT_PREFIX) :].strip()
        if low_confidence
        else utterance
    )
    previous_language = language_mode_from_value(executor.active_language) or LanguageMode.ENGLISH
    language = (
        previous_language
        if low_confidence
        else detect_language(caller_text, previous_mode=previous_language).mode
    )
    executor.active_language = language.value
    current_agent = getattr(session, "current_agent", None)
    update_instructions = getattr(current_agent, "update_instructions", None)
    if callable(update_instructions):
        await update_instructions(
            build_turn_system_prompt(
                language,
                has_pending_confirmation=executor.pending_action_confirmation is not None,
            )
        )
    if executor.safety_escalated:
        previous = executor.last_safety_result
        is_medical = bool(
            previous
            and _is_medical_escalation(
                previous.reason,
                previous.urgency_classification,
            )
        )
        if not executor.handoff_recorded:
            message = ConversationManager._escalation_unavailable_message(language)
        elif is_medical:
            message = ConversationManager._medical_safety_message(language)
        elif previous and "human" in previous.reason.casefold():
            message = ConversationManager._human_escalation_message(language)
        else:
            message = ConversationManager._escalation_recorded_message(language)
        session.say(message, allow_interruptions=True)
        raise StopResponse

    safety = await executor.evaluate_turn_safety(caller_text)
    if safety.decision != "ESCALATE":
        if low_confidence:
            if caller_text in LOW_CONFIDENCE_SAFETY_MARKERS:
                reason = (
                    "unclear_speech_possible_emergency"
                    if caller_text == "emergency"
                    else "caller_requested_human"
                )
                try:
                    handoff = await executor.escalate_to_human(
                        reason=reason,
                        patient_request="Unclear speech may indicate an urgent need for human assistance.",
                    )
                except Exception as exc:
                    log_event(
                        logger,
                        "unclear_speech_escalation_failed",
                        session_id=executor.session_id,
                        error=type(exc).__name__,
                    )
                    handoff = None
                if handoff is not None and handoff.accepted:
                    message = (
                        ConversationManager._medical_safety_message(language)
                        if caller_text == "emergency"
                        else ConversationManager._human_escalation_message(language)
                    )
                else:
                    message = ConversationManager._escalation_unavailable_message(language)
                session.say(message, allow_interruptions=True)
                raise StopResponse
            executor.consecutive_unclear_turns += 1
            if executor.consecutive_unclear_turns >= 2:
                try:
                    handoff = await executor.escalate_to_human(
                        reason="repeated_unclear_audio",
                        patient_request="Caller speech could not be reliably understood.",
                    )
                except Exception as exc:
                    log_event(
                        logger,
                        "unclear_speech_escalation_failed",
                        session_id=executor.session_id,
                        error=type(exc).__name__,
                    )
                    handoff = None
                message = (
                    ConversationManager._human_escalation_message(language)
                    if handoff is not None and handoff.accepted
                    else ConversationManager._escalation_unavailable_message(language)
                )
                session.say(message, allow_interruptions=True)
                raise StopResponse
            session.say(
                ConversationManager._clarification_message(language),
                allow_interruptions=True,
            )
            raise StopResponse
        executor.consecutive_unclear_turns = 0
        executor.observe_caller_utterance(caller_text)
        return

    reason = safety.reason or "caller_requested_human"
    try:
        handoff = await executor.escalate_to_human(
            reason=reason,
            patient_request=utterance,
        )
    except Exception as exc:
        log_event(
            logger,
            "livekit_escalation_record_failed",
            session_id=executor.session_id,
            level=logging.ERROR,
            error=type(exc).__name__,
        )
        handoff = None

    if handoff is None or not handoff.accepted:
        message = ConversationManager._escalation_unavailable_message(language)
    elif _is_medical_escalation(reason, safety.urgency_classification):
        message = ConversationManager._medical_safety_message(language)
    elif "human" in reason.casefold():
        message = ConversationManager._human_escalation_message(language)
    else:
        message = ConversationManager._escalation_recorded_message(language)

    session.say(message, allow_interruptions=True)
    raise StopResponse


def _shutdown_end_reason(shutdown_reason: str) -> str:
    reason = shutdown_reason.strip().casefold()
    if "timeout" in reason:
        return "SYSTEM_TIMEOUT"
    if reason == "room disconnected":
        return "CALLER_HANGUP"
    return "CALL_DROPPED"


async def _end_call_on_shutdown(
    executor: Any,
    *,
    shutdown_reason: str,
    call_started_at: float,
) -> None:
    session_id = str(getattr(executor, "session_id", "unknown"))
    duration_seconds = max(0, int(time.monotonic() - call_started_at))
    end_reason = _shutdown_end_reason(shutdown_reason)
    try:
        result = await executor.end_call(
            end_reason=end_reason,
            duration_seconds=duration_seconds,
        )
    except Exception as exc:
        log_event(
            logger,
            "livekit_call_end_cleanup_failed",
            session_id=session_id,
            level=logging.ERROR,
            error=type(exc).__name__,
        )
        return
    if not result.accepted:
        log_event(
            logger,
            "livekit_call_end_cleanup_rejected",
            session_id=session_id,
            level=logging.ERROR,
            status=result.status_label,
        )
        return
    log_event(
        logger,
        "livekit_call_ended",
        session_id=session_id,
        end_reason=end_reason,
        duration_seconds=duration_seconds,
    )


async def _close_resource(resource: Any) -> None:
    if resource is None:
        return
    aclose = getattr(resource, "aclose", None)
    if callable(aclose):
        try:
            await aclose()
        except Exception as exc:
            log_event(
                logger,
                "livekit_resource_close_failed",
                session_id="worker",
                level=logging.WARNING,
                resource=type(resource).__name__,
                error=type(exc).__name__,
            )


def resolve_livekit_pipeline_spec(config: VoiceAgentConfig) -> LiveKitPipelineSpec:
    """Validate live credentials and resolve fail-closed provider selections."""
    config.livekit.require_configured()

    stt = config.speech.stt_provider
    if stt == "deepgram" and not config.speech.deepgram_api_key:
        raise ConfigurationError("DEEPGRAM_API_KEY is required when ANVAYA_STT_PROVIDER=deepgram.")
    if stt == "google" and not config.speech.google_credentials_path:
        raise ConfigurationError("GOOGLE_APPLICATION_CREDENTIALS is required when ANVAYA_STT_PROVIDER=google.")
    if stt not in {"deepgram", "google", "faster_whisper"}:
        if stt == "mock":
            raise ConfigurationError(
                "ANVAYA_STT_PROVIDER=mock cannot be used for live LiveKit audio rooms. "
                "Configure 'deepgram', 'google', or 'faster_whisper'."
            )
        raise ConfigurationError(f"Unsupported LiveKit STT provider: {stt!r}")

    tts = config.speech.tts_provider
    if tts == "cartesia" and not config.speech.cartesia_api_key:
        raise ConfigurationError("CARTESIA_API_KEY is required when ANVAYA_TTS_PROVIDER=cartesia.")
    if tts == "elevenlabs" and not config.speech.elevenlabs_api_key:
        raise ConfigurationError("ELEVENLABS_API_KEY is required when ANVAYA_TTS_PROVIDER=elevenlabs.")
    if tts == "google" and not config.speech.google_credentials_path:
        raise ConfigurationError("GOOGLE_APPLICATION_CREDENTIALS is required when ANVAYA_TTS_PROVIDER=google.")
    if tts in {"azure", "azure_speech"} and (
        not config.speech.azure_speech_key or not config.speech.azure_speech_region
    ):
        raise ConfigurationError(
            "AZURE_SPEECH_KEY and AZURE_SPEECH_REGION are required when ANVAYA_TTS_PROVIDER=azure_speech."
        )
    if tts not in {"cartesia", "elevenlabs", "google", "azure", "azure_speech", "windows_sapi", "edge_tts"}:
        if tts == "mock":
            raise ConfigurationError(
                "ANVAYA_TTS_PROVIDER=mock cannot be used for live LiveKit audio rooms. "
                "Configure 'cartesia', 'elevenlabs', 'google', 'azure_speech', 'windows_sapi', or 'edge_tts'."
            )
        raise ConfigurationError(f"Unsupported LiveKit TTS provider: {tts!r}")

    llm_provider = config.llm.provider
    if llm_provider == "auto":
        llm_provider = "gemini" if config.gemini.is_configured else "mock"
    if llm_provider == "gemini":
        config.gemini.require_configured()
        llm_model = config.gemini.model
    elif llm_provider == "ollama":
        from anvaya_voice.providers.llm import validate_local_ollama_config

        validate_local_ollama_config(config.llm)
        llm_model = config.llm.local_model
    elif llm_provider == "mock":
        raise ConfigurationError("A mock LLM cannot be used for live LiveKit audio rooms.")
    else:
        raise ConfigurationError(f"Unsupported ANVAYA_LLM_PROVIDER: {llm_provider!r}")

    return LiveKitPipelineSpec(
        stt_provider=stt,
        tts_provider=tts,
        llm_model=llm_model,
        llm_provider=llm_provider,
    )


@dataclass
class LiveKitSessionBundle:
    """Coordinated LiveKit Agent, AgentSession, tool executor, and idempotent cleanup."""

    agent: Any
    session: Any
    executor: AnvayaToolExecutor
    spec: LiveKitPipelineSpec
    _owned_resources: tuple[Any, ...]
    _call_started_at: float
    _shutdown_lock: asyncio.Lock
    _shutdown_completed: bool = False

    async def shutdown(self, reason: str = "shutdown") -> None:
        async with self._shutdown_lock:
            if self._shutdown_completed:
                return
            self._shutdown_completed = True
            await _end_call_on_shutdown(
                self.executor,
                shutdown_reason=reason,
                call_started_at=self._call_started_at,
            )
            await _close_resource(self.session)
            for resource in self._owned_resources:
                await _close_resource(resource)


def create_livekit_session_bundle(
    config: VoiceAgentConfig,
    *,
    session_id: str,
    backend: BackendClient,
    vad_plugin: Any = None,
    stt_plugin: Any = None,
    llm_plugin: Any = None,
    tts_plugin: Any = None,
    require_spoken_prompt_completion: bool = True,
) -> LiveKitSessionBundle:
    """Assemble AgentSession, SafetyGatedANVAYAAgent, tools, and shutdown controller."""
    from livekit.agents import Agent, AgentSession
    from livekit.agents import stt as lk_stt
    from livekit.plugins import silero

    spec = resolve_livekit_pipeline_spec(config)
    executor = AnvayaToolExecutor(
        backend=backend,
        session_id=session_id,
        require_spoken_prompt_completion=require_spoken_prompt_completion,
    )
    resolved_vad = vad_plugin if vad_plugin is not None else silero.VAD.load()
    resolved_stt = stt_plugin if stt_plugin is not None else _build_livekit_stt(config, spec.stt_provider)
    resolved_llm = llm_plugin if llm_plugin is not None else _build_livekit_llm(config, spec.llm_provider)
    resolved_tts = tts_plugin if tts_plugin is not None else _build_livekit_tts(config, spec.tts_provider)

    session_stt = resolved_stt
    if (
        stt_plugin is None
        and spec.stt_provider == "faster_whisper"
        and not getattr(resolved_stt.capabilities, "streaming", False)
    ):
        session_stt = lk_stt.StreamAdapter(stt=resolved_stt, vad=resolved_vad)

    from livekit import agents
    from livekit.agents import StopResponse
    from livekit.agents import llm as lk_llm

    tools = [agents.function_tool(fn) for fn in build_livekit_tool_handlers(executor)]
    handled_user_message_ids: set[str] = set()

    class SafetyGatedANVAYAAgent(Agent):
        async def on_user_turn_completed(self, turn_ctx, new_message) -> None:
            msg_id = getattr(new_message, "id", None)
            if isinstance(msg_id, str):
                if msg_id in handled_user_message_ids:
                    return
                handled_user_message_ids.add(msg_id)
            utterance = new_message.text_content or ""
            if utterance.strip():
                await _handle_livekit_user_turn(executor, self.session, utterance)

        async def llm_node(self, chat_ctx, tools, model_settings):
            latest_user_msg = None
            for item in reversed(chat_ctx.items):
                if isinstance(item, lk_llm.ChatMessage) and item.role == "user":
                    latest_user_msg = item
                    break
            if latest_user_msg is not None:
                msg_id = getattr(latest_user_msg, "id", None)
                if not isinstance(msg_id, str) or msg_id not in handled_user_message_ids:
                    if isinstance(msg_id, str):
                        handled_user_message_ids.add(msg_id)
                    utterance = latest_user_msg.text_content or ""
                    if utterance.strip():
                        try:
                            await _handle_livekit_user_turn(executor, self.session, utterance)
                        except StopResponse:
                            return
            async for chunk in Agent.default.llm_node(self, chat_ctx, tools, model_settings):
                yield chunk

    agent = SafetyGatedANVAYAAgent(instructions=ANVAYA_SYSTEM_PROMPT)
    session = AgentSession(
        vad=resolved_vad,
        stt=session_stt,
        llm=resolved_llm,
        tts=resolved_tts,
        tools=tools,
        turn_handling={
            "interruption": {"enabled": spec.allow_interruptions},
            "endpointing": {"min_delay": spec.min_endpointing_delay},
        },
        user_away_timeout=spec.silence_timeout_seconds,
    )
    _attach_session_handlers(session, executor)

    owned: list[Any] = [backend]
    if session_stt is not resolved_stt:
        owned.append(session_stt)
    if stt_plugin is None:
        owned.append(resolved_stt)
    if tts_plugin is None:
        owned.append(resolved_tts)
    if llm_plugin is None:
        owned.append(resolved_llm)

    return LiveKitSessionBundle(
        agent=agent,
        session=session,
        executor=executor,
        spec=spec,
        _owned_resources=tuple(owned),
        _call_started_at=time.monotonic(),
        _shutdown_lock=asyncio.Lock(),
    )


def run_livekit_worker(config: VoiceAgentConfig | None = None) -> None:
    """Start the configured LiveKit Agents pipeline with VAD and deterministic safety."""
    cfg = config or VoiceAgentConfig.from_env()
    sip_issues = validate_livekit_sip_configuration(cfg)
    if cfg.mode == "livekit" and sip_issues:
        log_event(
            logger,
            "livekit_sip_configuration_incomplete",
            session_id="worker",
            level=logging.WARNING,
            issues=len(sip_issues),
        )
    log_event(
        logger,
        "livekit_readiness",
        session_id="worker",
        report=get_livekit_readiness_report(cfg),
    )
    spec = resolve_livekit_pipeline_spec(cfg)

    try:
        from livekit import agents
        from livekit.plugins import silero
    except ImportError as exc:
        raise ConfigurationError(
            "LiveKit Agents SDK is not installed. Install with: "
            "pip install 'anvaya-voice[livekit]' "
            "or run local text mode: python -m anvaya_voice.cli --local-text"
        ) from exc

    # Pre-validate provider construction once at worker startup so missing models/deps fail fast
    probe_stt = _build_livekit_stt(cfg, spec.stt_provider)
    probe_tts = _build_livekit_tts(cfg, spec.tts_provider)
    probe_llm = _build_livekit_llm(cfg, spec.llm_provider)
    del probe_stt, probe_tts, probe_llm
    shared_vad = silero.VAD.load()

    async def entrypoint(ctx: agents.JobContext) -> None:
        from anvaya_voice.agent import build_backend_client

        await ctx.connect()
        backend = build_backend_client(cfg)
        bundle: LiveKitSessionBundle | None = None
        try:
            telephony = resolve_call_telephony_context(
                room_name=str(ctx.room.name),
                job_context=ctx,
                fallback_did_number=cfg.fallback_did_number,
            )
            metadata_issues = validate_inbound_call_metadata(telephony)
            if metadata_issues:
                log_event(
                    logger,
                    "livekit_call_invalid_metadata",
                    session_id=telephony.external_call_sid,
                    level=logging.WARNING,
                    issues=len(metadata_issues),
                )
                await ctx.disconnect()
                return

            bundle = create_livekit_session_bundle(
                cfg,
                session_id=str(ctx.room.name),
                backend=backend,
                vad_plugin=shared_vad,
            )
            init_res = await bundle.executor.initialize_call(
                external_call_sid=telephony.external_call_sid,
                dialed_number=telephony.dialed_number or "",
                caller_number=telephony.caller_number,
                provider_call_sid=telephony.provider_call_sid,
                sip_call_id=telephony.sip_call_id,
                livekit_room_name=telephony.livekit_room_name or str(ctx.room.name),
            )
            if not init_res.accepted:
                log_event(
                    logger,
                    "livekit_call_init_failed",
                    session_id=telephony.external_call_sid,
                    level=logging.WARNING,
                    status=init_res.status_label,
                )
                await ctx.disconnect()
                return

            async def _cleanup_call(shutdown_reason: str) -> None:
                if bundle is not None:
                    await bundle.shutdown(shutdown_reason)

            ctx.add_shutdown_callback(_cleanup_call)

            await bundle.session.start(
                room=ctx.room,
                agent=bundle.agent,
            )
            await bundle.session.generate_reply(
                instructions="Greet the caller warmly as ANVAYA Hospital Reception and ask how you can help."
            )
        except Exception as exc:
            log_event(
                logger,
                "livekit_entrypoint_failed",
                session_id=str(ctx.room.name),
                level=logging.ERROR,
                error=type(exc).__name__,
            )
            if bundle is not None:
                await bundle.shutdown("entrypoint_error")
            else:
                await _close_resource(backend)
            raise

    agents.cli.run_app(
        agents.WorkerOptions(
            entrypoint_fnc=entrypoint,
            ws_url=cfg.livekit.url,
            api_key=cfg.livekit.api_key,
            api_secret=cfg.livekit.api_secret,
        )
    )


def _build_livekit_stt(config: VoiceAgentConfig, provider: str):
    if provider == "faster_whisper":
        from anvaya_voice.providers.livekit_local import LiveKitFasterWhisperSTT

        logger.info(
            "livekit_local_stt_configured model=%s compute_type=%s",
            config.speech.local_stt_model,
            config.speech.local_stt_compute_type,
        )
        return LiveKitFasterWhisperSTT(config.speech)
    if provider == "deepgram":
        from livekit.plugins import deepgram as lk_deepgram

        return lk_deepgram.STT(
            api_key=config.speech.deepgram_api_key,
            model="nova-3",
            language="multi",
        )
    if provider == "google":
        from livekit.plugins import google as lk_google

        return lk_google.STT(languages=["en-IN", "hi-IN", "kn-IN"])
    raise ConfigurationError(f"Unsupported LiveKit STT provider: {provider!r}")


def _build_livekit_tts(config: VoiceAgentConfig, provider: str):
    if provider == "windows_sapi":
        from anvaya_voice.providers.livekit_local import LiveKitWindowsSapiTTS

        logger.info(
            "livekit_local_tts_configured language=%s",
            config.speech.local_tts_language,
        )
        return LiveKitWindowsSapiTTS(config.speech)
    if provider == "edge_tts":
        from anvaya_voice.providers.livekit_local import LiveKitEdgeTTS

        logger.info(
            "livekit_edge_tts_configured language=%s",
            config.speech.local_tts_language,
        )
        return LiveKitEdgeTTS(config.speech)
    if provider == "cartesia":
        from livekit.plugins import cartesia as lk_cartesia

        return lk_cartesia.TTS(api_key=config.speech.cartesia_api_key)
    if provider == "elevenlabs":
        from livekit.plugins import elevenlabs as lk_elevenlabs

        return lk_elevenlabs.TTS(api_key=config.speech.elevenlabs_api_key)
    if provider == "google":
        from livekit.plugins import google as lk_google

        return lk_google.TTS(language="en-IN")
    if provider in {"azure", "azure_speech"}:
        raise ConfigurationError(
            "Azure AI Speech LiveKit plugin is not bundled in this environment without Azure SDK credentials."
        )
    raise ConfigurationError(f"Unsupported LiveKit TTS provider: {provider!r}")


def _build_livekit_llm(config: VoiceAgentConfig, provider: str):
    if provider == "ollama":
        from anvaya_voice.providers.livekit_local import LiveKitOllamaLLM

        logger.info(
            "livekit_local_llm_configured model=%s",
            config.llm.local_model,
        )
        return LiveKitOllamaLLM(config.llm)
    if provider == "gemini":
        from livekit.plugins import google as lk_google

        return lk_google.LLM(model=config.gemini.model, api_key=config.gemini.api_key)
    raise ConfigurationError(f"Unsupported LiveKit LLM provider: {provider!r}")
