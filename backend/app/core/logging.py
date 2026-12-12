"""Structured logging with sensitive credential and verification secret redaction."""

import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime

request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)

_REDACT_PATTERNS = [
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-_\.]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r'("?(?:otp|otp_code|password|verification_token|jwt|secret)"?\s*[:=]\s*"?)[^",\s}]+', re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\bsips?:[^@\s>;\"']+@[^\s>;\"']+", re.IGNORECASE), "sip:[REDACTED]"),
    (re.compile(r"\+91[\s\-]?\d{10}\b"), "+91[REDACTED]"),
]


def redact_sensitive(text: str) -> str:
    """Scrub tokens, OTPs, and secrets from log text."""
    for pattern, repl in _REDACT_PATTERNS:
        text = pattern.sub(repl, text)
    return text


class JsonLogFormatter(logging.Formatter):
    """Structured JSON formatter emitting UTC timestamps and request correlation IDs."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive(record.getMessage()),
            "request_id": request_id_ctx.get(),
        }
        if hasattr(record, "extra_fields") and isinstance(record.extra_fields, dict):
            for k, v in record.extra_fields.items():
                if any(
                    s in k.lower()
                    for s in (
                        "password",
                        "token",
                        "otp",
                        "secret",
                        "jwt",
                        "caller_number",
                        "dialed_number",
                        "forwarded_from",
                        "jio",
                        "phone",
                    )
                ):
                    payload[k] = "[REDACTED]"
                else:
                    payload[k] = v
        if record.exc_info:
            payload["exception"] = redact_sensitive(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger for structured JSON output."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
