import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import text

from relayledger.database import make_engine
from relayledger.queue import claim_one
from relayledger.replay import replay_job
from relayledger.retry import decide
from relayledger.signing import WireError
from relayledger.worker.dispatch import Observation
from relayledger.worker.finalize import finalize


@pytest.mark.asyncio
async def test_replay_races_idempotent_audited_and_generation_monotonic(worker_fixture) -> None:
    f = worker_fixture
    original = f.claim
    observation = Observation(409, None, "http_status", 10)
    assert await finalize(
        f.worker, original, observation, decide(observation, original.cycle_attempts)
    )
    api = make_engine(f.profile, "api")
    actor, command = uuid4(), uuid4()
    try:
        async with f.owner.connect() as connection:
            expected = (
                await connection.execute(
                    text("""
                SELECT row_version FROM sender.dead_letters WHERE tenant_id=:tenant AND id=:job
            """),
                    {"tenant": original.tenant_id, "job": original.job_id},
                )
            ).scalar_one()
        params = {
            "tenant_id": original.tenant_id,
            "job_id": original.job_id,
            "actor_id": actor,
            "command_id": command,
            "expected_version": expected,
            "reason": "Repair verified destination",
        }
        gate = asyncio.Event()

        async def contender():
            await gate.wait()
            return await replay_job(api, f.profile, **params)

        calls = [asyncio.create_task(contender()) for _ in range(2)]
        gate.set()
        first, second = await asyncio.gather(*calls)
        assert first == second and first.cycle == 2 and first.row_version == expected + 1
        with pytest.raises(WireError) as conflict:
            await replay_job(api, f.profile, **{**params, "reason": "different reason"})
        assert conflict.value.code == "command_conflict"
        with pytest.raises(WireError) as stale:
            await replay_job(api, f.profile, **{**params, "command_id": uuid4()})
        assert stale.value.code == "replay_stale"
        async with f.owner.connect() as connection:
            audit = (
                await connection.execute(
                    text("""
                SELECT actor_id,reason,request_id FROM sender.audit WHERE tenant_id=:tenant AND id=:audit
            """),
                    {"tenant": original.tenant_id, "audit": first.audit_id},
                )
            ).one()
            count = (
                await connection.execute(
                    text("""
                SELECT count(*) FROM sender.replay_commands WHERE tenant_id=:tenant AND job_id=:job
            """),
                    {"tenant": original.tenant_id, "job": original.job_id},
                )
            ).scalar_one()
        assert audit == (actor, "Repair verified destination", command) and count == 1
        replacement = await claim_one(f.worker, uuid4())
        assert replacement is not None
        assert (
            replacement.job_id,
            replacement.generation,
            replacement.cycle,
            replacement.cycle_attempts,
            replacement.total_attempts,
        ) == (original.job_id, 2, 2, 1, 2)
    finally:
        await api.dispose()


@pytest.mark.asyncio
async def test_replay_blocks_revoked_delivery_key(worker_fixture) -> None:
    f = worker_fixture
    original = f.claim
    observation = Observation(409, None, "http_status", 10)
    assert await finalize(
        f.worker, original, observation, decide(observation, original.cycle_attempts)
    )
    api = make_engine(f.profile, "api")
    key = {"tenant": original.tenant_id, "key": original.signing_key_ref}
    try:
        async with f.owner.begin() as connection:
            await connection.execute(
                text("""
                UPDATE sender.delivery_credentials SET revoked_at=clock_timestamp()
                WHERE tenant_id=:tenant AND key_id=:key
            """),
                key,
            )
            version = (
                await connection.execute(
                    text("SELECT row_version FROM sender.jobs WHERE tenant_id=:tenant AND id=:job"),
                    {**key, "job": original.job_id},
                )
            ).scalar_one()
        with pytest.raises(WireError) as error:
            await replay_job(
                api,
                f.profile,
                tenant_id=original.tenant_id,
                job_id=original.job_id,
                actor_id=uuid4(),
                command_id=uuid4(),
                expected_version=version,
                reason="Try replay",
            )
        assert error.value.code == "replay_route_unavailable"
        async with f.owner.connect() as connection:
            assert (
                await connection.execute(
                    text("SELECT state FROM sender.jobs WHERE tenant_id=:tenant AND id=:job"),
                    {**key, "job": original.job_id},
                )
            ).scalar_one() == "dead"
    finally:
        async with f.owner.begin() as connection:
            await connection.execute(
                text("""
                UPDATE sender.delivery_credentials SET revoked_at=NULL
                WHERE tenant_id=:tenant AND key_id=:key
            """),
                key,
            )
        await api.dispose()
