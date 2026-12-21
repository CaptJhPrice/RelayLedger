"""Signed ingestion and producer status routes."""

from __future__ import annotations

import time
from collections import deque
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from relayledger.credentials import Credential, load_credential, reserve_nonce, resolve_secret
from relayledger.ingestion import accept_event
from relayledger.settings import Settings
from relayledger.signing import (
    SignedHeaders,
    WireError,
    headers_from,
    parse_event,
    read_body,
    verify,
)
from relayledger.wire import BookingData, BookingEvent

INGEST_PATH = "/api/v1/events"
SIGNING_PARAMETERS = [
    {"name": name, "in": "header", "required": True, "schema": {"type": "string"}}
    for name in ("X-RL-Key-Id", "X-RL-Timestamp", "X-RL-Nonce", "X-RL-Signature")
]


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: UUID
    retryable: bool


class AcceptedEvent(BaseModel):
    event_ref: UUID
    event_id: str
    duplicate: bool
    accepted_at: datetime
    jobs_created: int
    status_url: str
    request_id: UUID


class JobStatus(BaseModel):
    consumer_id: str
    state: str
    total_attempts: int


class EventStatus(BaseModel):
    event_ref: UUID
    event_id: str
    accepted_at: datetime
    jobs: list[JobStatus]
    request_id: UUID


class AnonymousLimits:
    """Bounded local per-process ingress budget before parsing body or looking up keys."""

    def __init__(self, capacity: int = 256, period: float = 1.0) -> None:
        self.capacity = capacity
        self.period = period
        self.arrivals: deque[float] = deque()

    def admit(self) -> None:
        now = time.monotonic()
        while self.arrivals and now - self.arrivals[0] >= self.period:
            self.arrivals.popleft()
        if len(self.arrivals) >= self.capacity:
            raise WireError("request_limit", 429, "Request rate exceeded")
        self.arrivals.append(now)


async def authenticate(
    connection: AsyncConnection,
    settings: Settings,
    headers: SignedHeaders,
    purpose: str,
    method: str,
    path: str,
    body: bytes,
) -> Credential:
    marker = await connection.execute(text("SELECT profile FROM rl_meta.profile"))
    if marker.scalars().all() != [settings.profile]:
        raise WireError("unavailable", 503, "Dependency unavailable")
    credential = await load_credential(connection, headers.key_id)
    secret = resolve_secret(settings.database, credential.secret_ref)
    verify(secret, headers, purpose, method, path, body)
    return credential


def signed_routes(settings: Settings, engine: AsyncEngine) -> APIRouter:
    router = APIRouter()
    limits = AnonymousLimits()
    event_schema = BookingEvent.model_json_schema()
    event_schema.pop("$defs", None)
    event_schema["properties"]["data"] = BookingData.model_json_schema()

    @router.post(
        INGEST_PATH,
        response_model=AcceptedEvent,
        status_code=202,
        responses={
            200: {"model": AcceptedEvent},
            401: {"model": ErrorBody},
            409: {"model": ErrorBody},
            413: {"model": ErrorBody},
            415: {"model": ErrorBody},
            422: {"model": ErrorBody},
            429: {"model": ErrorBody},
            503: {"model": ErrorBody},
        },
        openapi_extra={
            "parameters": SIGNING_PARAMETERS,
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": event_schema,
                        "example": {
                            "event_id": "evt_demo_1",
                            "type": "booking.created",
                            "schema_version": 1,
                            "occurred_at": "2026-12-21T08:00:00Z",
                            "data": {
                                "booking_ref": "B-1",
                                "check_in": "2027-02-01",
                                "check_out": "2027-02-03",
                                "guest_ref": "fictional-1",
                            },
                        },
                    }
                },
            },
        },
    )
    async def ingest(request: Request, response: Response) -> AcceptedEvent:
        limits.admit()
        headers = headers_from(request, path=INGEST_PATH, now=int(time.time()))
        body = await read_body(request)
        async with engine.begin() as connection:
            credential = await authenticate(
                connection, settings, headers, "ingest", "POST", INGEST_PATH, body
            )
        event = parse_event(body)
        accepted = await accept_event(
            engine, credential, headers, body, event, request.state.request_id
        )
        if accepted.duplicate:
            response.status_code = 200
        return AcceptedEvent(
            event_ref=accepted.event_ref,
            event_id=accepted.event_id,
            duplicate=accepted.duplicate,
            accepted_at=accepted.accepted_at,
            jobs_created=accepted.jobs_created,
            status_url=f"{INGEST_PATH}/{accepted.event_ref}/status",
            request_id=request.state.request_id,
        )

    @router.get(
        f"{INGEST_PATH}/{{event_ref}}/status",
        response_model=EventStatus,
        openapi_extra={"parameters": SIGNING_PARAMETERS},
        responses={401: {"model": ErrorBody}, 404: {"model": ErrorBody}, 503: {"model": ErrorBody}},
    )
    async def producer_status(event_ref: UUID, request: Request) -> EventStatus:
        limits.admit()
        path = f"{INGEST_PATH}/{event_ref}/status"
        headers = headers_from(request, path=path, now=int(time.time()))
        if request.headers.getlist("content-encoding"):
            raise WireError("invalid_body", 400, "Expected empty status body")
        async for chunk in request.stream():
            if chunk:
                raise WireError("invalid_body", 400, "Expected empty status body")
        async with engine.begin() as connection:
            credential = await authenticate(
                connection, settings, headers, "status", "GET", path, b""
            )
            await reserve_nonce(connection, credential, headers, b"")
            result = await connection.execute(
                text("""
                SELECT id,external_event_id,accepted_at FROM sender.events
                WHERE tenant_id=:tenant AND producer_id=:producer AND id=:event
            """),
                {
                    "tenant": credential.tenant_id,
                    "producer": credential.producer_id,
                    "event": event_ref,
                },
            )
            row = result.mappings().one_or_none()
            if row is not None:
                jobs = await connection.execute(
                    text("""
                    SELECT consumer_id,state,total_attempts FROM sender.jobs
                    WHERE tenant_id=:tenant AND event_id=:event ORDER BY consumer_id
                """),
                    {"tenant": credential.tenant_id, "event": event_ref},
                )
                return EventStatus(
                    event_ref=row["id"],
                    event_id=row["external_event_id"],
                    accepted_at=row["accepted_at"],
                    jobs=[JobStatus.model_validate(dict(job)) for job in jobs.mappings()],
                    request_id=request.state.request_id,
                )
        raise WireError("not_found", 404, "Event not found")

    return router
