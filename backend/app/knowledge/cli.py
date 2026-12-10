"""Explicit operator CLI for Phase 14 local-first RAG setup, backfill, and diagnostics."""

from __future__ import annotations

import argparse
import asyncio
import json

from app.core.config import get_settings
from app.database.session import AsyncSessionLocal
from app.knowledge.ingestion import backfill_knowledge_chunks, get_knowledge_subsystem_status
from app.seed import HOSPITAL_ID


def _download_model() -> None:
    settings = get_settings()
    if settings.embedding_provider.lower() != "local_onnx":
        print(f"Skipping ONNX model download because EMBEDDING_PROVIDER={settings.embedding_provider}.")
        return
    from huggingface_hub import hf_hub_download

    for fname in ("config.json", "tokenizer.json", settings.embedding_onnx_filename):
        path = hf_hub_download(
            repo_id=settings.embedding_model_id,
            filename=fname,
            local_files_only=False,
        )
        print(f"Cached {settings.embedding_model_id}/{fname} -> {path}")


async def _run_backfill() -> None:
    async with AsyncSessionLocal() as db:
        summary = await backfill_knowledge_chunks(db)
        print(json.dumps(summary, indent=2))


async def _run_status() -> None:
    async with AsyncSessionLocal() as db:
        status_resp = await get_knowledge_subsystem_status(db, hospital_id=HOSPITAL_ID)
        print(json.dumps(status_resp.model_dump(mode="json"), indent=2))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="ANVAYA Phase 14 Knowledge / RAG Setup CLI")
    parser.add_argument(
        "command",
        choices=["download-model", "backfill", "status"],
        help="Operation to execute.",
    )
    args = parser.parse_args(argv)
    if args.command == "download-model":
        _download_model()
    elif args.command == "backfill":
        asyncio.run(_run_backfill())
    elif args.command == "status":
        asyncio.run(_run_status())


if __name__ == "__main__":
    main()
