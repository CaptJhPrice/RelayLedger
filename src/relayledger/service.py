"""FastAPI application and minimal dependency health routes."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.middleware.trustedhost import TrustedHostMiddleware

from relayledger.database import verify_profile
from relayledger.settings import Settings
from relayledger.signing import WireError
from relayledger.telemetry import process_log


class Health(BaseModel):
    status: str


def service_app(
    title: str,
    settings: Settings,
    db: AsyncEngine,
    on_shutdown: Callable[[], Awaitable[None]] | None = None,
) -> FastAPI:

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            try:
                if on_shutdown:
                    await on_shutdown()
            finally:
                await db.dispose()

    logger = process_log("receiver" if title.endswith("receiver") else "sender")
    app = FastAPI(
        title=title,
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def request_identity(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.request_id = uuid4()
        started = time.monotonic()
        response = await call_next(request)
        logger.emit(
            "http_request",
            request_id=request.state.request_id,
            status=response.status_code,
            elapsed_ms=int((time.monotonic() - started) * 1000),
        )
        response.headers["X-Request-Id"] = str(request.state.request_id)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
        )
        return response

    def error_response(request: Request, error: WireError) -> JSONResponse:
        headers = {"Retry-After": "1"} if error.status == 429 else None
        return JSONResponse(
            status_code=error.status,
            headers=headers,
            content={
                "code": error.code,
                "message": error.safe_message,
                "request_id": str(request.state.request_id),
                "retryable": error.status in (429, 503),
            },
        )

    @app.exception_handler(WireError)
    async def wire_error(request: Request, error: WireError) -> JSONResponse:
        return error_response(request, error)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, error: SQLAlchemyError) -> JSONResponse:
        return error_response(
            request,
            WireError(
                "dependency_unavailable",
                503,
                "Dependency unavailable; retry using the original identity",
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        return error_response(request, WireError("invalid_request", 422, "Invalid request"))

    @app.get("/docs", response_class=HTMLResponse, include_in_schema=False)
    async def docs() -> HTMLResponse:
        return HTMLResponse(
            "<!doctype html><html lang='en'><head><meta charset='utf-8'><title>RelayLedger API</title></head><body><main><h1>RelayLedger API contract</h1><p><a href='/openapi.json'>OpenAPI JSON schema</a></p></main></body></html>"
        )

    @app.get("/health/live", response_model=Health)
    async def live() -> Health:
        return Health(status="live")

    @app.get(
        "/health/ready",
        response_model=Health,
        responses={503: {"model": Health}},
    )
    async def ready(response: Response) -> Health:
        try:
            if await verify_profile(db, settings.database):
                return Health(status="ready")
        except (SQLAlchemyError, TimeoutError):
            pass
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Health(status="unavailable")

    return app
