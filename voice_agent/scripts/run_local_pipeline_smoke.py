"""Explicit synthetic-audio smoke test for the isolated local VoiceSession pipeline."""

from __future__ import annotations

import argparse
import asyncio
import io
import wave

from anvaya_voice.agent import create_local_session
from anvaya_voice.config import (
    BackendConfig,
    LLMConfig,
    SpeechConfig,
    VoiceAgentConfig,
)
from anvaya_voice.providers.llm import OllamaLLMProvider
from anvaya_voice.providers.stt import FasterWhisperSTTProvider
from anvaya_voice.providers.tts import WindowsSapiTTSProvider

_SYNTHETIC_UTTERANCE = (
    "Hello, this is a synthetic local test. I would like general appointment information."
)


def _isolated_config() -> VoiceAgentConfig:
    return VoiceAgentConfig(
        mode="local_mock",
        backend=BackendConfig(mode="mock"),
        llm=LLMConfig(provider="ollama"),
        speech=SpeechConfig(
            stt_provider="faster_whisper",
            tts_provider="windows_sapi",
            local_stt_model="tiny",
            local_stt_compute_type="int8",
            local_tts_language="en",
        ),
    )


async def _run_pipeline() -> None:
    session = create_local_session(
        _isolated_config(),
        session_id="synthetic-local-voice-smoke",
    )
    try:
        if not isinstance(session.stt, FasterWhisperSTTProvider):
            raise TypeError("The smoke test did not select the local Whisper provider.")
        if not isinstance(session.tts, WindowsSapiTTSProvider):
            raise TypeError("The smoke test did not select the local SAPI provider.")
        if not isinstance(session.llm, OllamaLLMProvider):
            raise TypeError("The smoke test did not select the local Ollama provider.")

        input_chunks = [
            chunk
            async for chunk in session.tts.synthesize(
                _SYNTHETIC_UTTERANCE,
                language="en",
            )
        ]
        if len(input_chunks) != 1 or input_chunks[0].is_mock:
            raise RuntimeError("Local SAPI did not create one real synthetic input WAV.")

        turn, output_chunks = await session.process_audio_turn(
            input_chunks[0].audio_bytes,
            language_hint="en",
        )
        caller_text = next(
            (
                message.content
                for message in reversed(session.context.history)
                if message.role == "user"
            ),
            "",
        )
        if not caller_text.strip() or not turn.reply_text.strip():
            raise RuntimeError("Local STT or Ollama returned an empty text result.")
        if (
            len(output_chunks) != 1
            or output_chunks[0].is_mock
            or not output_chunks[0].audio_bytes
        ):
            raise RuntimeError("Local SAPI did not produce non-mock response audio.")

        with wave.open(io.BytesIO(output_chunks[0].audio_bytes), "rb") as audio:
            valid_output_wav = (
                audio.getcomptype() == "NONE"
                and audio.getnchannels() == 1
                and audio.getsampwidth() == 2
                and 8_000 <= audio.getframerate() <= 48_000
                and audio.getnframes() > 0
            )
            response_sample_rate_hz = audio.getframerate()
        if not valid_output_wav:
            raise RuntimeError("Local SAPI response was not mono 16-bit PCM WAV at a supported rate.")
        print(
            "local_voice_pipeline=PASS; "
            f"synthetic_transcript_words={len(caller_text.split())}; "
            f"response_audio_chunks={len(output_chunks)}; "
            f"response_sample_rate_hz={response_sample_rate_hz}; "
            f"response_wav_bytes={len(output_chunks[0].audio_bytes)}; "
            "backend=mock; ollama=loopback; cloud_services=none"
        )
    finally:
        await session.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run a synthetic local Whisper -> Ollama -> SAPI smoke test."
    )
    parser.add_argument(
        "--run-local",
        action="store_true",
        help="Explicitly authorize local Ollama inference and synthetic SAPI audio generation.",
    )
    args = parser.parse_args()
    if not args.run_local:
        parser.error("Pass --run-local to execute this local-only smoke test.")
    try:
        asyncio.run(_run_pipeline())
    except (RuntimeError, TypeError, ValueError, TimeoutError, OSError, wave.Error) as exc:
        print(f"local_voice_pipeline=FAIL; error_type={type(exc).__name__}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
