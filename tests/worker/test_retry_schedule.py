import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import text

from relayledger.queue import claim_one
from relayledger.retry import decide
from relayledger.worker.dispatch import Observation
from relayledger.worker.finalize import finalize


@pytest.mark.asyncio
async def test_retry_after_persisted_and_never_claimed_early(worker_fixture) -> None:
    f = worker_fixture
    claim = f.claim
    observed = Observation(429, None, "http_status", 30, "2")
    assert await finalize(f.worker, claim, observed, decide(observed, claim.cycle_attempts))
    async with f.owner.connect() as connection:
        row = (
            await connection.execute(
                text("""
            SELECT j.state,j.available_at,a.retry_due,j.available_at>clock_timestamp()
            FROM sender.jobs j JOIN sender.attempts a
              ON (j.tenant_id,j.id,j.generation)=(a.tenant_id,a.job_id,a.generation)
            WHERE j.tenant_id=:tenant AND j.id=:job
        """),
                {"tenant": claim.tenant_id, "job": claim.job_id},
            )
        ).one()
    assert row[0] == "retry_wait" and row[1] == row[2] and row[3]
    assert await claim_one(f.worker, uuid4()) is None
    await asyncio.sleep(2.05)
    retry = await claim_one(f.worker, uuid4())
    assert retry is not None and retry.job_id == claim.job_id
    assert retry.generation == 2 and retry.cycle_attempts == 2
