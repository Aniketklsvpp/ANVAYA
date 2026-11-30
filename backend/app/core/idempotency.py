"""Reusable tenant-scoped Idempotency-Key service."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
from typing import Any
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError
from app.models.reliability import IdempotencyRecord


def compute_request_hash(payload: Any) -> str:
    """Compute canonical SHA-256 hash of a JSON-serializable request payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IdempotencyService:
    """Persist and replay idempotent responses per (hospital_id, endpoint_key, idempotency_key)."""

    @staticmethod
    async def get_existing(
        db: AsyncSession,
        *,
        hospital_id: UUID,
        endpoint_key: str,
        idempotency_key: str,
        request_hash: str,
    ) -> tuple[int, dict[str, Any]] | None:
        result = await db.execute(
            select(IdempotencyRecord).where(
                IdempotencyRecord.hospital_id == hospital_id,
                IdempotencyRecord.endpoint_key == endpoint_key,
                IdempotencyRecord.idempotency_key == idempotency_key,
            )
        )
        record = result.scalar_one_or_none()
        if record is None:
            return None
        if record.request_hash != request_hash:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "IDEMPOTENCY_KEY_CONFLICT",
                "Idempotency-Key was reused with a different request payload.",
            )
        return record.response_status, record.response_body

    @staticmethod
    def store(
        db: AsyncSession,
        *,
        hospital_id: UUID,
        endpoint_key: str,
        idempotency_key: str,
        request_hash: str,
        response_status: int,
        response_body: dict[str, Any],
        ttl_hours: int = 24,
    ) -> IdempotencyRecord:
        record = IdempotencyRecord(
            hospital_id=hospital_id,
            endpoint_key=endpoint_key,
            idempotency_key=idempotency_key,
            request_hash=request_hash,
            response_status=response_status,
            response_body=response_body,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=ttl_hours),
        )
        db.add(record)
        return record
