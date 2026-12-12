"""Pytest fixtures: isolated async test DB, seeded demo data, JWTs, and OpenAPI schema assertions."""

import os
from collections.abc import AsyncGenerator
from datetime import date, timedelta
from pathlib import Path
from uuid import UUID

import pytest
import pytest_asyncio
import yaml
from httpx import ASGITransport, AsyncClient
from openapi_schema_validator import OAS30Validator
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.security import create_service_jwt
from app.database.session import get_db_session
from app.main import create_app
from app.models import Base
from app.seed import BRANCH_BGR_ID, HOSPITAL_ID, seed_demo_hospital

_OPENAPI_PATH = Path(__file__).resolve().parents[3] / "contracts" / "openapi.yaml"
_OPENAPI_SPEC = yaml.safe_load(_OPENAPI_PATH.read_text(encoding="utf-8"))


def _expand_nullable_refs(node):
    """Support OpenAPI 3.0 author intent where `nullable: true` appears beside `$ref`."""
    if isinstance(node, dict):
        if "$ref" in node and node.get("nullable") is True:
            target = node["$ref"].split("/")[-1]
            resolved = dict(_OPENAPI_SPEC["components"]["schemas"][target])
            resolved["nullable"] = True
            if "enum" in resolved and None not in resolved["enum"]:
                resolved["enum"] = [*resolved["enum"], None]
            return resolved
        return {k: _expand_nullable_refs(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_expand_nullable_refs(item) for item in node]
    return node


def assert_matches_openapi(method: str, openapi_path: str, status_code: int, body: dict) -> None:
    """Validate an actual JSON response body against the committed OpenAPI 3.0.3 schema."""
    op = _OPENAPI_SPEC["paths"][openapi_path][method.lower()]
    resp_obj = op["responses"][str(status_code)]
    if "$ref" in resp_obj:
        ref_name = resp_obj["$ref"].split("/")[-1]
        resp_obj = _OPENAPI_SPEC["components"]["responses"][ref_name]
    schema = _expand_nullable_refs(resp_obj["content"]["application/json"]["schema"])
    full_schema = {**schema, "components": _expand_nullable_refs(_OPENAPI_SPEC["components"])}
    OAS30Validator(full_schema).validate(body)


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    return Settings(
        app_env="test",
        database_url="sqlite+aiosqlite:///./unused_override.db",
        jwt_secret_key="test-only-secret-key-at-least-32-bytes-long",
        otp_rate_limit_max_starts=5,
        otp_max_attempts=3,
        local_tts_edge_enabled=False,
        local_tts_provider="windows_sapi",
        local_tts_allow_sapi_fallback=True,
    )


@pytest_asyncio.fixture()
async def db_engine(tmp_path: Path):
    test_db_url = os.getenv("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'test_anvaya.db'}"
    engine = create_async_engine(test_db_url, future=True)
    if test_db_url.startswith("sqlite"):
        @event.listens_for(engine.sync_engine, "connect")
        def _enable_sqlite_fk(dbapi_conn, _conn_record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture()
async def session_factory(db_engine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=db_engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)


@pytest_asyncio.fixture()
async def db_session(session_factory) -> AsyncGenerator[AsyncSession, None]:
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture()
async def seeded_data(session_factory) -> dict[str, str]:
    async with session_factory() as session:
        return await seed_demo_hospital(session, base_date=date.today() + timedelta(days=1))


@pytest_asyncio.fixture()
async def client(test_settings: Settings, session_factory, seeded_data) -> AsyncGenerator[AsyncClient, None]:
    app = create_app(test_settings)
    app.state.session_factory = session_factory
    app.state.otp_sink = []

    async def _override_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[__import__("app.core.config", fromlist=["get_settings"]).get_settings] = lambda: test_settings

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        ac.app = app  # type: ignore[attr-defined]
        yield ac


def make_voice_headers(
    settings: Settings,
    *,
    hospital_id: UUID = HOSPITAL_ID,
    branch_id: UUID | None = BRANCH_BGR_ID,
    include_hospital_header: bool = True,
    include_branch_header: bool = True,
    token_hospital_id: UUID | None = HOSPITAL_ID,
    token_branch_id: UUID | None = None,
    scopes: list[str] | None = None,
) -> dict[str, str]:
    jwt_token = create_service_jwt(
        settings=settings,
        subject="voice-agent-test",
        role="voice_agent",
        hospital_id=token_hospital_id,
        branch_id=token_branch_id,
        scopes=scopes or [
            "calls:write",
            "patients:lookup",
            "patients:verify",
            "patients:write",
            "appointments:write",
            "journeys:write",
            "safety:evaluate",
            "escalations:create",
            "notifications:create",
        ],
    )
    headers = {"Authorization": f"Bearer {jwt_token}"}
    if include_hospital_header:
        headers["X-Hospital-ID"] = str(hospital_id)
    if include_branch_header and branch_id is not None:
        headers["X-Branch-ID"] = str(branch_id)
    return headers


def make_supervisor_headers(
    settings: Settings,
    *,
    hospital_id: UUID = HOSPITAL_ID,
) -> dict[str, str]:
    jwt_token = create_service_jwt(
        settings=settings,
        subject="supervisor-jane",
        role="supervisor",
        hospital_id=hospital_id,
        scopes=["supervisor:read", "supervisor:write", "journeys:write"],
    )
    return {
        "Authorization": f"Bearer {jwt_token}",
        "X-Hospital-ID": str(hospital_id),
    }
