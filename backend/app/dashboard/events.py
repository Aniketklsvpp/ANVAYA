"""Durable DB-backed realtime event publisher and async SSE subscriber broker."""

import asyncio
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.enums import RealtimeEventType
from app.database.base import utcnow
from app.models.events import RealtimeEventRecord

_PHI_FORBIDDEN_KEYS = {"otp", "otp_code", "password", "token", "jwt", "full_name", "phone_number", "date_of_birth"}


def _sanitize_event_payload(payload: dict[str, Any] | None) -> dict[str, Any]:
    if not payload:
        return {}
    return {
        k: ("[REDACTED]" if k.lower() in _PHI_FORBIDDEN_KEYS else v)
        for k, v in payload.items()
    }


@dataclass(frozen=True)
class PublishedEvent:
    seq: int
    event_id: str
    event_type: str
    hospital_id: UUID
    branch_id: UUID | None
    occurred_at: datetime
    payload: dict[str, Any]

    def to_sse_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "hospital_id": str(self.hospital_id),
            "branch_id": str(self.branch_id) if self.branch_id else None,
            "occurred_at": self.occurred_at.isoformat(),
            "payload": self.payload,
        }


class RealtimeEventBroker:
    """Per-hospital async fan-out broker paired with durable PostgreSQL event persistence."""

    def __init__(self) -> None:
        self._subscribers: dict[UUID, set[asyncio.Queue[PublishedEvent]]] = defaultdict(set)

    def subscribe(self, hospital_id: UUID) -> asyncio.Queue[PublishedEvent]:
        q: asyncio.Queue[PublishedEvent] = asyncio.Queue(maxsize=256)
        self._subscribers[hospital_id].add(q)
        return q

    def unsubscribe(self, hospital_id: UUID, q: asyncio.Queue[PublishedEvent]) -> None:
        subs = self._subscribers.get(hospital_id)
        if subs:
            subs.discard(q)
            if not subs:
                self._subscribers.pop(hospital_id, None)

    def fan_out(self, event: PublishedEvent) -> None:
        for q in list(self._subscribers.get(event.hospital_id, ())):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass


# Global broker instance (app.state.event_broker may override or reference this)
default_event_broker = RealtimeEventBroker()


async def persist_realtime_event(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None,
    event_type: RealtimeEventType,
    payload: dict[str, Any],
) -> PublishedEvent:
    """Persist a realtime event inside the active DB transaction and return its sequence record."""
    now = utcnow()
    event_id = f"evt_{uuid4().hex[:16]}"
    clean_payload = _sanitize_event_payload(payload)
    record = RealtimeEventRecord(
        event_id=event_id,
        event_type=event_type.value,
        hospital_id=hospital_id,
        branch_id=branch_id,
        payload=clean_payload,
        occurred_at=now,
    )
    db.add(record)
    await db.flush()
    return PublishedEvent(
        seq=record.seq,
        event_id=record.event_id,
        event_type=record.event_type,
        hospital_id=record.hospital_id,
        branch_id=record.branch_id,
        occurred_at=record.occurred_at,
        payload=clean_payload,
    )


async def fetch_replay_events(
    db: AsyncSession,
    *,
    hospital_id: UUID,
    branch_id: UUID | None = None,
    last_event_id: str | None = None,
    limit: int = 200,
) -> list[PublishedEvent]:
    """Query persisted events strictly after `last_event_id` within tenant scope."""
    after_seq = 0
    if last_event_id and last_event_id.strip():
        cursor_row = (
            await db.execute(
                select(RealtimeEventRecord.seq).where(
                    RealtimeEventRecord.hospital_id == hospital_id,
                    RealtimeEventRecord.event_id == last_event_id.strip(),
                )
            )
        ).scalar_one_or_none()
        if cursor_row is None:
            return []
        after_seq = int(cursor_row)

    stmt = select(RealtimeEventRecord).where(
        RealtimeEventRecord.hospital_id == hospital_id,
        RealtimeEventRecord.seq > after_seq,
    )
    if branch_id is not None:
        stmt = stmt.where(RealtimeEventRecord.branch_id == branch_id)
    stmt = stmt.order_by(RealtimeEventRecord.seq.asc()).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()

    return [
        PublishedEvent(
            seq=r.seq,
            event_id=r.event_id,
            event_type=r.event_type,
            hospital_id=r.hospital_id,
            branch_id=r.branch_id,
            occurred_at=r.occurred_at,
            payload=dict(r.payload or {}),
        )
        for r in rows
    ]
