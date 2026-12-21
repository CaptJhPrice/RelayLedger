"""Real crash barriers, expiry race and late acknowledgment rejection."""

import asyncio
import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text

from relayledger.queue import claim_one
from relayledger.reaper import reclaim_expired
from relayledger.retry import decide
from relayledger.settings import Settings
from relayledger.signing import parse_event
from relayledger.wire import Receipt
from relayledger.worker.dispatch import Observation, delivery_client, dispatch
from relayledger.worker.finalize import finalize

CHILD = """
import asyncio, os, sys
from uuid import uuid4
from relayledger.database import make_engine
from relayledger.profiles import Profile
from relayledger.queue import claim_one
from relayledger.settings import Settings
from relayledger.worker.dispatch import delivery_client, dispatch
async def main():
    engine=make_engine(Profile('queue'),'worker')
    claim=await claim_one(engine,uuid4(),lease_seconds=2.5)
    assert claim is not None
    print('CLAIMED',flush=True)
    if sys.argv[1]=='commit':
        settings=Settings(profile='queue',sink_port=int(sys.argv[2]))
        async with delivery_client(1) as client:
            result=await dispatch(engine,client,settings,claim)
        assert result.receipt is not None
        print('RECEIVER_COMMITTED',flush=True)
    os._exit(17)
asyncio.run(main(),loop_factory=asyncio.SelectorEventLoop)
"""


async def crash_child(stage: str, port: int = 8001) -> None:
    result = await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-c", CHILD, stage, str(port)],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 17 and "CLAIMED" in result.stdout
    if stage == "commit":
        assert "RECEIVER_COMMITTED" in result.stdout


async def wait_expired(fixture) -> None:
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        async with fixture.owner.connect() as db:
            expired = (
                await db.execute(
                    text("""
                SELECT lease_until<=clock_timestamp() FROM sender.jobs WHERE event_id=:event
            """),
                    {"event": fixture.event_ref},
                )
            ).scalar_one()
        if expired:
            return
        await asyncio.sleep(0.05)
    raise AssertionError("Lease did not expire")


@pytest.mark.asyncio
async def test_actual_child_crash_after_claim(queued_fixture) -> None:
    f = queued_fixture
    await crash_child("claim")
    async with f.owner.connect() as db:
        row = (
            await db.execute(
                text("""
            SELECT j.state,a.dispatched_at FROM sender.jobs j JOIN sender.attempts a
              ON (j.tenant_id,j.id,j.generation)=(a.tenant_id,a.job_id,a.generation)
            WHERE j.event_id=:event
        """),
                {"event": f.event_ref},
            )
        ).one()
    assert row == ("leased", None)
    await wait_expired(f)
    assert await reclaim_expired(f.worker, uuid4(), uniform=lambda low, high: 0) == 1
    claim = await claim_one(f.worker, uuid4())
    assert claim is not None and claim.generation == 2 and claim.total_attempts == 2


@pytest.mark.asyncio
async def test_two_reapers_and_stale_reply_after_new_generation(worker_fixture) -> None:
    f = worker_fixture
    old = f.claim
    async with f.owner.begin() as db:
        await db.execute(
            text("""
            UPDATE sender.jobs SET lease_until=clock_timestamp()-interval '1 second'
            WHERE tenant_id=:tenant AND id=:job
        """),
            {"tenant": old.tenant_id, "job": old.job_id},
        )
    results = await asyncio.gather(
        *(reclaim_expired(f.worker, uuid4(), uniform=lambda low, high: 0) for _ in range(2))
    )
    assert sorted(results) == [0, 1]
    fresh = await claim_one(f.worker, uuid4())
    assert fresh is not None and fresh.generation == 2
    receipt = Receipt(
        receipt_id=uuid4(),
        event_id=fresh.external_event_id,
        booking_ref=parse_event(fresh.body).data.booking_ref,
        payload_sha256=fresh.sha256,
        reservation_id=uuid4(),
    )
    observation = Observation(200, receipt, None, 10)
    assert await finalize(f.worker, fresh, observation, decide(observation, 2))
    assert not await finalize(f.worker, old, observation, decide(observation, 1))
    async with f.owner.connect() as db:
        job = (
            await db.execute(
                text(
                    "SELECT state,generation,receipt_id FROM sender.jobs WHERE id=:job AND tenant_id=:tenant"
                ),
                {"job": old.job_id, "tenant": old.tenant_id},
            )
        ).one()
        attempts = (
            await db.execute(
                text("""
            SELECT generation,outcome FROM sender.attempts WHERE tenant_id=:tenant AND job_id=:job ORDER BY generation
        """),
                {"job": old.job_id, "tenant": old.tenant_id},
            )
        ).all()
    assert job == ("delivered", 2, receipt.receipt_id)
    assert attempts == [(1, "unknown"), (2, "acknowledged")]


@pytest.mark.asyncio
async def test_actual_child_crash_after_receiver_commit(queued_fixture) -> None:
    f = queued_fixture
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    child = await asyncio.to_thread(
        subprocess.Popen,
        [sys.executable, "-m", "tools.receiver", "--profile", "queue", "--port", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 15
        async with httpx.AsyncClient(timeout=1, trust_env=False) as client:
            while time.monotonic() < deadline:
                assert child.poll() is None
                try:
                    if (
                        await client.get(f"http://127.0.0.1:{port}/health/ready")
                    ).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(0.1)
            else:
                raise AssertionError("Receiver unavailable")
        await crash_child("commit", port)
        with f.profile.connect("evaluator") as db:
            committed = db.execute(
                "SELECT receipt_id FROM sink.receipts WHERE external_event_id=%s", (f.event_id,)
            ).fetchone()
        assert committed is not None
        await wait_expired(f)
        assert await reclaim_expired(f.worker, uuid4(), uniform=lambda low, high: 0) == 1
        replacement = await claim_one(f.worker, uuid4())
        assert replacement is not None and replacement.generation == 2
        async with delivery_client(1) as client:
            observed = await dispatch(
                f.worker, client, Settings(profile="queue", sink_port=port), replacement
            )
        assert observed.receipt is not None and observed.receipt.receipt_id == committed[0]
        assert await finalize(f.worker, replacement, observed, decide(observed, 2))
        with f.profile.connect("evaluator") as db:
            count = db.execute(
                """
                SELECT count(*) FROM sink.reservations b JOIN sink.receipts r
                 ON (b.tenant_id,b.receipt_id)=(r.tenant_id,r.receipt_id)
                 WHERE r.external_event_id=%s
            """,
                (f.event_id,),
            ).fetchone()
        assert count == (1,)
    finally:
        child.terminate()
        await asyncio.to_thread(child.wait, timeout=5)
