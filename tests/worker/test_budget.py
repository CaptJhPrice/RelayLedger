"""Real lifecycle budget invariants across repeated claims."""

from uuid import uuid4

import pytest
from sqlalchemy import text

from relayledger.queue import claim_one
from relayledger.reaper import reclaim_expired
from relayledger.retry import MAX_ATTEMPTS, decide
from relayledger.worker.dispatch import Observation
from relayledger.worker.finalize import finalize


@pytest.mark.asyncio
@pytest.mark.parametrize("final_failure", ["transport", "expiry"])
async def test_exact_attempt_budget(worker_fixture, final_failure: str) -> None:
    f = worker_fixture
    claim = f.claim
    for ordinal in range(1, MAX_ATTEMPTS + 1):
        assert claim.cycle_attempts == ordinal and claim.generation == ordinal
        if ordinal == MAX_ATTEMPTS and final_failure == "expiry":
            async with f.owner.begin() as db:
                await db.execute(
                    text("""
                    UPDATE sender.jobs SET lease_until=clock_timestamp()-interval '1 second'
                    WHERE tenant_id=:tenant AND id=:job
                """),
                    {"tenant": claim.tenant_id, "job": claim.job_id},
                )
            assert await reclaim_expired(f.worker, uuid4(), uniform=lambda low, high: 0) == 1
        else:
            observation = Observation(503, None, "http_status", 1)
            assert await finalize(
                f.worker,
                claim,
                observation,
                decide(observation, ordinal, uniform=lambda low, high: 0),
            )
        follow = await claim_one(f.worker, uuid4())
        if ordinal < MAX_ATTEMPTS:
            assert follow is not None and follow.job_id == claim.job_id
            claim = follow
        else:
            assert follow is None
    async with f.owner.connect() as db:
        row = (
            await db.execute(
                text("""
            SELECT state,cycle_attempts,total_attempts,last_error_code FROM sender.jobs
            WHERE tenant_id=:tenant AND id=:job
        """),
                {"tenant": claim.tenant_id, "job": claim.job_id},
            )
        ).one()
    assert row == ("dead", MAX_ATTEMPTS, MAX_ATTEMPTS, "attempt_budget")
