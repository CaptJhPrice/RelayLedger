"""Recover expired leases without relying on worker heartbeat guesses."""

from __future__ import annotations

import random
from collections.abc import Callable
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from relayledger.retry import decide
from relayledger.worker.dispatch import Observation


async def reclaim_expired(
    engine: AsyncEngine,
    reaper_id: UUID,
    *,
    limit: int = 20,
    uniform: Callable[[float, float], float] = random.uniform,
) -> int:
    if not 1 <= limit <= 100:
        raise ValueError("Reclaim batch outside bounded policy")
    reclaimed = 0
    async with engine.begin() as connection:
        candidates = await connection.execute(
            text("""
            SELECT tenant_id,id,generation,lease_owner,cycle_attempts
            FROM sender.jobs WHERE state='leased' AND lease_until<=clock_timestamp()
            ORDER BY lease_until,id FOR UPDATE SKIP LOCKED LIMIT :limit
        """),
            {"limit": limit},
        )
        for row in candidates.mappings():
            choice = decide(
                Observation(None, None, "lease_expired", 0), row["cycle_attempts"], uniform=uniform
            )
            params = {
                "tenant": row["tenant_id"],
                "job": row["id"],
                "generation": row["generation"],
                "worker": row["lease_owner"],
                "state": choice.state,
                "reason": choice.reason,
                "delay": choice.delay_seconds,
                "actor": f"reaper:{reaper_id}",
            }
            updated = await connection.execute(
                text("""
                UPDATE sender.jobs SET state=:state,lease_owner=NULL,lease_until=NULL,
                  available_at=CASE WHEN :state='retry_wait'
                     THEN clock_timestamp()+(:delay*interval '1 second') ELSE available_at END,
                  completed_at=CASE WHEN :state='dead' THEN clock_timestamp() ELSE NULL END,
                  last_error_code=:reason,row_version=row_version+1
                WHERE tenant_id=:tenant AND id=:job AND generation=:generation
                  AND lease_owner=:worker AND state='leased' AND lease_until<=clock_timestamp()
                RETURNING event_id,available_at
            """),
                params,
            )
            job = updated.mappings().one_or_none()
            if job is None:
                continue
            attempt = await connection.execute(
                text("""
                UPDATE sender.attempts SET finished_at=clock_timestamp(),
                  classification='lease_expired',outcome='unknown',
                  retry_due=:retry_due
                WHERE tenant_id=:tenant AND job_id=:job AND generation=:generation
                  AND worker_id=:worker AND finished_at IS NULL
                RETURNING id
            """),
                {
                    **params,
                    "retry_due": job["available_at"] if choice.state == "retry_wait" else None,
                },
            )
            if attempt.scalar_one_or_none() is None:
                raise RuntimeError("Expired job has no matching unfinished attempt")
            await connection.execute(
                text("""
                INSERT INTO sender.transitions
                   (tenant_id,event_id,job_id,actor,from_state,to_state,reason_code)
                VALUES (:tenant,:event,:job,:actor,'leased',:state,:reason)
            """),
                {**params, "event": job["event_id"]},
            )
            reclaimed += 1
    return reclaimed
