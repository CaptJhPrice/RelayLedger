"""Server-scoped console data and operator replay."""

from __future__ import annotations

import base64
import csv
import io
import json
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from relayledger.auth import request_actor, require_tenant_role
from relayledger.policies import safe_csv_cell
from relayledger.replay import replay_job
from relayledger.settings import Settings
from relayledger.signing import WireError


class EventSummary(BaseModel):
    event_ref: UUID
    event_id: str
    type: str
    accepted_at: datetime
    jobs_total: int
    delivered: int
    dead: int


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


class EventDetail(EventSummary):
    jobs: list[JobInfo]


class ReplayBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    reason: str = Field(min_length=1, max_length=256)


class ReplayResponse(BaseModel):
    job_id: UUID
    cycle: int
    row_version: int
    audit_id: int


def make_cursor(tenant: UUID, row: EventSummary) -> str:
    return (
        base64.urlsafe_b64encode(
            json.dumps(
                [str(tenant), row.accepted_at.isoformat(), str(row.event_ref)],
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
    SELECT e.id AS event_ref,e.external_event_id AS event_id,e.type,e.accepted_at,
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
) -> EventPage:
    params: dict[str, object] = {
        "tenant": tenant,
        "limit": limit + 1,
        "since": datetime.now(UTC) - timedelta(days=90),
    }
    clauses = ["e.tenant_id=:tenant", "e.accepted_at>=:since"]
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
        next_cursor=make_cursor(tenant, rows[limit - 1]) if len(rows) > limit else None,
        observed_at=datetime.now(UTC),
    )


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
    ) -> EventPage:
        actor = await request_actor(engine, request, settings)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            return await events_page(connection, tenant_id, limit, cursor, external_id, state)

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
                SELECT id,consumer_id,state,cycle,generation,total_attempts,row_version,receipt_id,last_error_code
                FROM sender.jobs WHERE tenant_id=:tenant AND event_id=:event ORDER BY consumer_id
            """),
                params,
            )
            return EventDetail(
                **dict(row), jobs=[JobInfo.model_validate(dict(job)) for job in jobs.mappings()]
            )

    @router.get("/dead-letters")
    async def dead_letters(
        request: Request, tenant_id: UUID, limit: int = Query(25, ge=1, le=100)
    ) -> list[dict[str, object]]:
        actor = await request_actor(engine, request, settings)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            result = await connection.execute(
                text("""
                SELECT id,event_id,consumer_id,cycle,total_attempts,last_error_code,row_version,completed_at
                FROM sender.dead_letters WHERE tenant_id=:tenant ORDER BY completed_at DESC,id DESC LIMIT :limit
            """),
                {"tenant": tenant_id, "limit": limit},
            )
            return [dict(row) for row in result.mappings()]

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
