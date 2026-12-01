"""Request correlation ID middleware."""

import logging
from time import perf_counter
from uuid import uuid4

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.core.logging import request_id_ctx

logger = logging.getLogger("anvaya.http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attach a UUID request_id to every request context and emit structured access logs."""

    async def dispatch(self, request: Request, call_next) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid4())
        token = request_id_ctx.set(req_id)
        start = perf_counter()
        try:
            response = await call_next(request)
        finally:
            duration_ms = round((perf_counter() - start) * 1000, 2)
            logger.info(
                "http_request",
                extra={
                    "extra_fields": {
                        "method": request.method,
                        "path": request.url.path,
                        "duration_ms": duration_ms,
                    }
                },
            )
            request_id_ctx.reset(token)
        response.headers["X-Request-ID"] = req_id
        return response
