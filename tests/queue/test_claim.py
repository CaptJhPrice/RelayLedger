import asyncio
import time
from uuid import uuid4

import pytest
from sqlalchemy import text

from relayledger.credentials import load_credential
from relayledger.database import make_engine
from relayledger.ingestion import accept_event
from relayledger.profiles import Profile
from relayledger.queue import claim_one
from relayledger.signing import SignedHeaders, parse_event
from tools.producer import booking_bytes


@pytest.mark.asyncio
async def test_competing_claims_skip_held_row_and_persist_attempts() -> None:
    profile = Profile("queue")
    owner, api, worker = (
        make_engine(profile, "migrator"),
        make_engine(profile, "api"),
        make_engine(profile, "worker"),
    )
    prefix = f"claim-{uuid4().hex}"
    ids = []
    try:
        async with owner.connect() as connection:
            assert (
                await connection.execute(
                    text("SELECT count(*) FROM sender.jobs WHERE state IN ('ready','retry_wait')")
                )
            ).scalar_one() == 0
        async with api.begin() as connection:
            credential = await load_credential(connection, "queue-a-ingest")
        for suffix in ("a", "b", "future"):
            body = booking_bytes(f"{prefix}-{suffix}")
            signed = SignedHeaders(credential.key_id, int(time.time()), uuid4().hex, "unused")
            accepted = await accept_event(api, credential, signed, body, parse_event(body), uuid4())
            ids.append(accepted.event_ref)
        async with owner.begin() as connection:
            await connection.execute(
                text(
                    "UPDATE sender.jobs SET available_at=clock_timestamp()-interval '10 seconds' WHERE event_id=:id"
                ),
                {"id": ids[0]},
            )
            await connection.execute(
                text(
                    "UPDATE sender.jobs SET available_at=clock_timestamp()+interval '1 hour' WHERE event_id=:id"
                ),
                {"id": ids[2]},
            )

        # Hold the oldest due job in an independent transaction.
        async with owner.begin() as hold:
            locked = await hold.execute(
                text("SELECT id FROM sender.jobs WHERE event_id=:id FOR UPDATE"), {"id": ids[0]}
            )
            locked_id = locked.scalar_one()
            claim = await asyncio.wait_for(claim_one(worker, uuid4()), timeout=5)
            assert claim is not None and claim.event_ref == ids[1]
            assert claim.job_id != locked_id
        gate = asyncio.Event()

        async def contender():
            await gate.wait()
            return await claim_one(worker, uuid4())

        tasks = [asyncio.create_task(contender()) for _ in range(2)]
        gate.set()
        outcomes = await asyncio.wait_for(asyncio.gather(*tasks), timeout=5)
        winners = [item for item in outcomes if item is not None]
        assert len(winners) == 1
        assert winners[0].job_id == locked_id and winners[0].generation == 1
        async with owner.connect() as connection:
            rows = (
                await connection.execute(
                    text("""
                SELECT j.state,j.generation,j.total_attempts,count(a.id)
                FROM sender.jobs j LEFT JOIN sender.attempts a
                  ON (j.tenant_id,j.id,j.generation)=(a.tenant_id,a.job_id,a.generation)
                GROUP BY j.id ORDER BY j.state
            """)
                )
            ).all()
        assert rows == [("leased", 1, 1, 1), ("leased", 1, 1, 1), ("ready", 0, 0, 0)]
        assert await claim_one(worker, uuid4()) is None
    finally:
        async with owner.begin() as connection:
            for table in ("attempts", "transitions"):
                await connection.execute(
                    text(f"""
                    DELETE FROM sender.{table} c USING sender.jobs j,sender.events e
                    WHERE (c.tenant_id,c.job_id)=(j.tenant_id,j.id)
                      AND (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
                      AND e.external_event_id LIKE :prefix
                """),
                    {"prefix": prefix + "%"},
                )
            await connection.execute(
                text("""
                DELETE FROM sender.jobs j USING sender.events e
                WHERE (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
                    AND e.external_event_id LIKE :prefix
            """),
                {"prefix": prefix + "%"},
            )
            await connection.execute(
                text("DELETE FROM sender.events WHERE external_event_id LIKE :prefix"),
                {"prefix": prefix + "%"},
            )
        await worker.dispose()
        await api.dispose()
        await owner.dispose()
