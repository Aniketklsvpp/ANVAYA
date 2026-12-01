"""Supervisor dashboard REST endpoints and tenant-scoped SSE real-time stream."""

import asyncio
import json
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.enums import CallStatus, EscalationStatus, SafetyRiskLevel
from app.core.config import Settings, get_settings
from app.core.dependencies import (
    TenantContext,
    get_tenant_context,
    require_roles,
    require_scopes,
)
from app.core.security import ServicePrincipal
from app.dashboard import service as dashboard_service
from app.dashboard.events import default_event_broker, fetch_replay_events
from app.database.session import AsyncSessionLocal, get_db_session
from app.schemas.dashboard import (
    AuditLogListResponse,
    DashboardCallsResponse,
    DashboardEscalationsResponse,
    DashboardOverviewResponse,
)

router = APIRouter(tags=["Dashboard"])


@router.get(
    "/dashboard/overview",
    response_model=DashboardOverviewResponse,
    dependencies=[Depends(require_scopes("supervisor:read"))],
)
async def get_dashboard_overview(
    tenant: TenantContext = Depends(get_tenant_context),
    _: ServicePrincipal = Depends(require_roles("supervisor")),
    db: AsyncSession = Depends(get_db_session),
) -> DashboardOverviewResponse:
    return await dashboard_service.get_dashboard_overview(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
    )


@router.get(
    "/dashboard/calls",
    response_model=DashboardCallsResponse,
    dependencies=[Depends(require_scopes("supervisor:read"))],
)
async def list_dashboard_calls(
    status_filter: CallStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    tenant: TenantContext = Depends(get_tenant_context),
    _: ServicePrincipal = Depends(require_roles("supervisor")),
    db: AsyncSession = Depends(get_db_session),
) -> DashboardCallsResponse:
    return await dashboard_service.list_dashboard_calls(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/dashboard/escalations",
    response_model=DashboardEscalationsResponse,
    dependencies=[Depends(require_scopes("supervisor:read"))],
)
async def list_dashboard_escalations(
    status_filter: EscalationStatus | None = Query(default=None, alias="status"),
    severity: SafetyRiskLevel | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    tenant: TenantContext = Depends(get_tenant_context),
    _: ServicePrincipal = Depends(require_roles("supervisor")),
    db: AsyncSession = Depends(get_db_session),
) -> DashboardEscalationsResponse:
    return await dashboard_service.list_dashboard_escalations(
        db,
        hospital_id=tenant.hospital_id,
        branch_id=tenant.branch_id,
        status_filter=status_filter,
        severity_filter=severity,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/dashboard/audit-logs",
    response_model=AuditLogListResponse,
    dependencies=[Depends(require_scopes("supervisor:read"))],
)
async def list_audit_logs(
    resource_type: str | None = Query(default=None),
    resource_id: str | None = Query(default=None),
    call_id: UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    tenant: TenantContext = Depends(get_tenant_context),
    _: ServicePrincipal = Depends(require_roles("supervisor")),
    db: AsyncSession = Depends(get_db_session),
) -> AuditLogListResponse:
    return await dashboard_service.list_audit_logs(
        db,
        hospital_id=tenant.hospital_id,
        resource_type=resource_type,
        resource_id=resource_id,
        call_id=call_id,
        limit=limit,
        offset=offset,
    )


@router.get("/events/stream", dependencies=[Depends(require_scopes("supervisor:read"))])
async def stream_dashboard_events(
    request: Request,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    tenant: TenantContext = Depends(get_tenant_context),
    _: ServicePrincipal = Depends(require_roles("supervisor")),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Stream tenant-scoped Server-Sent Events with durable Last-Event-ID replay and heartbeats."""
    broker = getattr(request.app.state, "event_broker", default_event_broker)
    session_factory = getattr(request.app.state, "session_factory", AsyncSessionLocal)
    # Fetch replay events in a short-lived session so SSE never pins a DB pool connection
    async with session_factory() as replay_db:
        replay_events = await fetch_replay_events(
            replay_db,
            hospital_id=tenant.hospital_id,
            branch_id=tenant.branch_id,
            last_event_id=last_event_id,
        )
    queue = broker.subscribe(tenant.hospital_id)
    heartbeat_interval = settings.sse_heartbeat_seconds

    async def _event_generator():
        last_sent_seq = 0
        try:
            # 1. Emit initial connection comment so clients confirm live stream immediately
            yield ": connected\n\n"

            # 2. Replay persisted missed events after Last-Event-ID
            for ev in replay_events:
                if await request.is_disconnected():
                    return
                last_sent_seq = max(last_sent_seq, ev.seq)
                yield f"id: {ev.event_id}\nevent: {ev.event_type}\ndata: {json.dumps(ev.to_sse_dict())}\n\n"

            # 3. Stream live tenant/branch-scoped events with heartbeats
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(queue.get(), timeout=heartbeat_interval)
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
                    continue

                if ev.seq <= last_sent_seq:
                    continue
                if tenant.branch_id is not None and ev.branch_id != tenant.branch_id:
                    continue
                last_sent_seq = ev.seq
                yield f"id: {ev.event_id}\nevent: {ev.event_type}\ndata: {json.dumps(ev.to_sse_dict())}\n\n"
        except asyncio.CancelledError:
            return
        finally:
            broker.unsubscribe(tenant.hospital_id, queue)

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
