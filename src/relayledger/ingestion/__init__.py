"""Durable acceptance before acknowledgment."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from relayledger.credentials import Credential, load_credential, reserve_nonce, set_tenant
from relayledger.signing import SignedHeaders, WireError, digest, invalid_signature
from relayledger.wire import BookingEvent


@dataclass(frozen=True)
class Acceptance:
    event_ref: UUID
    event_id: str
    duplicate: bool
    accepted_at: datetime
    jobs_created: int


async def accept_event(
    engine: AsyncEngine,
    credential: Credential,
    headers: SignedHeaders,
    body: bytes,
    event: BookingEvent,
    correlation_id: UUID,
    *,
    after_event_insert: Callable[[], None] | None = None,
) -> Acceptance:
    body_hash = digest(body)
    conflict = False
    async with engine.begin() as connection:
        await set_tenant(connection, credential.tenant_id)
        limit_result = await connection.execute(
            text("SELECT sender.lock_ingest_tenant(:tenant)"), {"tenant": credential.tenant_id}
        )
        backlog_limit = limit_result.scalar_one_or_none()
        if backlog_limit is None:
            raise invalid_signature()
        # Recheck status and credential mapping inside the committing transaction.
        current = await load_credential(connection, headers.key_id)
        if current != credential:
            raise invalid_signature()
        await reserve_nonce(connection, credential, headers, body)
        identity = {
            "tenant": credential.tenant_id,
            "producer": credential.producer_id,
            "external_id": event.event_id,
        }
        existing_result = await connection.execute(
            text("""
            SELECT id,sha256,accepted_at FROM sender.events
            WHERE tenant_id=:tenant AND producer_id=:producer AND external_event_id=:external_id
        """),
            identity,
        )
        existing = existing_result.mappings().one_or_none()
        if existing is not None:
            conflict = existing["sha256"] != body_hash
            accepted = Acceptance(existing["id"], event.event_id, True, existing["accepted_at"], 0)
        else:
            routes_result = await connection.execute(
                text("""
                SELECT s.consumer_id,s.destination_id
                FROM sender.subscriptions s
                JOIN sender.destinations d ON d.tenant_id=s.tenant_id AND d.id=s.destination_id
                WHERE s.tenant_id=:tenant AND s.producer_id=:producer
                  AND s.event_type=:type AND s.enabled AND d.enabled
                  AND d.consumer_id=s.consumer_id
                ORDER BY s.consumer_id
            """),
                {
                    "tenant": credential.tenant_id,
                    "producer": credential.producer_id,
                    "type": event.type,
                },
            )
            routes = routes_result.mappings().all()
            if not routes:
                raise WireError("no_active_route", 409, "No active destination")
            backlog_result = await connection.execute(
                text("""
                SELECT count(*) FROM sender.jobs WHERE tenant_id=:tenant
                    AND state IN ('ready','retry_wait','leased')
            """),
                {"tenant": credential.tenant_id},
            )
            if backlog_result.scalar_one() + len(routes) > backlog_limit:
                raise WireError("backlog_limit", 429, "Tenant backlog limit reached")
            permit = await connection.execute(
                text("SELECT sender.consume_ingress(:tenant)"), {"tenant": credential.tenant_id}
            )
            if not permit.scalar_one():
                raise WireError("tenant_rate_limit", 429, "Tenant acceptance rate exceeded")
            inserted = await connection.execute(
                text("""
                INSERT INTO sender.events
                    (tenant_id,producer_id,external_event_id,type,schema_version,
                     raw_body,sha256,summary,correlation_id)
                VALUES (:tenant,:producer,:external_id,:type,:schema_version,
                        :raw_body,:sha256,CAST(:summary AS jsonb),:correlation)
                RETURNING id,accepted_at
            """),
                {
                    **identity,
                    "type": event.type,
                    "schema_version": event.schema_version,
                    "raw_body": body,
                    "sha256": body_hash,
                    "summary": json.dumps({"booking_ref": event.data.booking_ref}),
                    "correlation": correlation_id,
                },
            )
            row = inserted.mappings().one()
            if after_event_insert is not None:
                after_event_insert()
            for route in routes:
                job_result = await connection.execute(
                    text("""
                    INSERT INTO sender.jobs (tenant_id,event_id,consumer_id,destination_id)
                    VALUES (:tenant,:event,:consumer,:destination) RETURNING id
                """),
                    {
                        "tenant": credential.tenant_id,
                        "event": row["id"],
                        "consumer": route["consumer_id"],
                        "destination": route["destination_id"],
                    },
                )
                job_id = job_result.scalar_one()
                await connection.execute(
                    text("""
                    INSERT INTO sender.transitions
                        (tenant_id,event_id,job_id,actor,to_state,reason_code,request_id)
                    VALUES (:tenant,:event,:job,'ingest','ready','accepted',:request)
                """),
                    {
                        "tenant": credential.tenant_id,
                        "event": row["id"],
                        "job": job_id,
                        "request": correlation_id,
                    },
                )
            accepted = Acceptance(row["id"], event.event_id, False, row["accepted_at"], len(routes))
    if conflict:
        raise WireError("event_conflict", 409, "Event identity has different bytes")
    return accepted
