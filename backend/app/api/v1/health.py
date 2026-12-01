"""Health and database readiness endpoint."""

from datetime import datetime, timezone

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.common.schemas import HealthResponse
from app.core.config import get_settings
from app.core.exceptions import build_error_payload
from app.database.session import check_db_health

router = APIRouter(tags=["System"])


@router.get("/health", response_model=HealthResponse)
async def get_health(request: Request) -> HealthResponse | JSONResponse:
    """Report application and database readiness."""
    settings = get_settings()
    session_factory = getattr(request.app.state, "session_factory", None)
    db_ok = await check_db_health(session_factory) if session_factory else await check_db_health()
    if not db_ok:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=build_error_payload(
                code="SERVICE_UNAVAILABLE",
                message="Database readiness check failed.",
                details={"database": "unavailable"},
            ),
        )
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        timestamp=datetime.now(timezone.utc),
    )
