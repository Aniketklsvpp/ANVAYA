"""FastAPI application entrypoint, lifespan, middleware, and exception registration."""

import logging
from contextlib import asynccontextmanager
from typing import cast

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ExceptionHandler

from app.api.v1.receptionist import router as internal_receptionist_router
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import (
    AppError,
    app_error_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.logging import configure_logging
from app.dashboard.events import default_event_broker
from app.database.session import AsyncSessionLocal, check_db_health, engine
from app.middleware.request_context import RequestContextMiddleware

logger = logging.getLogger("anvaya.app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    db_ok = await check_db_health(app.state.session_factory)
    logger.info(
        "anvaya_startup",
        extra={"extra_fields": {"env": settings.app_env, "db_ready": db_ok}},
    )
    try:
        yield
    finally:
        await app.state.engine.dispose()
        logger.info("anvaya_shutdown")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the ANVAYA FastAPI modular monolith."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    app = FastAPI(
        title="ANVAYA Hospital Receptionist & Patient-Journey API",
        version=cfg.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.engine = engine
    app.state.session_factory = AsyncSessionLocal
    app.state.event_broker = default_event_broker
    app.state.receptionist_sessions = {}
    app.state.otp_sink = []

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_exception_handler(AppError, cast(ExceptionHandler, app_error_handler))
    app.add_exception_handler(HTTPException, cast(ExceptionHandler, http_exception_handler))
    app.add_exception_handler(RequestValidationError, cast(ExceptionHandler, validation_exception_handler))
    app.add_exception_handler(Exception, unhandled_exception_handler)

    app.include_router(api_v1_router, prefix=cfg.api_v1_prefix)
    if cfg.app_env.casefold() in {"dev", "development", "test"}:
        app.include_router(internal_receptionist_router, prefix=cfg.api_v1_prefix)
    return app


app = create_app()
