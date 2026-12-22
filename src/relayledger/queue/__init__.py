"""Short transactions claim due jobs, persist attempts and release locks before I/O."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


@dataclass(frozen=True)
class Claim:
    tenant_id: UUID
    job_id: UUID
    event_ref: UUID
    external_event_id: str
    consumer_id: str
    producer_id: str
    destination_id: UUID
    alias: str
    signing_key_ref: str
    body: bytes
    sha256: str
    generation: int
    cycle: int
    cycle_attempts: int
    total_attempts: int
    worker_id: UUID
    lease_until: datetime
    trace_id: UUID
    pool_checkout_ms: int = 0


async def claim_one(
    engine: AsyncEngine, worker_id: UUID, *, lease_seconds: float = 20
) -> Claim | None:
    if not 0 < lease_seconds <= 120:
        raise ValueError("Lease duration outside bounded policy")
    trace = uuid4()
    checkout_started = time.monotonic()
    async with engine.begin() as connection:
        pool_checkout_ms = int((time.monotonic() - checkout_started) * 1000)
        skipped: list[UUID] = []
        due = None
        for _ in range(8):
            turn = await connection.execute(
                text("""
                SELECT s.tenant_id,s.in_flight_limit FROM sender.scheduler s
                JOIN sender.tenants t ON t.id=s.tenant_id
                WHERE t.state='active' AND NOT(s.tenant_id=ANY(CAST(:skipped AS uuid[])))
                  AND EXISTS (SELECT 1 FROM sender.jobs j WHERE j.tenant_id=s.tenant_id
                      AND j.state IN ('ready','retry_wait') AND j.available_at<=clock_timestamp())
                  AND (SELECT count(*) FROM sender.jobs j WHERE j.tenant_id=s.tenant_id
                      AND j.state='leased')<s.in_flight_limit
                ORDER BY s.last_served,s.tenant_id FOR UPDATE OF s SKIP LOCKED LIMIT 1
            """),
                {"skipped": skipped},
            )
            tenant = turn.mappings().one_or_none()
            if tenant is None:
                return None
            candidate = await connection.execute(
                text("""
                SELECT tenant_id,id,event_id,state FROM sender.jobs j
                WHERE tenant_id=:tenant AND state IN ('ready','retry_wait')
                  AND available_at<=clock_timestamp()
                  AND EXISTS (SELECT 1 FROM sender.tenants t WHERE t.id=:tenant AND t.state='active')
                  AND (SELECT count(*) FROM sender.jobs other WHERE other.tenant_id=:tenant
                       AND other.state='leased')<:limit
                ORDER BY available_at,id FOR UPDATE OF j SKIP LOCKED LIMIT 1
            """),
                {"tenant": tenant["tenant_id"], "limit": tenant["in_flight_limit"]},
            )
            due = candidate.mappings().one_or_none()
            if due is not None:
                break
            skipped.append(tenant["tenant_id"])
        if due is None:
            return None
        result = await connection.execute(
            text("""
            UPDATE sender.jobs SET state='leased',lease_owner=:worker,
                lease_until=clock_timestamp()+(:lease * interval '1 second'),
                generation=generation+1, cycle_attempts=cycle_attempts+1,
                total_attempts=total_attempts+1,row_version=row_version+1
            WHERE tenant_id=:tenant AND id=:job
            RETURNING generation,cycle,cycle_attempts,total_attempts,lease_until
        """),
            {
                "worker": worker_id,
                "lease": lease_seconds,
                "tenant": due["tenant_id"],
                "job": due["id"],
            },
        )
        lease = result.mappings().one()
        payload = await connection.execute(
            text("""
            SELECT e.external_event_id,e.producer_id,e.raw_body,e.sha256,
                   j.consumer_id,j.destination_id,d.alias,d.signing_key_ref
            FROM sender.jobs j
            JOIN sender.events e ON (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
            JOIN sender.destinations d ON (j.tenant_id,j.destination_id)=(d.tenant_id,d.id)
            WHERE j.tenant_id=:tenant AND j.id=:job
        """),
            {"tenant": due["tenant_id"], "job": due["id"]},
        )
        row = payload.mappings().one()
        await connection.execute(
            text("""
            INSERT INTO sender.attempts
                (tenant_id,job_id,generation,cycle,ordinal,worker_id,trace_id)
            VALUES (:tenant,:job,:generation,:cycle,:ordinal,:worker,:trace)
        """),
            {
                "tenant": due["tenant_id"],
                "job": due["id"],
                "generation": lease["generation"],
                "cycle": lease["cycle"],
                "ordinal": lease["cycle_attempts"],
                "worker": worker_id,
                "trace": trace,
            },
        )
        await connection.execute(
            text("""
            INSERT INTO sender.transitions
                (tenant_id,event_id,job_id,actor,from_state,to_state,reason_code,request_id)
            VALUES (:tenant,:event,:job,:actor,:before,'leased','claimed',:trace)
        """),
            {
                "tenant": due["tenant_id"],
                "event": due["event_id"],
                "job": due["id"],
                "actor": str(worker_id),
                "before": due["state"],
                "trace": trace,
            },
        )
        await connection.execute(
            text("""
            UPDATE sender.scheduler SET last_served=clock_timestamp() WHERE tenant_id=:tenant
        """),
            {"tenant": due["tenant_id"]},
        )
        return Claim(
            tenant_id=due["tenant_id"],
            job_id=due["id"],
            event_ref=due["event_id"],
            external_event_id=row["external_event_id"],
            consumer_id=row["consumer_id"],
            producer_id=row["producer_id"],
            destination_id=row["destination_id"],
            alias=row["alias"],
            signing_key_ref=row["signing_key_ref"],
            body=row["raw_body"],
            sha256=row["sha256"],
            generation=lease["generation"],
            cycle=lease["cycle"],
            cycle_attempts=lease["cycle_attempts"],
            total_attempts=lease["total_attempts"],
            worker_id=worker_id,
            lease_until=lease["lease_until"],
            trace_id=trace,
            pool_checkout_ms=pool_checkout_ms,
        )
