import asyncio
import json
import time
from uuid import uuid4

import pytest
from sqlalchemy import event, text

from evaluation.reports.metrics import distribution
from relayledger.credentials import load_credential
from relayledger.database import make_engine
from relayledger.ingestion import accept_event
from relayledger.profiles import Profile
from relayledger.queue import claim_one
from relayledger.reaper import reclaim_expired
from relayledger.retry import decide
from relayledger.signing import SignedHeaders, WireError, parse_event
from relayledger.worker.dispatch import Observation
from relayledger.worker.finalize import finalize
from tools.producer import booking_bytes


async def cleanup(owner, prefix):
    async with owner.begin() as db:
        for table in ("late_observations", "attempts", "transitions"):
            await db.execute(
                text(f"""
                DELETE FROM sender.{table} c USING sender.jobs j,sender.events e
                WHERE (c.tenant_id,c.job_id)=(j.tenant_id,j.id)
                  AND (j.tenant_id,j.event_id)=(e.tenant_id,e.id) AND e.external_event_id LIKE :prefix
            """),
                {"prefix": prefix + "%"},
            )
        await db.execute(
            text("""
            DELETE FROM sender.jobs j USING sender.events e
            WHERE (j.tenant_id,j.event_id)=(e.tenant_id,e.id) AND e.external_event_id LIKE :prefix
        """),
            {"prefix": prefix + "%"},
        )
        await db.execute(
            text("DELETE FROM sender.events WHERE external_event_id LIKE :prefix"),
            {"prefix": prefix + "%"},
        )


async def submit(api, credential, event_id):
    body = booking_bytes(event_id)
    headers = SignedHeaders(credential.key_id, int(time.time()), uuid4().hex, "unused")
    return await accept_event(api, credential, headers, body, parse_event(body), uuid4())


@pytest.mark.asyncio
async def test_quiet_tenant_progress_and_reclaimed_capacity() -> None:
    profile = Profile("queue")
    owner, api, worker = (
        make_engine(profile, "migrator"),
        make_engine(profile, "api"),
        make_engine(profile, "worker"),
    )
    prefix = f"fair-{uuid4().hex}"
    try:
        async with api.begin() as db:
            a = await load_credential(db, "queue-a-ingest")
            b = await load_credential(db, "queue-b-ingest")
        for index in range(5):
            await submit(api, a, f"{prefix}-a-{index}")
        await submit(api, b, f"{prefix}-b")
        first = await claim_one(worker, uuid4())
        second = await claim_one(worker, uuid4())
        assert (
            first and second and {first.tenant_id, second.tenant_id} == {a.tenant_id, b.tenant_id}
        )
        third = await claim_one(worker, uuid4())
        assert third and third.tenant_id == a.tenant_id
        assert await claim_one(worker, uuid4()) is None
        a_claim = next(item for item in (first, second) if item.tenant_id == a.tenant_id)
        async with owner.begin() as db:
            await db.execute(
                text("""
                UPDATE sender.jobs SET lease_until=clock_timestamp()-interval '1 second'
                WHERE tenant_id=:tenant AND id=:job
            """),
                {"tenant": a.tenant_id, "job": a_claim.job_id},
            )
        assert await reclaim_expired(worker, uuid4(), uniform=lambda low, high: 0) == 1
        replacement = await claim_one(worker, uuid4())
        assert replacement and replacement.tenant_id == a.tenant_id
        async with owner.connect() as db:
            counts = (
                await db.execute(
                    text("""
                SELECT tenant_id,count(*) FILTER(WHERE state='leased'),count(*)
                FROM sender.jobs GROUP BY tenant_id
            """)
                )
            ).all()
        assert {row[0]: (row[1], row[2]) for row in counts} == {
            a.tenant_id: (2, 5),
            b.tenant_id: (1, 1),
        }
    finally:
        await cleanup(owner, prefix)
        await owner.dispose()
        await api.dispose()
        await worker.dispose()


@pytest.mark.asyncio
async def test_concurrent_token_budget_and_duplicate_recovery() -> None:
    profile = Profile("test")
    owner, api = make_engine(profile, "migrator"), make_engine(profile, "api")
    prefix = f"quota-{uuid4().hex}"
    saved = None
    tenant = None
    try:
        async with api.begin() as db:
            credential = await load_credential(db, "test-a-ingest")
        tenant = credential.tenant_id
        async with owner.begin() as db:
            saved = (
                await db.execute(
                    text("""
                SELECT capacity,refill_per_second,balance_milli,refill_at FROM sender.limits
                WHERE tenant_id=:tenant
            """),
                    {"tenant": tenant},
                )
            ).one()
            await db.execute(
                text("""
                UPDATE sender.limits SET capacity=1,refill_per_second=1,balance_milli=1000,
                    refill_at=clock_timestamp()+interval '10 minutes'
                WHERE tenant_id=:tenant
            """),
                {"tenant": tenant},
            )
        gate = asyncio.Event()

        async def contender(suffix):
            await gate.wait()
            try:
                result = await submit(api, credential, f"{prefix}-{suffix}")
                return result
            except WireError as error:
                return error.code

        tasks = [asyncio.create_task(contender(suffix)) for suffix in ("a", "b")]
        gate.set()
        results = await asyncio.wait_for(asyncio.gather(*tasks), timeout=10)
        assert results.count("tenant_rate_limit") == 1
        accepted = next(item for item in results if not isinstance(item, str))
        duplicate = await submit(api, credential, accepted.event_id)
        assert duplicate.duplicate and duplicate.event_ref == accepted.event_ref
        async with owner.connect() as db:
            count = (
                await db.execute(
                    text("SELECT count(*) FROM sender.events WHERE external_event_id LIKE :prefix"),
                    {"prefix": prefix + "%"},
                )
            ).scalar_one()
        assert count == 1
    finally:
        if saved is not None and tenant is not None:
            async with owner.begin() as db:
                await db.execute(
                    text("""
                    UPDATE sender.limits SET capacity=:capacity,refill_per_second=:rate,
                        balance_milli=:balance,refill_at=:refill WHERE tenant_id=:tenant
                """),
                    {
                        "tenant": tenant,
                        "capacity": saved[0],
                        "rate": saved[1],
                        "balance": saved[2],
                        "refill": saved[3],
                    },
                )
        await cleanup(owner, prefix)
        await api.dispose()
        await owner.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("workers", [1, 2])
async def test_saturated_equal_cost_claim_fairness(workers: int) -> None:
    profile = Profile("queue")
    owner, api, worker = (
        make_engine(profile, "migrator"),
        make_engine(profile, "api"),
        make_engine(profile, "worker"),
    )
    prefix = f"fair-saturated-{uuid4().hex}"
    try:
        async with api.begin() as db:
            tenants = [await load_credential(db, f"queue-{name}-ingest") for name in ("a", "b")]
        for index in range(60):
            for number, tenant in enumerate(tenants):
                await submit(api, tenant, f"{prefix}-{number}-{index}")
        samples = {tenant.tenant_id: [] for tenant in tenants}
        durations = []
        claim_queries = {}

        @event.listens_for(worker.sync_engine, "before_cursor_execute")
        def capture_claim_sql(_connection, _cursor, statement, parameters, _context, _many):
            if statement.lstrip().startswith("SELECT"):
                for name, marker in (
                    ("tenant_turn", "ORDER BY s.last_served"),
                    ("due_job", "ORDER BY available_at,id"),
                ):
                    if marker in statement and name not in claim_queries:
                        claim_queries[name] = (statement, parameters)

        empty_claims = 0
        observation = Observation(400, None, None, 0)
        started = time.monotonic()

        async def consume() -> None:
            nonlocal empty_claims
            worker_id = uuid4()
            for _ in range(80 // workers):
                while True:
                    tick = time.monotonic()
                    claim = await claim_one(worker, worker_id)
                    if claim is not None:
                        durations.append((time.monotonic() - tick) * 1000)
                        break
                    empty_claims += 1
                    await asyncio.sleep(0.005)
                samples[claim.tenant_id].append(time.monotonic() - started)
                # Equal-cost terminal observation isolates scheduler behavior from HTTP timing.
                await asyncio.sleep(0.01)
                assert await finalize(worker, claim, observation, decide(observation, 1))

        await asyncio.wait_for(asyncio.gather(*(consume() for _ in range(workers))), timeout=30)
        elapsed = time.monotonic() - started
        counts = [len(times) for times in samples.values()]
        jain = sum(counts) ** 2 / (len(counts) * sum(count**2 for count in counts))
        waits = [
            max(b - a for a, b in zip([0.0, *times], [*times, elapsed]))
            for times in samples.values()
        ]
        assert jain >= 0.90
        assert sum(counts) == 80 and max(counts) < 60
        assert max(waits) < 2.0
        async with owner.connect() as db:
            remaining = (
                await db.execute(
                    text("""
                SELECT j.tenant_id,count(*) FILTER (WHERE j.state='ready'),
                       count(*) FILTER (WHERE j.state='leased')
                FROM sender.jobs j JOIN sender.events e
                  ON (e.tenant_id,e.id)=(j.tenant_id,j.event_id)
                WHERE e.external_event_id LIKE :prefix GROUP BY j.tenant_id
            """),
                    {"prefix": prefix + "%"},
                )
            ).all()
        assert len(remaining) == 2 and all(
            ready > 0 and leased == 0 for _, ready, leased in remaining
        )
        assert set(claim_queries) == {"tenant_turn", "due_job"}
        for name, (statement, parameters) in claim_queries.items():
            async with worker.begin() as db:
                plan = (
                    await db.exec_driver_sql(
                        "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + statement, parameters
                    )
                ).scalar_one()[0]
            print(json.dumps({"workers": workers, "query": name, "explain": plan}))
        print(
            json.dumps(
                {
                    "workers": workers,
                    "claims": counts,
                    "jain": jain,
                    "max_wait_seconds": max(waits),
                    "elapsed_seconds": elapsed,
                    "empty_claims": empty_claims,
                    "claim_p95_ms": distribution(durations).p95_ms,
                    "remaining_ready": sorted(ready for _, ready, _ in remaining),
                }
            )
        )
    finally:
        await cleanup(owner, prefix)
        await owner.dispose()
        await api.dispose()
        await worker.dispose()
