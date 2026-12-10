"""Centralized domain and HTTP exceptions mapped to OpenAPI ErrorResponse."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import request_id_ctx


class AppError(Exception):
    """Base application error serialized into the OpenAPI ErrorResponse envelope."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or {}


def build_error_payload(
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Construct the exact ErrorResponse JSON envelope defined in contracts/openapi.yaml."""
    req_id = request_id_ctx.get() or str(uuid4())
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": req_id,
            "timestamp": datetime.now(UTC).isoformat(),
        }
    }


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=build_error_payload(exc.code, exc.message, exc.details),
    )


async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    code_map = {
        status.HTTP_400_BAD_REQUEST: "BAD_REQUEST",
        status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
        status.HTTP_403_FORBIDDEN: "FORBIDDEN",
        status.HTTP_404_NOT_FOUND: "RESOURCE_NOT_FOUND",
        status.HTTP_409_CONFLICT: "CONFLICT",
        status.HTTP_422_UNPROCESSABLE_CONTENT: "VALIDATION_ERROR",
        status.HTTP_429_TOO_MANY_REQUESTS: "RATE_LIMITED",
        status.HTTP_503_SERVICE_UNAVAILABLE: "SERVICE_UNAVAILABLE",
    }
    code = code_map.get(exc.status_code, f"HTTP_{exc.status_code}")
    message = exc.detail if isinstance(exc.detail, str) else "Request error"
    details: dict[str, Any] = exc.detail if isinstance(exc.detail, dict) else {}
    return JSONResponse(
        status_code=exc.status_code,
        content=build_error_payload(code, message, details),
    )


async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Return 400 when a required header (e.g., X-Hospital-ID, X-Branch-ID, Idempotency-Key)
    # is missing to match OpenAPI contract error semantics, and 422 for body/query validation.
    errors = exc.errors()
    missing_headers = [
        err for err in errors if len(err.get("loc", [])) >= 2 and err["loc"][0] == "header"
    ]
    status_code = (
        status.HTTP_400_BAD_REQUEST
        if missing_headers and len(missing_headers) == len(errors)
        else status.HTTP_422_UNPROCESSABLE_CONTENT
    )
    code = "BAD_REQUEST" if status_code == status.HTTP_400_BAD_REQUEST else "VALIDATION_ERROR"
    return JSONResponse(
        status_code=status_code,
        content=build_error_payload(
            code=code,
            message="Request validation failed.",
            details={"errors": [{"loc": list(e.get("loc", [])), "msg": e.get("msg"), "type": e.get("type")} for e in errors]},
        ),
    )


async def unhandled_exception_handler(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=build_error_payload("INTERNAL_SERVER_ERROR", "An unexpected internal error occurred."),
    )
