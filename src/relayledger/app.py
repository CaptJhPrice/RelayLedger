"""FastAPI application and minimal dependency health routes."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.middleware.trustedhost import TrustedHostMiddleware

from relayledger.api import signed_routes
from relayledger.database import make_engine, verify_profile
from relayledger.settings import Settings
from relayledger.signing import WireError


class Health(BaseModel):
    status: str


def create_app(settings: Settings, engine: AsyncEngine | None = None) -> FastAPI:
    db = engine if engine is not None else make_engine(settings.database, "api")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        yield
        await db.dispose()

    app = FastAPI(
        title="RelayLedger",
        version="0.1.0",
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    app.include_router(signed_routes(settings, db))

    @app.middleware("http")
    async def request_identity(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.request_id = uuid4()
        response = await call_next(request)
        response.headers["X-Request-Id"] = str(request.state.request_id)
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
