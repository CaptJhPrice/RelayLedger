"""Scoped investigation endpoints and live metrics."""

from __future__ import annotations

import base64
import json
import re
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from relayledger.analytics import MinuteSample, QueueSummary, Summary, metric_summary, queue_summary
from relayledger.api.resources import decode_cursor, encode_cursor
from relayledger.auth import request_actor, require_tenant_role
from relayledger.settings import Settings
from relayledger.signing import WireError


class AttemptInfo(BaseModel):
    id: UUID
    job_id: UUID
    generation: int
    cycle: int
    ordinal: int
    worker_id: UUID
    started_at: datetime
    dispatched_at: datetime | None
    finished_at: datetime | None
    classification: str | None
    http_status: int | None
    elapsed_ms: int | None
    trace_id: UUID
    retry_due: datetime | None
    outcome: str | None


class AttemptPage(BaseModel):
    items: list[AttemptInfo]
    next_cursor: str | None
    observed_at: datetime


class TimelineInfo(BaseModel):
    entry_id: str
    kind: str
    recorded_at: datetime
    job_id: UUID | None
    from_state: str | None
    to_state: str | None
    reason_code: str | None
    request_id: UUID | None
    generation: int | None
    receipt_id: UUID | None


class TimelinePage(BaseModel):
    items: list[TimelineInfo]
    next_cursor: str | None
    observed_at: datetime


class WorkerInfo(BaseModel):
    boot_id: UUID
    heartbeat_at: datetime
    stale: bool
    draining: bool
    process_id: int | None = None
    started_at: datetime | None = None
    concurrency: int | None = None
    rss_bytes: int | None = None
    cpu_ms: int | None = None
    scoped_claims: int | None = None
    scoped_in_flight: int | None = None


class QueueJob(BaseModel):
    job_id: UUID
    event_ref: UUID
    event_id: str
    consumer_id: str
    state: str
    available_at: datetime
    lease_until: datetime | None
    total_attempts: int


class QueueJobs(BaseModel):
    items: list[QueueJob]
    consumers: list[str]
    observed_at: datetime


class WorkerSnapshot(BaseModel):
    items: list[WorkerInfo]
    observed_at: datetime


async def assert_event(connection: AsyncConnection, tenant: UUID, event: UUID) -> None:
    exists = await connection.execute(
        text("SELECT id FROM sender.events WHERE tenant_id=:tenant AND id=:event"),
        {"tenant": tenant, "event": event},
    )
    if exists.scalar_one_or_none() is None:
        raise WireError("not_found", 404, "Event not found")


def analytics_routes(settings: Settings, engine: AsyncEngine) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    @router.get("/events/{event_ref}/attempts", response_model=AttemptPage)
    async def attempts(
        request: Request,
        tenant_id: UUID,
        event_ref: UUID,
        limit: int = Query(25, ge=1, le=100),
        cursor: str | None = None,
    ) -> AttemptPage:
        actor = await request_actor(engine, request, settings)
        params: dict[str, object] = {"tenant": tenant_id, "event": event_ref, "limit": limit + 1}
        predicate = ""
        if cursor:
            stamp, ref = decode_cursor(tenant_id, cursor)
            predicate = " AND (a.started_at,a.id)<(:stamp,:ref)"
            params.update(stamp=stamp, ref=ref)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            await assert_event(connection, tenant_id, event_ref)
            result = await connection.execute(
                text(
                    """
                SELECT a.id,a.job_id,a.generation,a.cycle,a.ordinal,a.worker_id,a.started_at,
                       a.dispatched_at,a.finished_at,a.classification,a.http_status,a.elapsed_ms,
                       a.trace_id,a.retry_due,a.outcome
                FROM sender.attempts a JOIN sender.jobs j ON (a.tenant_id,a.job_id)=(j.tenant_id,j.id)
                WHERE a.tenant_id=:tenant AND j.event_id=:event
            """
                    + predicate
                    + " ORDER BY a.started_at DESC,a.id DESC LIMIT :limit"
                ),
                params,
            )
            rows = [AttemptInfo.model_validate(dict(row)) for row in result.mappings()]
            return AttemptPage(
                items=rows[:limit],
                next_cursor=encode_cursor(tenant_id, rows[limit - 1].started_at, rows[limit - 1].id)
                if len(rows) > limit
                else None,
                observed_at=datetime.now(UTC),
            )

    @router.get("/events/{event_ref}/timeline", response_model=TimelinePage)
    async def timeline(
        request: Request,
        tenant_id: UUID,
        event_ref: UUID,
        limit: int = Query(25, ge=1, le=100),
        cursor: str | None = None,
    ) -> TimelinePage:
        actor = await request_actor(engine, request, settings)
        params: dict[str, object] = {"tenant": tenant_id, "event": event_ref, "limit": limit + 1}
        predicate = ""
        if cursor:
            try:
                if len(cursor) > 256:
                    raise ValueError("long cursor")
                scope, stamp, ref = json.loads(
                    base64.b64decode(
                        cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True
                    )
                )
                parsed = datetime.fromisoformat(stamp)
                if (
                    UUID(scope) != tenant_id
                    or parsed.tzinfo is None
                    or not re.fullmatch(r"(transition|late)-[0-9]{1,19}", ref)
                ):
                    raise ValueError("invalid scope or entry")
            except (ValueError, TypeError, UnicodeError) as exc:
                raise WireError("invalid_cursor", 400, "Invalid cursor") from exc
            predicate = " WHERE (recorded_at,entry_id)<(:stamp,:ref)"
            params.update(stamp=parsed, ref=ref)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            await assert_event(connection, tenant_id, event_ref)
            result = await connection.execute(
                text(
                    """
                SELECT * FROM (
                    SELECT 'transition-'||id AS entry_id,'transition' AS kind,recorded_at,job_id,
                        from_state,to_state,reason_code,request_id,NULL::bigint AS generation,NULL::uuid AS receipt_id
                    FROM sender.transitions WHERE tenant_id=:tenant AND event_id=:event
                    UNION ALL
                    SELECT 'late-'||l.id,'late_observation',l.recorded_at,l.job_id,NULL,NULL,l.error_code,l.trace_id,
                           l.generation,l.receipt_id
                    FROM sender.late_observations l JOIN sender.jobs j ON (l.tenant_id,l.job_id)=(j.tenant_id,j.id)
                    WHERE l.tenant_id=:tenant AND j.event_id=:event
                ) AS timeline
            """
                    + predicate
                    + " ORDER BY recorded_at DESC,entry_id DESC LIMIT :limit"
                ),
                params,
            )
            rows = [TimelineInfo.model_validate(dict(row)) for row in result.mappings()]
            next_cursor = None
            if len(rows) > limit:
                row = rows[limit - 1]
                next_cursor = (
                    base64.urlsafe_b64encode(
                        json.dumps(
                            [str(tenant_id), row.recorded_at.isoformat(), row.entry_id],
                            separators=(",", ":"),
                        ).encode()
                    )
                    .decode()
                    .rstrip("=")
                )
            return TimelinePage(
                items=rows[:limit], next_cursor=next_cursor, observed_at=datetime.now(UTC)
            )

    @router.get("/queues", response_model=QueueSummary)
    async def queues(
        request: Request, tenant_id: UUID, consumer: str | None = None
    ) -> QueueSummary:
        actor = await request_actor(engine, request, settings)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            return await queue_summary(connection, tenant_id, consumer)

    @router.get("/queues/jobs", response_model=QueueJobs)
    async def queue_jobs(
        request: Request,
        tenant_id: UUID,
        consumer: str | None = None,
        availability: str = "due",
        limit: int = Query(25, ge=1, le=100),
    ) -> QueueJobs:
        predicates = {
            "due": "j.state IN ('ready','retry_wait') AND j.available_at<=clock_timestamp()",
            "delayed": "j.state IN ('ready','retry_wait') AND j.available_at>clock_timestamp()",
            "leased": "j.state='leased'",
        }
        if availability not in predicates:
            raise WireError("invalid_filter", 400, "Invalid availability filter")
        actor = await request_actor(engine, request, settings)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            rows = await connection.execute(
                text(
                    """
                SELECT j.id AS job_id,j.event_id AS event_ref,e.external_event_id AS event_id,
                       j.consumer_id,j.state,j.available_at,j.lease_until,j.total_attempts
                FROM sender.jobs j JOIN sender.events e ON (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
                WHERE j.tenant_id=:tenant AND (CAST(:consumer AS text) IS NULL OR j.consumer_id=:consumer)
                AND """
                    + predicates[availability]
                    + " ORDER BY j.available_at,j.id LIMIT :limit"
                ),
                {"tenant": tenant_id, "consumer": consumer, "limit": limit},
            )
            consumers = (
                (
                    await connection.execute(
                        text("""
                SELECT DISTINCT consumer_id FROM sender.jobs WHERE tenant_id=:tenant ORDER BY consumer_id
            """),
                        {"tenant": tenant_id},
                    )
                )
                .scalars()
                .all()
            )
            return QueueJobs(
                items=[QueueJob.model_validate(dict(row)) for row in rows.mappings()],
                consumers=list(consumers),
                observed_at=datetime.now(UTC),
            )

    @router.get("/metrics/summary", response_model=Summary)
    async def summary(
        request: Request, tenant_id: UUID, minutes: int | None = Query(None, ge=1, le=1440)
    ) -> Summary:
        actor = await request_actor(engine, request, settings)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            return await metric_summary(connection, tenant_id, minutes)

    @router.get("/metrics/history", response_model=list[MinuteSample])
    async def history(
        request: Request, tenant_id: UUID, minutes: int = Query(60, ge=1, le=1440)
    ) -> list[MinuteSample]:
        actor = await request_actor(engine, request, settings)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "viewer")
            result = await connection.execute(
                text("""
                SELECT bucket,observed_at,ready,leased,retry_wait,dead,delivered,attempts
                FROM sender.samples WHERE tenant_id=:tenant AND bucket>=clock_timestamp()-(:minutes*interval '1 minute')
                ORDER BY bucket
            """),
                {"tenant": tenant_id, "minutes": minutes},
            )
            return [MinuteSample.model_validate(dict(row)) for row in result.mappings()]

    @router.get("/workers", response_model=WorkerSnapshot, response_model_exclude_none=True)
    async def workers(request: Request, tenant_id: UUID | None = None) -> WorkerSnapshot:
        actor = await request_actor(engine, request, settings)
        async with engine.begin() as connection:
            if tenant_id is None:
                if not actor.platform_admin:
                    raise WireError("forbidden", 403, "Platform administrator required")
                result = await connection.execute(
                    text("SELECT * FROM sender.platform_workers(:actor)"),
                    {"actor": actor.principal_id},
                )
            else:
                await require_tenant_role(connection, actor, tenant_id, "viewer")
                result = await connection.execute(
                    text("""
                        SELECT w.*, (SELECT count(*) FROM sender.attempts a WHERE a.tenant_id=:tenant AND a.worker_id=w.boot_id) AS scoped_claims,
                            (SELECT count(*) FROM sender.jobs j WHERE j.tenant_id=:tenant AND j.lease_owner=w.boot_id AND j.state='leased') AS scoped_in_flight
                        FROM sender.tenant_workers(:tenant) w
                    """),
                    {"tenant": tenant_id},
                )
            return WorkerSnapshot(
                items=[WorkerInfo.model_validate(dict(row)) for row in result.mappings()],
                observed_at=datetime.now(UTC),
            )

    return router
