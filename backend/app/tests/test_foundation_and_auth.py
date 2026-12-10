"""Tests for health, DB connectivity, JWT auth, tenant/branch isolation, and seed idempotency."""

from uuid import uuid4

import jwt
import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.security import create_service_jwt
from app.main import create_app
from app.models.tenant import Hospital
from app.seed import BRANCH_BGR_ID, BRANCH_WFD_ID, HOSPITAL_ID, seed_demo_hospital
from app.tests.conftest import assert_matches_openapi, make_voice_headers


def test_production_app_does_not_mount_internal_receptionist_api():
    app = create_app(
        Settings(
            app_env="production",
            jwt_secret_key="production-only-test-secret-with-32-bytes",
        )
    )
    assert not any(
        route.path.startswith("/api/v1/receptionist")
        for route in app.routes
        if hasattr(route, "path")
    )


def test_production_settings_reject_default_or_short_jwt_secret():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="production",
            jwt_secret_key="dev-only-insecure-secret-change-in-prod-32bytes",
        )
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production", jwt_secret_key="too-short")


def test_production_settings_accept_unique_jwt_secret():
    settings = Settings(
        _env_file=None,
        app_env="production",
        jwt_secret_key="production-only-test-secret-with-32-bytes",
    )
    assert settings.jwt_secret_key.endswith("bytes")


@pytest.mark.asyncio
async def test_health_endpoint_and_db_readiness(client):
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert_matches_openapi("GET", "/health", 200, body)


@pytest.mark.asyncio
async def test_health_returns_503_when_db_unavailable(client):
    bad_engine = create_async_engine("sqlite+aiosqlite:///file:nonexistent_mode_ro?mode=ro&uri=true")
    orig_factory = client.app.state.session_factory
    client.app.state.session_factory = async_sessionmaker(bind=bad_engine)
    try:
        resp = await client.get("/api/v1/health")
        assert resp.status_code == 503
        assert_matches_openapi("GET", "/health", 503, resp.json())
    finally:
        client.app.state.session_factory = orig_factory
        await bad_engine.dispose()


@pytest.mark.asyncio
async def test_jwt_validation_rejects_expired_bad_sig_and_alg_none(client, test_settings):
    # Missing token
    r_missing = await client.get(f"/api/v1/hospitals/{HOSPITAL_ID}/branches", headers={"X-Hospital-ID": str(HOSPITAL_ID)})
    assert r_missing.status_code == 401
    assert_matches_openapi("GET", "/hospitals/{hospital_id}/branches", 401, r_missing.json())

    # Expired token
    expired = create_service_jwt(settings=test_settings, subject="expired", ttl_seconds=-10)
    r_exp = await client.get(
        f"/api/v1/hospitals/{HOSPITAL_ID}/branches",
        headers={"Authorization": f"Bearer {expired}", "X-Hospital-ID": str(HOSPITAL_ID)},
    )
    assert r_exp.status_code == 401

    # Invalid signature
    bad_sig = jwt.encode(
        {"iss": test_settings.voice_agent_jwt_issuer, "aud": test_settings.voice_agent_jwt_audience, "sub": "x", "iat": 1, "exp": 9999999999},
        "wrong-secret-key-that-is-32-bytes!",
        algorithm="HS256",
    )
    r_bad = await client.get(
        f"/api/v1/hospitals/{HOSPITAL_ID}/branches",
        headers={"Authorization": f"Bearer {bad_sig}", "X-Hospital-ID": str(HOSPITAL_ID)},
    )
    assert r_bad.status_code == 401

    # Algorithm 'none'
    alg_none = jwt.encode(
        {"iss": test_settings.voice_agent_jwt_issuer, "aud": test_settings.voice_agent_jwt_audience, "sub": "x", "iat": 1, "exp": 9999999999},
        "",
        algorithm="none",
    )
    r_none = await client.get(
        f"/api/v1/hospitals/{HOSPITAL_ID}/branches",
        headers={"Authorization": f"Bearer {alg_none}", "X-Hospital-ID": str(HOSPITAL_ID)},
    )
    assert r_none.status_code == 401


@pytest.mark.asyncio
async def test_missing_tenant_header_and_cross_tenant_isolation(client, test_settings):
    # Missing X-Hospital-ID -> 400 BAD_REQUEST
    headers_no_hosp = make_voice_headers(test_settings, include_hospital_header=False)
    r_no_hdr = await client.get("/api/v1/departments", headers=headers_no_hosp)
    assert r_no_hdr.status_code == 400
    assert r_no_hdr.json()["error"]["code"] == "BAD_REQUEST"

    # Token bound to HOSPITAL_ID trying to query another hospital -> 403 TENANT_MISMATCH
    other_hospital = uuid4()
    headers_mismatch = make_voice_headers(
        test_settings,
        hospital_id=other_hospital,
        token_hospital_id=HOSPITAL_ID,
    )
    r_mismatch = await client.get("/api/v1/departments", headers=headers_mismatch)
    assert r_mismatch.status_code == 403
    assert r_mismatch.json()["error"]["code"] == "TENANT_MISMATCH"

    # Branch mismatch between JWT branch_id and X-Branch-ID -> 403 TENANT_MISMATCH
    headers_br_mismatch = make_voice_headers(
        test_settings,
        hospital_id=HOSPITAL_ID,
        branch_id=BRANCH_BGR_ID,
        token_branch_id=BRANCH_WFD_ID,
    )
    r_br = await client.get("/api/v1/departments", headers=headers_br_mismatch)
    assert r_br.status_code == 403
    assert r_br.json()["error"]["code"] == "TENANT_MISMATCH"


@pytest.mark.asyncio
async def test_hospital_resolution_and_branch_isolation(client, test_settings):
    headers = make_voice_headers(test_settings, include_hospital_header=False, include_branch_header=False)
    r_res = await client.get("/api/v1/hospitals/resolve", params={"did_number": "+918040001100"}, headers=headers)
    assert r_res.status_code == 200
    body = r_res.json()
    assert body["hospital_id"] == str(HOSPITAL_ID)
    assert body["branch"]["branch_id"] == str(BRANCH_BGR_ID)
    assert_matches_openapi("GET", "/hospitals/resolve", 200, body)

    # Branch isolation: Whitefield doctors do not appear under Bannerghatta header
    h_bgr = make_voice_headers(test_settings, branch_id=BRANCH_BGR_ID)
    r_bgr_docs = await client.get("/api/v1/doctors", headers=h_bgr)
    assert r_bgr_docs.status_code == 200
    assert all(d["branch_id"] == str(BRANCH_BGR_ID) for d in r_bgr_docs.json()["doctors"])

    h_wfd = make_voice_headers(test_settings, branch_id=BRANCH_WFD_ID)
    r_wfd_docs = await client.get("/api/v1/doctors", headers=h_wfd)
    assert r_wfd_docs.status_code == 200
    assert all(d["branch_id"] == str(BRANCH_WFD_ID) for d in r_wfd_docs.json()["doctors"])


@pytest.mark.asyncio
async def test_seed_is_idempotent(db_session, seeded_data):
    await seed_demo_hospital(db_session)
    count = (await db_session.execute(select(func.count()).select_from(Hospital))).scalar_one()
    assert count == 1
