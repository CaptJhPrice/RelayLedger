"""Audited command-idempotent replay of durable dead jobs."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from relayledger.credentials import resolve_secret, set_tenant
from relayledger.profiles import Profile
from relayledger.signing import WireError, digest


@dataclass(frozen=True)
class ReplayResult:
    job_id: UUID
    cycle: int
    row_version: int
    audit_id: int


async def replay_job(
    engine: AsyncEngine,
    profile: Profile,
    *,
    tenant_id: UUID,
    job_id: UUID,
    actor_id: UUID,
    command_id: UUID,
    expected_version: int,
    reason: str,
    authorize: Callable[[AsyncConnection], Awaitable[None]] | None = None,
) -> ReplayResult:
    if not 1 <= len(reason.strip()) <= 256 or not reason.isprintable() or expected_version < 1:
        raise WireError("invalid_replay", 422, "Invalid replay command")
    command_digest = digest(
        json.dumps(
            {
                "job": str(job_id),
                "actor": str(actor_id),
                "expected_version": expected_version,
                "reason": reason,
            },
            sort_keys=True,
        ).encode()
    )
    params = {
        "tenant": tenant_id,
        "job": job_id,
        "actor": actor_id,
        "command": command_id,
        "expected": expected_version,
        "reason": reason,
        "digest": command_digest,
    }
    async with engine.begin() as connection:
        await set_tenant(connection, tenant_id)
        permitted = await connection.execute(
            text("SELECT sender.lock_ingest_tenant(:tenant)"), params
        )
        if permitted.scalar_one_or_none() is None:
            raise WireError("not_found", 404, "Job not found")
        if authorize is not None:
            await authorize(connection)
        existing = await connection.execute(
            text("""
            SELECT job_id,digest,cycle,row_version,audit_id FROM sender.replay_commands
            WHERE tenant_id=:tenant AND command_id=:command
        """),
            params,
        )
        command = existing.mappings().one_or_none()
        if command is not None:
            if command["digest"] != command_digest:
                raise WireError("command_conflict", 409, "Replay command identity conflicts")
            return ReplayResult(
                command["job_id"], command["cycle"], command["row_version"], command["audit_id"]
            )
        locked = await connection.execute(
            text("""
            SELECT id,state,row_version FROM sender.jobs WHERE tenant_id=:tenant AND id=:job FOR UPDATE
        """),
            params,
        )
        job = locked.mappings().one_or_none()
        if job is None:
            raise WireError("not_found", 404, "Job not found")
        if job["state"] != "dead" or job["row_version"] != expected_version:
            raise WireError("replay_stale", 409, "Job version or state changed")
        route = await connection.execute(
            text("""
            SELECT d.signing_key_ref FROM sender.jobs j
              JOIN sender.destinations d ON (j.tenant_id,j.destination_id)=(d.tenant_id,d.id)
              JOIN sender.events e ON (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
              JOIN sender.delivery_credentials k ON k.tenant_id=j.tenant_id
                AND k.key_id=d.signing_key_ref AND k.consumer_id=j.consumer_id
                AND k.producer_id=e.producer_id
            WHERE j.tenant_id=:tenant AND j.id=:job AND d.enabled
                AND k.revoked_at IS NULL AND k.valid_from<=clock_timestamp() AND k.valid_until>clock_timestamp()
        """),
            params,
        )
        key = route.scalar_one_or_none()
        if key is None:
            raise WireError("replay_route_unavailable", 409, "Destination or key unavailable")
        resolve_secret(profile, key, direction="deliver")
        changed = await connection.execute(
            text("""
            UPDATE sender.jobs SET state='ready',cycle=cycle+1,cycle_attempts=0,
                available_at=clock_timestamp(),completed_at=NULL,last_error_code=NULL,
                row_version=row_version+1
            WHERE tenant_id=:tenant AND id=:job AND state='dead' AND row_version=:expected
            RETURNING event_id,cycle,row_version
        """),
            params,
        )
        row = changed.mappings().one()
        audit = await connection.execute(
            text("""
            INSERT INTO sender.audit (tenant_id,actor_id,action,target_id,reason,request_id)
            VALUES (:tenant,:actor,'replay',:job,:reason,:command) RETURNING id
        """),
            params,
        )
        audit_id = audit.scalar_one()
        await connection.execute(
            text("""
            INSERT INTO sender.replay_commands
                (tenant_id,command_id,job_id,digest,cycle,row_version,audit_id)
            VALUES (:tenant,:command,:job,:digest,:cycle,:version,:audit)
        """),
            {**params, "cycle": row["cycle"], "version": row["row_version"], "audit": audit_id},
        )
        await connection.execute(
            text("""
            INSERT INTO sender.transitions
                (tenant_id,event_id,job_id,actor,from_state,to_state,reason_code,request_id)
            VALUES (:tenant,:event,:job,:actor_text,'dead','ready','replay',:command)
        """),
            {**params, "event": row["event_id"], "actor_text": str(actor_id)},
        )
        return ReplayResult(job_id, row["cycle"], row["row_version"], audit_id)
