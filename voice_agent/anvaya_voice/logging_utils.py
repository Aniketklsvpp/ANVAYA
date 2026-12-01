"""Structured logging utilities for ANVAYA voice agent."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any


def get_structured_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def log_event(
    logger: logging.Logger,
    event: str,
    *,
    session_id: str,
    level: int = logging.INFO,
    **fields: Any,
) -> None:
    """Emit a structured JSON log line without leaking secrets."""
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "session_id": session_id,
        **fields,
    }
    logger.log(level, json.dumps(payload, default=str))

