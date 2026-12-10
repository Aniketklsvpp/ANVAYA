"""Shared validation for signed provider webhooks."""

import hashlib
import hmac
import time

from fastapi import status

from app.core.exceptions import AppError


def compute_hmac_sha256_signature(raw_body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def verify_webhook_hmac(
    *,
    raw_body: bytes,
    signature_header: str | None,
    secret: str,
    timestamp_epoch: int | None = None,
    replay_ttl_seconds: int = 300,
) -> None:
    """Validate an HMAC-SHA256 signature and, when supplied, its freshness timestamp."""
    if not secret or not secret.strip():
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "WEBHOOK_SECRET_NOT_CONFIGURED",
            "Webhook verification secret is not configured.",
        )
    if not signature_header or not signature_header.strip():
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "INVALID_WEBHOOK_SIGNATURE",
            "Missing webhook signature header.",
        )
    provided = signature_header.strip().removeprefix("sha256=")
    expected = compute_hmac_sha256_signature(raw_body, secret)
    if not hmac.compare_digest(provided, expected):
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "INVALID_WEBHOOK_SIGNATURE",
            "Invalid webhook signature.",
        )
    if timestamp_epoch is not None and abs(int(time.time()) - timestamp_epoch) > replay_ttl_seconds:
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "WEBHOOK_TIMESTAMP_EXPIRED",
            "Webhook timestamp outside the allowed replay window.",
        )
