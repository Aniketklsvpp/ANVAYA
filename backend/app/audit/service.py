"""Append-only operational and security audit logging service."""

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.common.enums import ActorType
from app.models.reliability import AuditLog

_SENSITIVE_KEYS = (
    "otp",
    "password",
    "token",
    "secret",
    "jwt",
    "authorization",
    "caller_number",
    "dialed_number",
    "transfer_target",
    "forwarded_from",
    "jio",
)


def _sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    if not metadata:
        return {}
    cleaned: dict[str, Any] = {}
    for k, v in metadata.items():
        if any(s in k.lower() for s in _SENSITIVE_KEYS):
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = _sanitize_metadata(v)
        else:
            cleaned[k] = v
    return cleaned


def record_audit_log(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    actor_type: ActorType | str,
    actor_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    call_id: UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an immutable audit log record within the current transaction."""
    entry = AuditLog(
        hospital_id=hospital_id,
        call_id=call_id,
        actor_type=str(actor_type),
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata_json=_sanitize_metadata(metadata),
    )
    db.add(entry)
    return entry
