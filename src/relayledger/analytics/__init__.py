"""Scoped live queue aggregates and durable UTC minute samples."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine


class QueueSummary(BaseModel):
    ready: int
    due: int
    delayed: int
    leased: int
    retry_wait: int
    dead: int
    delivered: int
    oldest_due_ms: int | None
    in_flight_limit: int
    observed_at: datetime


class Summary(QueueSummary):
    events: int
    cohort_jobs_total: int
    cohort_delivered: int
    cohort_dead: int
    window_minutes: int | None
    total_attempts: int
    retries: int
    replay_attempts: int
    acknowledged: int
    uncertain: int
    latency_samples: int
    latency_p50_ms: float | None
    latency_p95_ms: float | None
    latency_p99_ms: float | None


class MinuteSample(BaseModel):
    bucket: datetime
    observed_at: datetime
    ready: int
    leased: int
    retry_wait: int
    dead: int
    delivered: int
    attempts: int


async def queue_summary(
    connection: AsyncConnection, tenant: UUID, consumer: str | None = None
) -> QueueSummary:
    result = await connection.execute(
        text("""
        SELECT count(*) FILTER(WHERE state='ready') AS ready,
               count(*) FILTER(WHERE state IN ('ready','retry_wait') AND available_at<=clock_timestamp()) AS due,
               count(*) FILTER(WHERE state IN ('ready','retry_wait') AND available_at>clock_timestamp()) AS delayed,
               count(*) FILTER(WHERE state='leased') AS leased,
               count(*) FILTER(WHERE state='retry_wait') AS retry_wait,
               count(*) FILTER(WHERE state='dead') AS dead,
               count(*) FILTER(WHERE state='delivered') AS delivered,
               greatest(0,floor(extract(epoch FROM clock_timestamp()-min(available_at)
                    FILTER(WHERE state IN ('ready','retry_wait') AND available_at<=clock_timestamp()))*1000))::bigint AS oldest_due_ms,
               (SELECT in_flight_limit FROM sender.scheduler WHERE tenant_id=:tenant) AS in_flight_limit,
               clock_timestamp() AS observed_at
        FROM sender.jobs WHERE tenant_id=:tenant AND (CAST(:consumer AS text) IS NULL OR consumer_id=:consumer)
    """),
        {"tenant": tenant, "consumer": consumer},
    )
    row = dict(result.mappings().one())
    if row["due"] == 0:
        row["oldest_due_ms"] = None
    return QueueSummary.model_validate(row)


async def metric_summary(
    connection: AsyncConnection, tenant: UUID, minutes: int | None = None
) -> Summary:
    queue = await queue_summary(connection, tenant)
    params: dict[str, object] = {"tenant": tenant}
    clause = ""
    if minutes is not None:
        clause = " AND accepted_at>=clock_timestamp()-(:minutes*interval '1 minute')"
        params["minutes"] = minutes
    result = await connection.execute(
        text(
            """
        WITH cohort AS (
            SELECT tenant_id,id FROM sender.events WHERE tenant_id=:tenant
        """
            + clause
            + """
        ), cohort_jobs AS (
            SELECT j.tenant_id,j.id,j.state FROM sender.jobs j JOIN cohort e
                ON (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
        )
        SELECT (SELECT count(*) FROM cohort) AS events,
               (SELECT count(*) FROM cohort_jobs) AS cohort_jobs_total,
               (SELECT count(*) FROM cohort_jobs WHERE state='delivered') AS cohort_delivered,
               (SELECT count(*) FROM cohort_jobs WHERE state='dead') AS cohort_dead,
               count(*) AS total_attempts,
               count(*) FILTER(WHERE ordinal>1) AS retries,
               count(*) FILTER(WHERE cycle>1 AND ordinal=1) AS replay_attempts,
               count(*) FILTER(WHERE outcome='acknowledged') AS acknowledged,
               count(*) FILTER(WHERE outcome IN ('unknown','uncertain')) AS uncertain,
               count(elapsed_ms) FILTER(WHERE dispatched_at IS NOT NULL) AS latency_samples,
               percentile_cont(0.5) WITHIN GROUP(ORDER BY elapsed_ms) FILTER(WHERE dispatched_at IS NOT NULL) AS latency_p50_ms,
               percentile_cont(0.95) WITHIN GROUP(ORDER BY elapsed_ms) FILTER(WHERE dispatched_at IS NOT NULL) AS latency_p95_ms,
               percentile_cont(0.99) WITHIN GROUP(ORDER BY elapsed_ms) FILTER(WHERE dispatched_at IS NOT NULL) AS latency_p99_ms
        FROM sender.attempts a JOIN cohort_jobs j ON (a.tenant_id,a.job_id)=(j.tenant_id,j.id)
    """
        ),
        params,
    )
    return Summary(**queue.model_dump(), **dict(result.mappings().one()), window_minutes=minutes)


async def sample_queues(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.execute(
            text("""
            INSERT INTO sender.samples
                (tenant_id,bucket,observed_at,ready,leased,retry_wait,dead,delivered,attempts)
            SELECT t.id,date_trunc('minute',clock_timestamp()),clock_timestamp(),
                count(j.id) FILTER(WHERE j.state='ready'),
                count(j.id) FILTER(WHERE j.state='leased'),
                count(j.id) FILTER(WHERE j.state='retry_wait'),
                count(j.id) FILTER(WHERE j.state='dead'),
                count(j.id) FILTER(WHERE j.state='delivered'),
                (SELECT count(*) FROM sender.attempts a WHERE a.tenant_id=t.id)
            FROM sender.tenants t LEFT JOIN sender.jobs j ON j.tenant_id=t.id
            WHERE t.state='active' GROUP BY t.id
            ON CONFLICT(tenant_id,bucket) DO UPDATE SET
                observed_at=excluded.observed_at,ready=excluded.ready,leased=excluded.leased,
                retry_wait=excluded.retry_wait,dead=excluded.dead,delivered=excluded.delivered,attempts=excluded.attempts
        """)
        )
