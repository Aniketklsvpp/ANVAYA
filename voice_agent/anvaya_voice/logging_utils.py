"""Structured logging utilities for ANVAYA voice agent."""

from __future__ import annotations

import json
import logging
import re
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
    "caller",
    "dialed",
    "forwarded",
    "diversion",
    "jio",
    "sip_from",
    "sip_to",
    "trunk_phone",
    "email",
    "transfer_target",
)

_INLINE_PHONE_RE = re.compile(r"\+91[\s\-]?\d{10}\b")
_INLINE_SIP_RE = re.compile(r"\bsips?:[^@\s>;\"']+@[^\s>;\"']+", re.IGNORECASE)


def _scrub_string(value: str) -> str:
    value = _INLINE_SIP_RE.sub("sip:[REDACTED]", value)
    return _INLINE_PHONE_RE.sub("+91[REDACTED]", value)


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
        elif isinstance(value, str):
            sanitized[key] = _scrub_string(value)
        else:
            sanitized[key] = value
    payload = {
        "ts": datetime.now(UTC).isoformat(),
        "event": event,
        "session_id": session_id,
        **sanitized,
    }
    logger.log(level, json.dumps(payload, default=str))
