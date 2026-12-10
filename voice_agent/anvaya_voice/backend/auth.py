"""Short-lived service JWT minting for Voice Agent -> Backend API calls.

Security rules (docs/integration-decisions.md):
- Service JWT authenticates the voice-agent service ONLY, never a patient.
- TTL is short (5-15 minutes).
- Never includes `supervisor:*` scopes.
"""

from __future__ import annotations

import time
from collections.abc import Sequence

import jwt

DEFAULT_VOICE_SCOPES: tuple[str, ...] = (
    "hospitals:read",
    "calls:write",
    "patients:lookup",
    "patients:verify",
    "patients:write",
    "journeys:read",
    "journeys:write",
    "appointments:read",
    "appointments:write",
    "knowledge:read",
    "safety:evaluate",
    "escalations:create",
    "notifications:create",
)


def mint_service_jwt(
    *,
    secret: str,
    issuer: str = "anvaya-voice-agent",
    audience: str = "anvaya-backend-api",
    subject: str = "anvaya-voice-worker",
    role: str = "voice_agent",
    hospital_id: str | None = None,
    branch_id: str | None = None,
    call_id: str | None = None,
    scopes: Sequence[str] = DEFAULT_VOICE_SCOPES,
    ttl_seconds: int = 600,
) -> str:
    """Mint a short-lived HS256 service JWT with required claims."""
    if not secret:
        raise ValueError("Service JWT signing secret must not be empty.")
    if not (300 <= ttl_seconds <= 900):
        raise ValueError("Service JWT TTL must be between 300 and 900 seconds.")
    if role != "voice_agent" or any(s.startswith("supervisor:") for s in scopes):
        raise ValueError("Voice agent service JWT must use role='voice_agent' and never carry supervisor:* scopes.")

    now = int(time.time())
    payload: dict[str, object] = {
        "iss": issuer,
        "aud": audience,
        "sub": subject,
        "role": role,
        "scopes": list(scopes),
        "iat": now,
        "exp": now + ttl_seconds,
    }
    if hospital_id:
        payload["hospital_id"] = hospital_id
    if branch_id:
        payload["branch_id"] = branch_id
    if call_id:
        payload["call_id"] = call_id

    return jwt.encode(payload, secret, algorithm="HS256")

