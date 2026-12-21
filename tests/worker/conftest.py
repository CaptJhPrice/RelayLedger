"""Real queue fixtures scoped to the disposable queue profile."""

import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from relayledger.credentials import load_credential
from relayledger.database import make_engine
from relayledger.ingestion import accept_event
from relayledger.profiles import Profile
from relayledger.queue import Claim, claim_one
from relayledger.signing import SignedHeaders, parse_event
from tools.producer import booking_bytes


@dataclass
class QueueFixture:
    profile: Profile
    owner: AsyncEngine
    worker: AsyncEngine
    event_id: str
    event_ref: UUID


@dataclass
class WorkerFixture:
    profile: Profile
    owner: AsyncEngine
    worker: AsyncEngine
    claim: Claim


@pytest.fixture
async def queued_fixture() -> AsyncIterator[QueueFixture]:
    profile = Profile("queue")
    owner, api, worker = (
        make_engine(profile, "migrator"),
        make_engine(profile, "api"),
        make_engine(profile, "worker"),
    )
    event_id = f"worker-{uuid4().hex}"
    try:
        async with owner.connect() as connection:
            assert (
                await connection.execute(
                    text("SELECT count(*) FROM sender.jobs WHERE state IN ('ready','retry_wait')")
                )
            ).scalar_one() == 0
        async with api.begin() as connection:
            credential = await load_credential(connection, "queue-a-ingest")
        body = booking_bytes(event_id)
        headers = SignedHeaders(credential.key_id, int(time.time()), uuid4().hex, "unused")
        accepted = await accept_event(api, credential, headers, body, parse_event(body), uuid4())
        yield QueueFixture(profile, owner, worker, event_id, accepted.event_ref)
    finally:
        async with owner.begin() as connection:
            await connection.execute(
                text("""
                DELETE FROM sender.replay_commands c USING sender.jobs j,sender.events e
                WHERE (c.tenant_id,c.job_id)=(j.tenant_id,j.id)
                  AND (j.tenant_id,j.event_id)=(e.tenant_id,e.id) AND e.external_event_id=:event
            """),
                {"event": event_id},
            )
            await connection.execute(
                text("""
                DELETE FROM sender.audit a USING sender.jobs j,sender.events e
                WHERE (a.tenant_id,a.target_id)=(j.tenant_id,j.id)
                  AND (j.tenant_id,j.event_id)=(e.tenant_id,e.id) AND e.external_event_id=:event
            """),
                {"event": event_id},
            )
            for table in ("late_observations", "attempts", "transitions"):
                await connection.execute(
                    text(f"""
                    DELETE FROM sender.{table} c USING sender.jobs j,sender.events e
                    WHERE (c.tenant_id,c.job_id)=(j.tenant_id,j.id)
                      AND (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
                      AND e.external_event_id=:event
                """),
                    {"event": event_id},
                )
            await connection.execute(
                text("""
                DELETE FROM sender.jobs j USING sender.events e
                WHERE (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
                    AND e.external_event_id=:event
            """),
                {"event": event_id},
            )
            await connection.execute(
                text("DELETE FROM sender.events WHERE external_event_id=:event"),
                {"event": event_id},
            )
            for table in ("observations", "reservations"):
                await connection.execute(
                    text(f"""
                    DELETE FROM sink.{table} c USING sink.receipts r
                    WHERE (c.tenant_id,c.receipt_id)=(r.tenant_id,r.receipt_id)
                      AND r.external_event_id=:event
                """),
                    {"event": event_id},
                )
            await connection.execute(
                text("DELETE FROM sink.receipts WHERE external_event_id=:event"),
                {"event": event_id},
            )
        await worker.dispose()
        await api.dispose()
        await owner.dispose()


@pytest.fixture
async def worker_fixture(queued_fixture: QueueFixture) -> AsyncIterator[WorkerFixture]:
    f = queued_fixture
    claim = await claim_one(f.worker, uuid4())
    assert claim is not None and claim.event_ref == f.event_ref
    yield WorkerFixture(f.profile, f.owner, f.worker, claim)
