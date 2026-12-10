"""CLI entry point for ANVAYA voice agent (LiveKit worker or local text simulation)."""

from __future__ import annotations

import argparse
import asyncio
import sys

from anvaya_voice.agent import create_local_session, run_livekit_worker
from anvaya_voice.config import ConfigurationError, VoiceAgentConfig


async def _run_local_text_loop(config: VoiceAgentConfig) -> int:
    session = create_local_session(config)
    print(
        f"ANVAYA Local Text Simulation (session={session.session_id}, "
        f"stt={session.stt.provider_name}[live={session.stt.is_live_service}], "
        f"tts={session.tts.provider_name}[live={session.tts.is_live_service}], "
        f"llm={session.llm.provider_name}[live={session.llm.is_live_service}])"
    )
    print("Type 'exit' or 'quit' to end. Type '/barge-in' to simulate caller interruption.\n")

    greeting_chunks = await session.start()
    print("ANVAYA:", " ".join(c.text_spoken for c in greeting_chunks))

    while True:
        try:
            user_input = input("CALLER: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if user_input.lower() in {"exit", "quit"}:
            break
        if user_input == "/barge-in":
            await session.handle_barge_in()
            print("[system] Barge-in triggered.")
            continue

        result, chunks = await session.process_text_turn(user_input)
        spoken = " ".join(c.text_spoken for c in chunks)
        print(
            f"ANVAYA [{result.language.value} | {result.topic.value}]: {spoken}"
        )
        if result.escalate_to_human:
            print("[system] Escalation was triggered; this session is not connected to human staff.")

    await session.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ANVAYA Voice Agent Runner")
    parser.add_argument(
        "--local-text",
        action="store_true",
        help="Run interactive local text simulation without LiveKit/audio hardware.",
    )
    parser.add_argument(
        "--livekit",
        action="store_true",
        help=(
            "Run the LiveKit Agents worker (requires LIVEKIT_* and explicitly "
            "configured non-mock providers)."
        ),
    )
    args = parser.parse_args(argv)
    config = VoiceAgentConfig.from_env()

    if args.livekit or (not args.local_text and config.mode == "livekit"):
        try:
            run_livekit_worker(config)
            return 0
        except ConfigurationError as exc:
            print(f"Configuration error: {exc}", file=sys.stderr)
            return 2

    try:
        return asyncio.run(_run_local_text_loop(config))
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

