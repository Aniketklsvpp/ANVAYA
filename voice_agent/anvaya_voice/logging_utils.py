"""Structured logging utilities for ANVAYA voice agent."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

_SENSITIVE_KEY_MARKERS = (
    "token",
    "secret",
    "password",
    "otp",
    "authorization",
    "transcript",
    "utterance",
    "patient_request",
    "full_name",
    "phone",
    "caller_number",
    "email",
)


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
    """Emit a structured JSON log line without leaking secrets or PHI."""
    sanitized: dict[str, Any] = {}
    for key, value in fields.items():
        lowered = key.lower()
        if any(marker in lowered for marker in _SENSITIVE_KEY_MARKERS):
            sanitized[key] = "[REDACTED]"
        else:
            sanitized[key] = value
    payload = {
        "ts": datetime.now(UTC).isoformat(),
        "event": event,
        "session_id": session_id,
        **sanitized,
    }
    logger.log(level, json.dumps(payload, default=str))

