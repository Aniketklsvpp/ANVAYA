"""Tests for supervisor dashboard, persistent SSE Last-Event-ID replay, OpenAPI parity, and Postgres CI."""

import json
import os
from pathlib import Path
from uuid import uuid4

from fastapi.routing import APIRoute
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
import yaml

from app.api.v1.dashboard import stream_dashboard_events
from app.core.dependencies import TenantContext
from app.dashboard.events import RealtimeEventBroker
from app.seed import BRANCH_BGR_ID, BRANCH_WFD_ID, HOSPITAL_ID
from app.tests.conftest import (
    assert_matches_openapi,
    make_supervisor_headers,
    make_voice_headers,
)


@pytest.mark.asyncio
async def test_dashboard_endpoints_permissions_and_accuracy(client, test_settings):
    v_headers = make_voice_headers(test_settings)
    sup_headers = make_supervisor_headers(test_settings)

    # Voice agent rejected on supervisor endpoints
    assert (await client.get("/api/v1/dashboard/overview", headers=v_headers)).status_code == 403
    assert (await client.get("/api/v1/dashboard/calls", headers=v_headers)).status_code == 403
    assert (await client.get("/api/v1/dashboard/escalations", headers=v_headers)).status_code == 403
    assert (await client.get("/api/v1/dashboard/audit-logs", headers=v_headers)).status_code == 403

    # Create real call + escalation activity
    call = (
        await client.post(
            "/api/v1/calls",
            headers=v_headers,
            json={"external_call_sid": f"lk-{uuid4().hex}", "channel": "PSTN"},
        )
    ).json()
    await client.post(
        "/api/v1/escalations",
        headers={**v_headers, "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={
            "call_id": call["call_id"],
            "journey_id": call["journey_id"],
            "is_patient_verified": False,
            "reason_code": "CLINICAL_RED_FLAG",
            "severity": "CRITICAL",
            "summary": "Severe chest tightness reported.",
            "recommended_next_action": "Transfer to emergency triage.",
        },
    )

    r_ov = await client.get("/api/v1/dashboard/overview", headers=sup_headers)
    assert r_ov.status_code == 200
    ov = r_ov.json()
    assert ov["active_calls_count"] == 1
    assert ov["open_escalations_count"] == 1
    assert ov["critical_escalations_count"] == 1
    assert "failed_operations_count" not in ov
    assert "avg_response_latency_ms" not in ov
    assert_matches_openapi("GET", "/dashboard/overview", 200, ov)

    r_calls = await client.get("/api/v1/dashboard/calls", headers=sup_headers)
    assert r_calls.status_code == 200
    assert r_calls.json()["total"] == 1
    assert r_calls.json()["items"][0]["has_open_escalation"] is True
    assert_matches_openapi("GET", "/dashboard/calls", 200, r_calls.json())

    r_escs = await client.get("/api/v1/dashboard/escalations", headers=sup_headers)
    assert r_escs.status_code == 200
    assert r_escs.json()["total"] == 1
    assert_matches_openapi("GET", "/dashboard/escalations", 200, r_escs.json())

    r_aud = await client.get("/api/v1/dashboard/audit-logs", headers=sup_headers)
    assert r_aud.status_code == 200
    assert r_aud.json()["total"] >= 2
    assert_matches_openapi("GET", "/dashboard/audit-logs", 200, r_aud.json())


@pytest.mark.asyncio
async def test_sse_auth_persistent_replay_heartbeats_and_tenant_isolation(client, test_settings, db_session):
    v_headers = make_voice_headers(test_settings)
    sup_headers = make_supervisor_headers(test_settings)

    # Auth & role checks on SSE endpoint
    assert (await client.get("/api/v1/events/stream")).status_code == 401
    assert (await client.get("/api/v1/events/stream", headers=v_headers)).status_code == 403

    # Generate 2 persistent events in BGR branch and 1 in WFD branch
    c1 = (
        await client.post(
            "/api/v1/calls",
            headers=make_voice_headers(test_settings, branch_id=BRANCH_BGR_ID),
            json={"external_call_sid": f"lk-{uuid4().hex}", "channel": "PSTN"},
        )
    ).json()
    await client.post(
        "/api/v1/escalations",
        headers={**make_voice_headers(test_settings, branch_id=BRANCH_BGR_ID), "Idempotency-Key": f"idem-{uuid4().hex}"},
        json={
            "call_id": c1["call_id"],
            "journey_id": c1["journey_id"],
            "is_patient_verified": False,
            "reason_code": "EXPLICIT_HUMAN_REQUEST",
            "severity": "MODERATE",
            "summary": "Caller requested reception desk.",
            "recommended_next_action": "Connect reception desk.",
        },
    )
    await client.post(
        "/api/v1/calls",
        headers=make_voice_headers(test_settings, branch_id=BRANCH_WFD_ID),
        json={"external_call_sid": f"lk-{uuid4().hex}", "channel": "WEBRTC"},
    )

    # Simulate fresh broker after process restart (proving Last-Event-ID replay is DB-backed!)
    fresh_broker = RealtimeEventBroker()
    client.app.state.event_broker = fresh_broker

    class _FakeRequest:
        def __init__(self, app, checks_before_disconnect: int):
            self.app = app
            self._checks = 0
            self._limit = checks_before_disconnect

        async def is_disconnected(self) -> bool:
            self._checks += 1
            return self._checks > self._limit

    # Stream initial events + 1 heartbeat, then disconnect cleanly
    fast_settings = test_settings.model_copy(update={"sse_heartbeat_seconds": 0.05})
    resp1 = await stream_dashboard_events(
        request=_FakeRequest(client.app, checks_before_disconnect=4),  # type: ignore[arg-type]
        last_event_id=None,
        tenant=TenantContext(hospital_id=HOSPITAL_ID, branch_id=BRANCH_BGR_ID),
        _=None,  # type: ignore[arg-type]
        settings=fast_settings,
        db=db_session,
    )
    chunks: list[str] = []
    async for chunk in resp1.body_iterator:
        chunks.append(chunk if isinstance(chunk, str) else chunk.decode("utf-8"))
    stream_text = "".join(chunks)

    assert ": connected" in stream_text
    assert ": heartbeat" in stream_text
    assert "event: call.started" in stream_text
    assert "event: escalation.created" in stream_text

    # Parse emitted event IDs and verify branch isolation (WFD event NOT in BGR stream)
    data_lines = [line[6:] for line in stream_text.splitlines() if line.startswith("data: ")]
    parsed_events = [json.loads(dl) for dl in data_lines]
    assert len(parsed_events) == 2
    assert all(ev["branch_id"] == str(BRANCH_BGR_ID) for ev in parsed_events)
    assert all(ev["hospital_id"] == str(HOSPITAL_ID) for ev in parsed_events)

    # Reconnect passing Last-Event-ID = first event_id -> replays ONLY second event!
    first_event_id = parsed_events[0]["event_id"]
    resp2 = await stream_dashboard_events(
        request=_FakeRequest(client.app, checks_before_disconnect=2),  # type: ignore[arg-type]
        last_event_id=first_event_id,
        tenant=TenantContext(hospital_id=HOSPITAL_ID, branch_id=BRANCH_BGR_ID),
        _=None,  # type: ignore[arg-type]
        settings=fast_settings,
        db=db_session,
    )
    replay_chunks: list[str] = []
    async for chunk in resp2.body_iterator:
        replay_chunks.append(chunk if isinstance(chunk, str) else chunk.decode("utf-8"))
    replay_text = "".join(replay_chunks)
    replay_events = [
        json.loads(line[6:]) for line in replay_text.splitlines() if line.startswith("data: ")
    ]
    assert len(replay_events) == 1
    assert replay_events[0]["event_type"] == "escalation.created"

    # Cross-tenant isolation check via HTTP header mismatch -> 403 TENANT_MISMATCH
    r_cross = await client.get(
        "/api/v1/events/stream",
        headers={**sup_headers, "X-Hospital-ID": str(uuid4())},
    )
    assert r_cross.status_code == 403


def test_openapi_route_parity_36_of_36(client):
    spec_path = Path(__file__).resolve().parents[3] / "contracts" / "openapi.yaml"
    spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))

    expected_ops = {
        (method.upper(), f"/api/v1{path}")
        for path, item in spec["paths"].items()
        for method in item
        if method in {"get", "post", "put", "patch", "delete"}
    }
    fastapi_paths = client.app.openapi()["paths"]
    implemented_ops = {
        (method.upper(), path)
        for path, item in fastapi_paths.items()
        if path.startswith("/api/v1")
        for method in item
        if method in {"get", "post", "put", "patch", "delete"}
    }
    assert len(expected_ops) == 36
    assert expected_ops == implemented_ops


@pytest.mark.asyncio
async def test_postgres_jsonb_and_tables_when_configured(db_engine, seeded_data):
    pg_url = os.getenv("TEST_DATABASE_URL", "")
    if not pg_url.startswith("postgresql"):
        pytest.skip("TEST_DATABASE_URL is not configured for PostgreSQL; covered in GitHub Actions PostgreSQL 16 CI.")

    from sqlalchemy.exc import IntegrityError
    from app.models.events import RealtimeEventRecord
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    async with db_engine.connect() as conn:
        tables = (
            await conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
        ).scalars().all()
        assert len(tables) >= 28
        assert "realtime_events" in tables
        assert "appointments" in tables

        # Verify JSONB column type on realtime_events.payload
        col_type = (
            await conn.execute(
                text(
                    "SELECT data_type FROM information_schema.columns "
                    "WHERE table_name = 'realtime_events' AND column_name = 'payload'"
                )
            )
        ).scalar_one()
        assert col_type == "jsonb"

    # Verify PostgreSQL JSONB containment (@>) & FK enforcement
    pg_session_factory = async_sessionmaker(bind=db_engine, class_=AsyncSession, expire_on_commit=False)
    async with pg_session_factory() as session:
        evt = RealtimeEventRecord(
            event_id=f"evt_pg_{uuid4().hex[:10]}",
            event_type="queue.updated",
            hospital_id=HOSPITAL_ID,
            branch_id=BRANCH_BGR_ID,
            payload={"source": "pg_jsonb_test", "waiting": 3},
        )
        session.add(evt)
        await session.commit()

        matched = (
            await session.execute(
                text("SELECT event_id FROM realtime_events WHERE payload @> '{\"source\": \"pg_jsonb_test\"}'::jsonb")
            )
        ).scalar_one()
        assert matched == evt.event_id

    async with pg_session_factory() as bad_session:
        bad_session.add(
            RealtimeEventRecord(
                event_id=f"evt_bad_{uuid4().hex[:10]}",
                event_type="queue.updated",
                hospital_id=uuid4(),  # non-existent hospital FK
                payload={},
            )
        )
        with pytest.raises(IntegrityError):
            await bad_session.commit()
        await bad_session.rollback()
