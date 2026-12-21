"""Server-scoped console data and operator replay."""

from __future__ import annotations

import base64
import csv
import io
import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Self
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from relayledger.auth import request_actor, require_tenant_role
from relayledger.database import make_engine, verify_profile
from relayledger.policies import safe_csv_cell
from relayledger.replay import replay_job
from relayledger.settings import Settings
from relayledger.signing import WireError


class EventSummary(BaseModel):
    event_ref: UUID
    event_id: str
    type: str
    producer_id: str
    payload_sha256: str
    accepted_at: datetime
    jobs_total: int
    delivered: int
    dead: int
    booking_ref: str | None = None

    delivery_state: str = "pending"

    @model_validator(mode="after")
    def derive(self) -> Self:
        if self.dead:
            self.delivery_state = "attention"
        elif self.jobs_total and self.delivered == self.jobs_total:
            self.delivery_state = "delivered"
        elif self.delivered:
            self.delivery_state = "partial"
        return self


class EventPage(BaseModel):
    items: list[EventSummary]
    next_cursor: str | None
    observed_at: datetime


class JobInfo(BaseModel):
    id: UUID
    consumer_id: str
    state: str
    cycle: int
    generation: int
    total_attempts: int
    row_version: int
    receipt_id: UUID | None
    last_error_code: str | None
    available_at: datetime
    lease_until: datetime | None
    completed_at: datetime | None


class ReceiverFact(BaseModel):
    consumer_id: str
    receipt_id: UUID
    reservation_id: UUID
    created_at: datetime


class ReceiverEvidence(BaseModel):
    status: str
    observed_at: datetime
    reservations: list[ReceiverFact]


class EventDetail(EventSummary):
    jobs: list[JobInfo]
    receiver_evidence: ReceiverEvidence


class DeadLetterInfo(BaseModel):
    id: UUID
    event_id: UUID
    consumer_id: str
    cycle: int
    total_attempts: int
    last_error_code: str | None
    row_version: int
    completed_at: datetime


class DeadLetterPage(BaseModel):
    items: list[DeadLetterInfo]
    next_cursor: str | None
    observed_at: datetime


class ReplayBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=256)


class ReplayResponse(BaseModel):
    job_id: UUID
    cycle: int
    row_version: int
    audit_id: int


def encode_cursor(tenant: UUID, stamp: datetime, reference: UUID) -> str:
    return (
        base64.urlsafe_b64encode(
            json.dumps(
                [str(tenant), stamp.isoformat(), str(reference)],
                separators=(",", ":"),
            ).encode()
        )
        .decode()
        .rstrip("=")
    )


def decode_cursor(tenant: UUID, cursor: str) -> tuple[datetime, UUID]:
    try:
        if len(cursor) > 256:
            raise ValueError("cursor too long")
        raw = base64.b64decode(cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True)
        scope, stamp, reference = json.loads(raw)
        if UUID(scope) != tenant:
            raise ValueError("scope mismatch")
        instant = datetime.fromisoformat(stamp)
        if instant.tzinfo is None:
            raise ValueError("missing timezone")
        return instant, UUID(reference)
    except (ValueError, TypeError, UnicodeError) as exc:
        raise WireError("invalid_cursor", 400, "Invalid cursor") from exc


SUMMARY_SELECT = """
    SELECT e.id AS event_ref,e.external_event_id AS event_id,e.type,e.producer_id,e.sha256 AS payload_sha256,e.accepted_at,e.summary->>'booking_ref' AS booking_ref,
        count(j.id) AS jobs_total,
        count(j.id) FILTER(WHERE j.state='delivered') AS delivered,
        count(j.id) FILTER(WHERE j.state='dead') AS dead
    FROM sender.events e LEFT JOIN sender.jobs j ON (e.tenant_id,e.id)=(j.tenant_id,j.event_id)
"""


async def events_page(
    connection: AsyncConnection,
    tenant: UUID,
    limit: int,
    cursor: str | None,
    external_id: str | None,
    state: str | None,
    consumer: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> EventPage:
    until = date_to or datetime.now(UTC)
    since = date_from or until - timedelta(days=90)
    if (
        since.tzinfo is None
        or until.tzinfo is None
        or since > until
        or until - since > timedelta(days=90)
    ):
        raise WireError("invalid_date_range", 400, "Expected bounded UTC date range")
    params: dict[str, object] = {
        "tenant": tenant,
        "limit": limit + 1,
        "since": since,
        "until": until,
    }
    clauses = ["e.tenant_id=:tenant", "e.accepted_at>=:since", "e.accepted_at<=:until"]
    if consumer is not None:
        clauses.append(
            "EXISTS (SELECT 1 FROM sender.jobs by_consumer WHERE (by_consumer.tenant_id,by_consumer.event_id)=(e.tenant_id,e.id) AND by_consumer.consumer_id=:consumer)"
        )
        params["consumer"] = consumer
    if external_id is not None:
        clauses.append("e.external_event_id=:external")
        params["external"] = external_id
    if state is not None:
        if state not in ("ready", "leased", "retry_wait", "delivered", "dead"):
            raise WireError("invalid_filter", 400, "Invalid state filter")
        clauses.append("""EXISTS (SELECT 1 FROM sender.jobs filtered_job
          WHERE (filtered_job.tenant_id,filtered_job.event_id)=(e.tenant_id,e.id) AND filtered_job.state=:state)""")
        params["state"] = state
    if cursor is not None:
        stamp, ref = decode_cursor(tenant, cursor)
        clauses.append("(e.accepted_at,e.id)<(:stamp,:ref)")
        params.update(stamp=stamp, ref=ref)
    result = await connection.execute(
        text(
            SUMMARY_SELECT
            + " WHERE "
            + " AND ".join(clauses)
            + " GROUP BY e.id ORDER BY e.accepted_at DESC,e.id DESC LIMIT :limit"
        ),
        params,
    )
    rows = [EventSummary.model_validate(dict(row)) for row in result.mappings()]
    return EventPage(
        items=rows[:limit],
        next_cursor=encode_cursor(tenant, rows[limit - 1].accepted_at, rows[limit - 1].event_ref)
        if len(rows) > limit
        else None,
        observed_at=datetime.now(UTC),
    )


async def receiver_evidence(
    settings: Settings, tenant: UUID, event_id: str, producer: str
) -> ReceiverEvidence:
    evaluator = None
    try:
        evaluator = make_engine(settings.database, "evaluator")
        if not await verify_profile(evaluator, settings.database):
            raise ValueError("Profile mismatch")
        async with evaluator.connect() as connection:
            result = await connection.execute(
                text("""
                SELECT r.consumer_id,r.receipt_id,b.id AS reservation_id,r.created_at
                FROM sink.receipts r JOIN sink.reservations b
                  ON (r.tenant_id,r.receipt_id)=(b.tenant_id,b.receipt_id)
                WHERE r.tenant_id=:tenant AND r.external_event_id=:event AND r.producer_id=:producer
                ORDER BY r.consumer_id
            """),
                {"tenant": tenant, "event": event_id, "producer": producer},
            )
            return ReceiverEvidence(
                status="observed",
                observed_at=datetime.now(UTC),
                reservations=[ReceiverFact.model_validate(dict(row)) for row in result.mappings()],
            )
    except (SQLAlchemyError, OSError, ValueError):
        return ReceiverEvidence(
            status="unavailable", observed_at=datetime.now(UTC), reservations=[]
        )
    finally:
        if evaluator is not None:
            await evaluator.dispose()


def resource_routes(settings: Settings, engine: AsyncEngine) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    @router.get("/events", response_model=EventPage)
    async def events(
        request: Request,
        tenant_id: UUID,
        limit: int = Query(25, ge=1, le=100),
        cursor: str | None = None,
        external_id: str | None = Query(None, max_length=64),
        state: str | None = None,
        consumer: str | None = Query(None, max_length=64),
        date_from: Annotated[datetime | None, Query(alias="from")] = None,
        date_to: Annotated[datetime | None, Query(alias="to")] = None,
    ) -> EventPage:
        actor = await request_actor(engine, request, settings)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            return await events_page(
                connection,
                tenant_id,
                limit,
                cursor,
                external_id,
                state,
                consumer,
                date_from,
                date_to,
            )

    @router.get("/events/export.csv")
    async def export_events(request: Request, tenant_id: UUID) -> Response:
        actor = await request_actor(engine, request, settings)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            page = await events_page(connection, tenant_id, 100, None, None, None)
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(("event_ref", "event_id", "accepted_at", "jobs_total", "delivered", "dead"))
        for row in page.items:
            writer.writerow(
                [
                    safe_csv_cell(value)
                    for value in (
                        row.event_ref,
                        row.event_id,
                        row.accepted_at,
                        row.jobs_total,
                        row.delivered,
                        row.dead,
                    )
                ]
            )
        return Response(
            buffer.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=events.csv"},
        )

    @router.get("/events/{event_ref}", response_model=EventDetail)
    async def event_detail(request: Request, tenant_id: UUID, event_ref: UUID) -> EventDetail:
        actor = await request_actor(engine, request, settings)
        params = {"tenant": tenant_id, "event": event_ref}
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            result = await connection.execute(
                text(SUMMARY_SELECT + " WHERE e.tenant_id=:tenant AND e.id=:event GROUP BY e.id"),
                params,
            )
            row = result.mappings().one_or_none()
            if row is None:
                raise WireError("not_found", 404, "Event not found")
            jobs = await connection.execute(
                text("""
                SELECT id,consumer_id,state,cycle,generation,total_attempts,row_version,receipt_id,last_error_code,available_at,lease_until,completed_at
                FROM sender.jobs WHERE tenant_id=:tenant AND event_id=:event ORDER BY consumer_id
            """),
                params,
            )
            selected = dict(row)
            details = [JobInfo.model_validate(dict(job)) for job in jobs.mappings()]
        evidence = await receiver_evidence(
            settings, tenant_id, selected["event_id"], selected["producer_id"]
        )
        return EventDetail(**selected, jobs=details, receiver_evidence=evidence)

    @router.get("/dead-letters", response_model=DeadLetterPage)
    async def dead_letters(
        request: Request,
        tenant_id: UUID,
        limit: int = Query(25, ge=1, le=100),
        cursor: str | None = None,
    ) -> DeadLetterPage:
        actor = await request_actor(engine, request, settings)
        params: dict[str, object] = {"tenant": tenant_id, "limit": limit + 1}
        predicate = ""
        if cursor is not None:
            stamp, ref = decode_cursor(tenant_id, cursor)
            predicate = " AND (completed_at,id)<(:stamp,:ref)"
            params.update(stamp=stamp, ref=ref)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            result = await connection.execute(
                text(
                    """
                SELECT id,event_id,consumer_id,cycle,total_attempts,last_error_code,row_version,completed_at
                FROM sender.dead_letters WHERE tenant_id=:tenant
            """
                    + predicate
                    + " ORDER BY completed_at DESC,id DESC LIMIT :limit"
                ),
                params,
            )
            rows = [DeadLetterInfo.model_validate(dict(row)) for row in result.mappings()]
            return DeadLetterPage(
                items=rows[:limit],
                next_cursor=encode_cursor(
                    tenant_id, rows[limit - 1].completed_at, rows[limit - 1].id
                )
                if len(rows) > limit
                else None,
                observed_at=datetime.now(UTC),
            )

    @router.post("/jobs/{job_id}/replay", response_model=ReplayResponse, status_code=202)
    async def replay(
        request: Request,
        tenant_id: UUID,
        job_id: UUID,
        body: ReplayBody,
        idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
    ) -> ReplayResponse:
        actor = await request_actor(engine, request, settings, mutation=True)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "operator")

        async def authorize(connection: AsyncConnection) -> None:
            await require_tenant_role(connection, actor, tenant_id, "operator")

        result = await replay_job(
            engine,
            settings.database,
            tenant_id=tenant_id,
            job_id=job_id,
            actor_id=actor.principal_id,
            command_id=idempotency_key,
            expected_version=body.expected_version,
            reason=body.reason,
            authorize=authorize,
        )
        return ReplayResponse(
            job_id=result.job_id,
            cycle=result.cycle,
            row_version=result.row_version,
            audit_id=result.audit_id,
        )

    return router
