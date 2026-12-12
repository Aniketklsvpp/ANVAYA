"""Phase 13.2 comprehensive LiveKit runtime, spoken confirmation, safety, multilingual, and failure tests."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import uuid
import wave
from dataclasses import replace
from typing import Any

import httpx
import pytest
from anvaya_voice.backend import MockBackendClient
from anvaya_voice.backend.interface import (
    AvailableSlot,
    BackendOperationResult,
)
from anvaya_voice.backend.openapi_adapter import OpenAPIBackendAdapter
from anvaya_voice.config import (
    BackendConfig,
    LiveKitConfig,
    LLMConfig,
    SpeechConfig,
    VoiceAgentConfig,
)
from anvaya_voice.livekit_runner import (
    _dispatch_pending_confirmation_prompt,
    _handle_livekit_user_turn,
    create_livekit_session_bundle,
)
from anvaya_voice.logging_utils import log_event
from anvaya_voice.providers.livekit_local import (
    LiveKitFasterWhisperSTT,
    LiveKitOllamaLLM,
    LiveKitWindowsSapiTTS,
    _ollama_messages,
    _ollama_tool_schema,
)
from anvaya_voice.providers.tts import WindowsSapiTTSProvider
from anvaya_voice.telephony import get_livekit_readiness_report
from anvaya_voice.tools import (
    AnvayaToolExecutor,
    SafetyOverrideBlockedError,
    build_livekit_tool_handlers,
)
from livekit import agents, rtc
from livekit.agents import llm, stt
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS, APIConnectOptions


def _local_livekit_config() -> VoiceAgentConfig:
    return VoiceAgentConfig(
        mode="livekit",
        livekit=LiveKitConfig(url="wss://livekit.invalid", api_key="k", api_secret="s"),
        llm=LLMConfig(provider="ollama", local_base_url="http://127.0.0.1:11434", local_model="qwen2.5:1.5b"),
        speech=SpeechConfig(
            stt_provider="faster_whisper",
            tts_provider="windows_sapi",
            local_stt_model="tiny",
            local_stt_compute_type="int8",
            local_tts_language="en",
        ),
    )


class _ScriptedLiveKitLLM(llm.LLM):
    """Minimal scripted LiveKit LLM driving real AgentSession tool calls without network calls."""

    def __init__(self, script: list[list[llm.ChatChunk]]) -> None:
        super().__init__()
        self._script = list(script)
        self.calls: list[dict[str, Any]] = []

    def chat(
        self,
        *,
        chat_ctx: llm.ChatContext,
        tools: list[llm.Tool] | None = None,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
        parallel_tool_calls: Any = None,
        tool_choice: Any = None,
        extra_kwargs: Any = None,
    ) -> llm.LLMStream:
        self.calls.append(
            {
                "num_items": len(chat_ctx.items),
                "tool_names": [getattr(t, "__name__", "") for t in (tools or [])],
                "tool_choice": tool_choice,
            }
        )
        chunks = self._script.pop(0) if self._script else [
            llm.ChatChunk(id="done", delta=llm.ChoiceDelta(content="Completed."))
        ]
        return _ScriptedLLMStream(self, chat_ctx=chat_ctx, tools=tools or [], conn_options=conn_options, chunks=chunks)


class _ScriptedLLMStream(llm.LLMStream):
    def __init__(self, llm_provider: _ScriptedLiveKitLLM, *, chat_ctx, tools, conn_options, chunks) -> None:
        super().__init__(llm_provider, chat_ctx=chat_ctx, tools=tools, conn_options=conn_options)
        self._chunks = chunks

    async def _run(self) -> None:
        for chunk in self._chunks:
            self._event_ch.send_nowait(chunk)


def test_ollama_llm_handles_livekit_tool_choice_and_chat_context_items(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executor = AnvayaToolExecutor(backend=MockBackendClient(), session_id="schema-check")
    tools = [agents.function_tool(fn) for fn in build_livekit_tool_handlers(executor)]
    assert len(tools) == 14
    for tool in tools:
        schema = _ollama_tool_schema(tool)
        assert schema["type"] == "function"
        assert "parameters" in schema["function"]

    seen_payloads: list[dict[str, Any]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_payloads.append(json.loads(req.content))
        return httpx.Response(
            200,
            headers={"content-type": "application/x-ndjson"},
            content=json.dumps({"message": {"content": "Okay"}, "done": True}) + "\n",
        )

    transport = httpx.MockTransport(handler)
    orig_client = httpx.AsyncClient
    monkeypatch.setattr(
        "anvaya_voice.providers.livekit_local.httpx.AsyncClient",
        lambda *a, **kw: orig_client(*a, **{**kw, "transport": transport}),
    )

    chat_ctx = llm.ChatContext.empty()
    chat_ctx.add_message(role="user", content="Hello")
    chat_ctx.insert(
        [
            llm.AgentHandoff(old_agent_id="old", new_agent_id="new"),
            llm.AgentConfigUpdate(instructions="updated"),
        ]
    )
    serialized = _ollama_messages(chat_ctx)
    assert serialized == [{"role": "user", "content": "Hello"}]

    provider = LiveKitOllamaLLM(LLMConfig(provider="ollama", local_timeout_seconds=45.0))

    async def exercise_choices() -> None:
        s_none = provider.chat(chat_ctx=chat_ctx, tools=tools, tool_choice="none", parallel_tool_calls=False)
        assert s_none._timeout_seconds == 45.0
        _ = [c async for c in s_none]

        s_auto = provider.chat(chat_ctx=chat_ctx, tools=tools, tool_choice="auto")
        _ = [c async for c in s_auto]

        s_named = provider.chat(
            chat_ctx=chat_ctx,
            tools=tools,
            tool_choice={"type": "function", "function": {"name": "discover_departments"}},
        )
        _ = [c async for c in s_named]

    asyncio.run(exercise_choices())
    assert "tools" not in seen_payloads[0]
    assert len(seen_payloads[1]["tools"]) == 14
    assert [t["function"]["name"] for t in seen_payloads[2]["tools"]] == ["discover_departments"]


def _make_slot_backend() -> tuple[MockBackendClient, list[AvailableSlot]]:
    slots = [
        AvailableSlot(
            slot_id="slot-card-1",
            consultation_type="IN_PERSON",
            doctor_name="Dr. Arjun Rao",
            department_name="Cardiology",
            start_time="2026-12-04T10:00:00+05:30",
            end_time="2026-12-04T10:20:00+05:30",
            available=True,
        ),
        AvailableSlot(
            slot_id="slot-card-2",
            consultation_type="TELECONSULTATION",
            doctor_name="Dr. Meera Nair",
            department_name="Cardiology",
            start_time="2026-12-04T11:00:00+05:30",
            end_time="2026-12-04T11:20:00+05:30",
            available=True,
        ),
    ]

    class _SlotBackend(MockBackendClient):
        async def check_availability(self, query):
            res = await super().check_availability(query)
            return BackendOperationResult(
                accepted=True,
                status_label="available",
                message=res.message,
                is_mock=True,
                details={"available_slots": list(slots)},
            )

    return _SlotBackend(), slots


def test_real_agent_session_executes_tools_speaks_prompt_and_closes_cleanly() -> None:
    backend, slots = _make_slot_backend()
    slot_id = slots[0].slot_id
    scripted_llm = _ScriptedLiveKitLLM(
        [
            # Turn 1 step 1: check availability so backend slot metadata is cached
            [
                llm.ChatChunk(
                    id="c1",
                    delta=llm.ChoiceDelta(
                        tool_calls=[
                            llm.FunctionToolCall(
                                call_id="tc-avail",
                                name="check_slot_availability",
                                arguments=json.dumps({"department": "Cardiology"}),
                            )
                        ]
                    ),
                )
            ],
            # Turn 1 step 2: stage booking (will return CONFIRMATION_REQUIRED & queue deterministic session.say)
            [
                llm.ChatChunk(
                    id="c2",
                    delta=llm.ChoiceDelta(
                        tool_calls=[
                            llm.FunctionToolCall(
                                call_id="tc-stage",
                                name="book_appointment",
                                arguments=json.dumps({"slot_id": slot_id, "consultation_type": "IN_PERSON", "explicit_confirmation": True}),
                            )
                        ]
                    ),
                )
            ],
            # Turn 1 final text after tool
            [llm.ChatChunk(id="c3", delta=llm.ChoiceDelta(content="Please confirm if you want me to proceed."))],
            # Turn 2 after spoken prompt completed and caller said yes -> execute confirmed booking
            [
                llm.ChatChunk(
                    id="c4",
                    delta=llm.ChoiceDelta(
                        tool_calls=[
                            llm.FunctionToolCall(
                                call_id="tc-commit",
                                name="book_appointment",
                                arguments=json.dumps({"slot_id": slot_id, "consultation_type": "IN_PERSON", "explicit_confirmation": True}),
                            )
                        ]
                    ),
                )
            ],
            [llm.ChatChunk(id="c5", delta=llm.ChoiceDelta(content="Your Cardiology appointment is booked."))],
        ]
    )

    async def drive() -> None:
        bundle = create_livekit_session_bundle(
            _local_livekit_config(),
            session_id="lk-agentsession-int-1",
            backend=backend,
            llm_plugin=scripted_llm,
            tts_plugin=LiveKitWindowsSapiTTS(SpeechConfig(tts_provider="windows_sapi")) if os.name == "nt" else None,
        )
        async with bundle.session:
            await bundle.session.start(bundle.agent)
            turn1 = bundle.session.run(user_input="Please book a cardiology slot.")
            await turn1
            assert bundle.executor.pending_action_confirmation is not None
            # Spoken deterministic confirmation prompt completed cleanly via SpeechHandle
            assert bundle.executor.pending_action_confirmation.prompt_status == "COMPLETED"
            assert "Dr. Arjun Rao" in bundle.executor.pending_action_confirmation.spoken_prompt_text
            assert backend.recorded_actions == []

            turn2 = bundle.session.run(user_input="Yes, please confirm.")
            await turn2
            assert [act for act, _ in backend.recorded_actions] == ["book_appointment"]
            assert bundle.executor.pending_action_confirmation is None
        await bundle.shutdown("room disconnected")
        # Duplicate shutdown is strictly idempotent
        await bundle.shutdown("room disconnected")
        assert bundle.spec.llm_provider == "ollama"
        assert isinstance(bundle.session.stt, stt.StreamAdapter)

    asyncio.run(drive())


def test_booking_confirmation_safety_matrix() -> None:
    # 1. Confirm before prompt completion (STAGED & DISPATCHED) fails closed
    backend, slots = _make_slot_backend()
    ex = AnvayaToolExecutor(backend=backend, session_id="matrix-1")
    asyncio.run(ex.check_availability(department="Cardiology"))
    slot = slots[0]
    p1 = {"slot_id": slot.slot_id, "consultation_type": slot.consultation_type}
    staged = asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload=p1, explicit_confirmation=True))
    fp = staged.details["action_fingerprint"]
    assert "Dr. Arjun Rao" in staged.details["confirmation_prompt"]
    ex.observe_caller_utterance("yes")
    res_premature = asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload=p1, explicit_confirmation=True))
    assert res_premature.accepted is False
    assert backend.recorded_actions == []

    # 2. Dispatched but not completed -> still rejected
    ex.mark_confirmation_prompt_dispatched(fp)
    ex.observe_caller_utterance("yes")
    res_still_speaking = asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload=p1, explicit_confirmation=True))
    assert res_still_speaking.accepted is False

    # 3. Interrupted during confirmation speech -> blocked, subsequent yes rejected
    ex.mark_confirmation_prompt_interrupted(fp)
    ex.observe_caller_utterance("yes")
    res_interrupted = asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload=p1, explicit_confirmation=True))
    assert res_interrupted.accepted is False
    assert ex.pending_action_confirmation.prompt_status == "INTERRUPTED"

    # 4. Complete prompt, then caller says "no" -> clears pending
    ex.pending_action_confirmation = None
    staged2 = asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload=p1, explicit_confirmation=True))
    fp2 = staged2.details["action_fingerprint"]
    ex.mark_confirmation_prompt_completed(fp2)
    ex.observe_caller_utterance("no cancel")
    assert ex.pending_action_confirmation is None

    # 5. Ambiguous utterance invalidates pending
    staged3 = asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload=p1, explicit_confirmation=True))
    ex.mark_confirmation_prompt_completed(staged3.details["action_fingerprint"])
    ex.observe_caller_utterance("hmm what is the fee first?")
    assert ex.pending_action_confirmation is None

    # 6. Changing appointment details invalidates prior confirmation
    staged4 = asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload=p1, explicit_confirmation=True))
    ex.mark_confirmation_prompt_completed(staged4.details["action_fingerprint"])
    ex.observe_caller_utterance("yes confirm")
    changed_payload = {"slot_id": slots[1].slot_id, "consultation_type": slots[1].consultation_type}
    res_changed = asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload=changed_payload, explicit_confirmation=True))
    assert res_changed.accepted is False
    assert res_changed.details["action_fingerprint"] != staged4.details["action_fingerprint"]
    assert backend.recorded_actions == []

    # 7. Consultation type mismatch against cached backend slot rejected
    bad_ctype = asyncio.run(
        ex.execute_confirmed_action(
            action_type="book_appointment",
            payload={"slot_id": slot.slot_id, "consultation_type": "TELECONSULTATION"},
            explicit_confirmation=True,
        )
    )
    assert bad_ctype.accepted is False
    assert bad_ctype.status_label == "CONSULTATION_TYPE_MISMATCH"

    # 8. Confirm cleanly -> succeeds; replayed stale confirmation without re-staging fails closed
    staged5 = asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload=p1, explicit_confirmation=True))
    fp5 = staged5.details["action_fingerprint"]
    used_key = ex.pending_action_confirmation.idempotency_key
    ex.mark_confirmation_prompt_completed(fp5)
    ex.observe_caller_utterance("yes confirm")
    booked = asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload=p1, explicit_confirmation=True))
    assert booked.accepted is True
    assert len(backend.recorded_actions) == 1

    # Replaying stale idempotency key requires fresh confirmation and never commits automatically
    replay = asyncio.run(
        ex.execute_confirmed_action(
            action_type="book_appointment",
            payload=p1,
            explicit_confirmation=True,
            idempotency_key=used_key,
        )
    )
    assert replay.accepted is False
    assert len(backend.recorded_actions) == 1

    # 9. Safety ESCALATE wipes staged action and blocks routine booking
    ex.mark_confirmation_prompt_completed(replay.details["action_fingerprint"])
    ex.observe_caller_utterance("yes confirm")
    asyncio.run(ex.evaluate_turn_safety("I have severe chest pain"))
    assert ex.pending_action_confirmation is None
    with pytest.raises(SafetyOverrideBlockedError):
        asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload=p1, explicit_confirmation=True))


def test_multilingual_switching_and_safety_inside_livekit_turns() -> None:
    class _SpyAgent:
        def __init__(self) -> None:
            self.instructions: list[str] = []

        async def update_instructions(self, instructions: str) -> None:
            self.instructions.append(instructions)

    class _SpySession:
        def __init__(self) -> None:
            self.said: list[str] = []
            self.current_agent = _SpyAgent()

        def say(self, text: str, *, allow_interruptions: bool, add_to_chat_ctx: bool = True):
            self.said.append(text)
            return None

    from livekit.agents import StopResponse

    backend = MockBackendClient()
    ex = AnvayaToolExecutor(backend=backend, session_id="lang-lk-1")
    sess = _SpySession()

    # Switch EN -> KN -> Hinglish updates executor active_language
    asyncio.run(_handle_livekit_user_turn(ex, sess, "Hello, I want to book an appointment."))
    assert ex.active_language == "en"
    asyncio.run(_handle_livekit_user_turn(ex, sess, "ನನಗೆ ಕಾರ್ಡಿಯಾಲಜಿ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬೇಕು"))
    assert ex.active_language == "kn"
    assert "ACTIVE CALLER LANGUAGE MODE: kn." in sess.current_agent.instructions[-1]
    asyncio.run(_handle_livekit_user_turn(ex, sess, "ji"))
    assert ex.active_language == "kn"
    asyncio.run(_handle_livekit_user_turn(ex, sess, "Namaste, mujhe kal appointment chahiye"))
    assert ex.active_language == "hinglish"

    # Kanglish emergency escalates in Kanglish cleanly without claiming transfer
    with pytest.raises(StopResponse):
        asyncio.run(_handle_livekit_user_turn(ex, sess, "nange ede novu aagtide, usiradoke aagtilla"))
    assert ex.safety_escalated is True
    assert ex.active_language == "kanglish"
    assert len(backend.recorded_handoffs) == 1
    assert "transfer" not in sess.said[0].casefold()


@pytest.mark.skipif(os.name != "nt", reason="Windows SAPI + local Whisper check is Windows-host verified.")
def test_voice_agent_venv_local_stt_and_tts_audio_roundtrip() -> None:
    cfg = SpeechConfig(
        stt_provider="faster_whisper",
        tts_provider="windows_sapi",
        local_stt_model="tiny",
        local_stt_compute_type="int8",
        local_tts_language="en",
    )
    stt_adapter = LiveKitFasterWhisperSTT(cfg)
    tts_adapter = LiveKitWindowsSapiTTS(cfg)
    assert isinstance(stt_adapter.model, str)

    # 1. Generate synthetic English WAV via local SAPI in voice_agent/.venv
    sapi = WindowsSapiTTSProvider(default_language="en")
    async def run_audio() -> tuple[str, list[bytes]]:
        chunks = [c async for c in sapi.synthesize("Cardiology appointment tomorrow morning.", language="en")]
        wav_bytes = chunks[0].audio_bytes
        with wave.open(io.BytesIO(wav_bytes), "rb") as w:
            frame = rtc.AudioFrame(
                data=w.readframes(w.getnframes()),
                sample_rate=w.getframerate(),
                num_channels=w.getnchannels(),
                samples_per_channel=w.getnframes(),
            )
        speech_evt = await stt_adapter.recognize(frame, language="en")
        transcript_text = speech_evt.alternatives[0].text if speech_evt.alternatives else ""

        # Silent frames must return empty alternatives safely without crashing
        silent_frame = rtc.AudioFrame(
            data=b"\x00\x00" * 1600,
            sample_rate=16_000,
            num_channels=1,
            samples_per_channel=1600,
        )
        silent_evt = await stt_adapter.recognize(silent_frame, language="en")
        assert isinstance(silent_evt.alternatives, list)

        # Output audio stream produces valid 24kHz PCM bytes
        out_frames: list[bytes] = []
        stream = tts_adapter.synthesize("Your appointment slot is ready.")
        async for ev in stream:
            out_frames.append(bytes(ev.frame.data))
        await stt_adapter.aclose()
        await tts_adapter.aclose()
        return transcript_text, out_frames

    transcript, pcm_chunks = asyncio.run(run_audio())
    assert "cardiology" in transcript.casefold()
    assert len(pcm_chunks) >= 1 and sum(len(c) for c in pcm_chunks) > 0


def test_readiness_report_and_structured_log_redaction(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if os.name == "nt":
        import pyttsx3

        class _EnglishVoice:
            name = "English test voice"
            id = "test-en"
            languages = []

        class _FakeSapiEngine:
            def getProperty(self, name: str) -> list[_EnglishVoice]:
                assert name == "voices"
                return [_EnglishVoice()]

            def stop(self) -> None:
                pass

        monkeypatch.setattr(pyttsx3, "init", lambda **_kwargs: _FakeSapiEngine())

    report = get_livekit_readiness_report(_local_livekit_config())
    assert report["stt_provider"] == "faster_whisper"
    assert report["tts_provider"] == "windows_sapi"
    assert report["llm_provider"] == "ollama"
    assert report["llm_configured"] is True
    assert report["pstn_ready"] is False
    if (
        os.name == "nt"
        and "kn" not in get_livekit_readiness_report(_local_livekit_config())["tts_installed_languages"]
    ):
        assert report["stt_configured"] is True
        assert report["tts_configured"] is True
        assert report["local_runtime_ready"] is True
        assert "en" in report["tts_installed_languages"]

    test_logger = logging.getLogger("anvaya_voice.test_redaction")
    with caplog.at_level(logging.INFO, logger="anvaya_voice.test_redaction"):
        log_event(
            test_logger,
            "redaction_check",
            session_id="sess-red",
            verification_token="super-secret-jwt",
            patient_request="My chest hurts",
            caller_number="+919999999999",
            safe_code="CONFIRMATION_REQUIRED",
        )
    text = caplog.text
    assert "super-secret-jwt" not in text
    assert "My chest hurts" not in text
    assert "+919999999999" not in text
    assert "CONFIRMATION_REQUIRED" in text


def test_livekit_configuration_does_not_claim_pstn_operational() -> None:
    config = _local_livekit_config()
    disabled_sip = replace(
        config,
        speech=replace(config.speech, tts_provider="mock"),
        telephony_enabled=False,
        livekit=LiveKitConfig(
            url="wss://sandbox.example.invalid",
            api_key="synthetic-test-key",
            api_secret="synthetic-test-secret",
            sip_trunk_id="synthetic-trunk",
            sip_dispatch_rule_id="synthetic-dispatch-rule",
            sip_inbound_enabled=False,
        ),
    )
    disabled_report = get_livekit_readiness_report(disabled_sip)
    assert disabled_report["pstn_ready"] is False
    assert disabled_report["readiness_tiers"]["tier3_livekit_runtime_configured"] is True
    assert disabled_report["readiness_tiers"]["tier4_sip_trunk_and_dispatch_configured"] is False
    assert disabled_report["readiness_tiers"]["tier5_external_pstn_carrier_ready"] is False

    enabled_sip = replace(
        disabled_sip,
        telephony_enabled=True,
        livekit=replace(disabled_sip.livekit, sip_inbound_enabled=True),
    )
    report = get_livekit_readiness_report(enabled_sip)
    assert report["pstn_ready"] is False
    assert report["sip_trunk_configured"] is True
    assert report["sip_dispatch_configured"] is True
    assert report["readiness_tiers"]["tier4_sip_trunk_and_dispatch_configured"] is True
    assert report["readiness_tiers"]["tier5_external_pstn_carrier_ready"] is False
    assert "External PSTN/carrier verification" in report["missing_external_dependencies"]


def test_openapi_adapter_aclose_and_dispatch_interrupt_fail_closed() -> None:
    closed = {"flag": False}

    class _TrackedAsyncClient(httpx.AsyncClient):
        async def aclose(self) -> None:
            closed["flag"] = True
            await super().aclose()

    adapter = OpenAPIBackendAdapter(
        BackendConfig(
            mode="live",
            base_url="http://127.0.0.1:8000/api/v1",
            service_jwt_secret="test-only-ephemeral-secret-at-least-32-bytes",
            hospital_id=str(uuid.uuid4()),
            branch_id=str(uuid.uuid4()),
        ),
        async_httpx_client=_TrackedAsyncClient(base_url="http://127.0.0.1:8000/api/v1"),
    )
    asyncio.run(adapter.aclose())
    assert closed["flag"] is True

    # Dispatching prompt whose SpeechHandle finishes with interrupted=True marks prompt INTERRUPTED
    class _InterruptedHandle:
        interrupted = True

        def exception(self):
            return None

        def add_done_callback(self, cb):
            cb(self)

    class _InterruptingSession:
        def say(self, text: str, *, allow_interruptions: bool, add_to_chat_ctx: bool = True):
            return _InterruptedHandle()

    ex = AnvayaToolExecutor(backend=MockBackendClient(), session_id="int-fail-closed")
    asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload={"slot_id": "s1", "consultation_type": "IN_PERSON"}, explicit_confirmation=True))
    _dispatch_pending_confirmation_prompt(ex, _InterruptingSession())
    assert ex.pending_action_confirmation is not None
    assert ex.pending_action_confirmation.prompt_status == "INTERRUPTED"
    ex.observe_caller_utterance("yes")
    res = asyncio.run(ex.execute_confirmed_action(action_type="book_appointment", payload={"slot_id": "s1", "consultation_type": "IN_PERSON"}, explicit_confirmation=True))
    assert res.accepted is False


def test_agent_session_emergency_bypasses_llm_and_hindi_kannada_sapi_honesty() -> None:
    from anvaya_voice.providers.tts import UnsupportedTTSLanguageError

    backend = MockBackendClient()
    scripted_llm = _ScriptedLiveKitLLM([])

    async def drive() -> None:
        bundle = create_livekit_session_bundle(
            _local_livekit_config(),
            session_id="lk-safety-halt-1",
            backend=backend,
            llm_plugin=scripted_llm,
            tts_plugin=LiveKitWindowsSapiTTS(SpeechConfig(tts_provider="windows_sapi")) if os.name == "nt" else None,
        )
        async with bundle.session:
            await bundle.session.start(bundle.agent)
            turn = bundle.session.run(user_input="ನನಗೆ ತೀವ್ರ ಎದೆ ನೋವು ಇದೆ")
            await asyncio.wait_for(turn, timeout=15.0)
            assert bundle.executor.safety_escalated is True
            assert len(backend.recorded_handoffs) == 1
            assert scripted_llm.calls == []
        await asyncio.wait_for(bundle.shutdown("room disconnected"), timeout=10.0)

    asyncio.run(drive())

    if (
        os.name == "nt"
        and "kn" not in get_livekit_readiness_report(_local_livekit_config())["tts_installed_languages"]
    ):
        # 1. Core WindowsSapiTTSProvider propagates typed UnsupportedTTSLanguageError (never silently fakes English)
        raw_sapi = WindowsSapiTTSProvider(default_language="en")

        async def _check_raw_unsupported(lang: str) -> None:
            with pytest.raises(UnsupportedTTSLanguageError):
                async for _ in raw_sapi.synthesize("ನಮಸ್ಕಾರ, ನಾನು ಸಹಾಯ ಮಾಡಬಲ್ಲೆ", language=lang):
                    pass

        asyncio.run(asyncio.wait_for(_check_raw_unsupported("kn"), timeout=10.0))
        asyncio.run(asyncio.wait_for(_check_raw_unsupported("hi"), timeout=10.0))

        # 2. LiveKitWindowsSapiTTS follows explicit fallback contract cleanly within bounded timeout
        tts_adapter = LiveKitWindowsSapiTTS(SpeechConfig(tts_provider="windows_sapi"))

        async def _try_kn_livekit_honesty() -> list[bytes]:
            frames: list[bytes] = []
            async with tts_adapter.synthesize("ನಮಸ್ಕಾರ, ನಾನು ಸಹಾಯ ಮಾಡಬಲ್ಲೆ") as stream:
                async for ev in stream:
                    frames.append(bytes(ev.frame.data))
            await tts_adapter.aclose()
            return frames

        fallback_frames = asyncio.run(asyncio.wait_for(_try_kn_livekit_honesty(), timeout=15.0))
        assert len(fallback_frames) >= 1 and sum(len(frame) for frame in fallback_frames) > 0
