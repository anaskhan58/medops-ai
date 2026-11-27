"""HTTP middleware: request ids + one structured log line per request, and security headers.

The access log records the ROUTE TEMPLATE (/api/v1/patients/{patient_id}), never the raw
path or query string, so ids, search terms and other request data stay out of the logs.
"""

import logging
import re
import time
import uuid

from fastapi import FastAPI, Request
from starlette.responses import Response

from app.core.config import Settings

log = logging.getLogger("medops.http")
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_DOCS_PATHS = ("/docs", "/redoc", "/openapi.json")


def _security_headers(response: Response, path: str, settings: Settings) -> None:
    h = response.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Referrer-Policy", "no-referrer")
    if not path.startswith(_DOCS_PATHS):  # Swagger UI loads its own scripts and styles
        # JSON API: nothing may be loaded, framed or executed from these responses.
        h.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
    if path.startswith("/api/"):
        h.setdefault("Cache-Control", "no-store")  # responses can contain patient data
    if settings.hsts_enabled:
        h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")


def install(app: FastAPI, settings: Settings) -> None:
    @app.middleware("http")
    async def request_context(request: Request, call_next) -> Response:
        incoming = request.headers.get("x-request-id", "")
        request_id = incoming if _REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex
        request.state.request_id = request_id
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            log.exception(
                "unhandled error",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "route": _route(request),
                },
            )
            raise
        response.headers["X-Request-ID"] = request_id
        _security_headers(response, request.url.path, settings)
        log.info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "route": _route(request),
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - start) * 1000, 1),
            },
        )
        return response


API_PREFIX = "/api/v1"


def _route(request: Request) -> str:
    """Route template. FastAPI 0.165 includes routers lazily, so the matched route's path
    is relative to the include prefix: put the API prefix back."""
    template = getattr(request.scope.get("route"), "path", None)
    if template is None:
        return "unmatched"
    if request.url.path.startswith(API_PREFIX) and not template.startswith(API_PREFIX):
        template = API_PREFIX + template
    return template
