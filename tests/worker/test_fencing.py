import asyncio
import time
from uuid import uuid4

import pytest
from sqlalchemy import text

from relayledger.credentials import load_credential
from relayledger.database import make_engine
from relayledger.ingestion import accept_event
from relayledger.retry import decide
from relayledger.settings import Settings
from relayledger.signing import SignedHeaders, parse_event
from relayledger.wire import Receipt
from relayledger.worker.dispatch import Observation
from relayledger.worker.finalize import finalize
from relayledger.worker.runtime import Worker
from tools.producer import booking_bytes


def success(claim) -> Observation:
    return Observation(
        200,
        Receipt(
            receipt_id=uuid4(),
            event_id=claim.external_event_id,
            booking_ref=parse_event(claim.body).data.booking_ref,
            payload_sha256=claim.sha256,
            reservation_id=uuid4(),
        ),
        None,
        20,
    )


@pytest.mark.asyncio
async def test_valid_fence_finalizes_atomically(worker_fixture) -> None:
    f = worker_fixture
    claim = f.claim
    result = success(claim)
    assert await finalize(f.worker, claim, result, decide(result, 1))
    async with f.owner.connect() as connection:
        job = (
            await connection.execute(
                text("""
            SELECT state,receipt_id,lease_owner,lease_until FROM sender.jobs
            WHERE tenant_id=:tenant AND id=:job
        """),
                {"tenant": claim.tenant_id, "job": claim.job_id},
            )
        ).one()
        attempt = (
            await connection.execute(
                text("""
            SELECT classification,outcome,finished_at FROM sender.attempts
            WHERE tenant_id=:tenant AND job_id=:job
        """),
                {"tenant": claim.tenant_id, "job": claim.job_id},
            )
        ).one()
    assert job == ("delivered", result.receipt.receipt_id, None, None)
    assert attempt[0:2] == ("success", "acknowledged") and attempt[2] is not None


@pytest.mark.asyncio
async def test_expired_owner_cannot_finalize_even_before_reclaim(worker_fixture) -> None:
    f = worker_fixture
    claim = f.claim
    async with f.owner.begin() as connection:
        await connection.execute(
            text("""
            UPDATE sender.jobs SET lease_until=clock_timestamp()-interval '1 second'
            WHERE tenant_id=:tenant AND id=:job
        """),
            {"tenant": claim.tenant_id, "job": claim.job_id},
        )
    result = success(claim)
    assert not await finalize(f.worker, claim, result, decide(result, 1))
    async with f.owner.connect() as connection:
        job = (
            await connection.execute(
                text("""
            SELECT state,generation,receipt_id FROM sender.jobs WHERE tenant_id=:tenant AND id=:job
        """),
                {"tenant": claim.tenant_id, "job": claim.job_id},
            )
        ).one()
        finished = (
            await connection.execute(
                text("""
            SELECT finished_at FROM sender.attempts WHERE tenant_id=:tenant AND job_id=:job
        """),
                {"tenant": claim.tenant_id, "job": claim.job_id},
            )
        ).scalar_one()
        late = (
            await connection.execute(
                text("""
            SELECT receipt_id FROM sender.late_observations WHERE tenant_id=:tenant AND job_id=:job
        """),
                {"tenant": claim.tenant_id, "job": claim.job_id},
            )
        ).scalar_one()
    assert job == ("leased", 1, None) and finished is None and late == result.receipt.receipt_id


@pytest.mark.asyncio
async def test_drain_finishes_inflight_and_stops_new_claims(worker_fixture) -> None:
    f = worker_fixture
    api = make_engine(f.profile, "api")
    received, release = asyncio.Event(), asyncio.Event()
    prefix = f"drain-{uuid4().hex}"
    events = []
    runtime = None
    task = None

    async def peer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            headers = (await reader.readuntil(b"\r\n\r\n")).decode("ascii")
            length = next(
                int(line.split(":", 1)[1])
                for line in headers.split("\r\n")
                if line.lower().startswith("content-length:")
            )
            body = await reader.readexactly(length)
            event = parse_event(body)
            from relayledger.signing import digest

            receipt = (
                Receipt(
                    receipt_id=uuid4(),
                    event_id=event.event_id,
                    booking_ref=event.data.booking_ref,
                    payload_sha256=digest(body),
                    reservation_id=uuid4(),
                )
                .model_dump_json()
                .encode()
            )
            received.set()
            await release.wait()
            writer.write(
                f"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {len(receipt)}\r\nConnection: close\r\n\r\n".encode()
                + receipt
            )
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    server = await asyncio.start_server(peer, "127.0.0.1", 0)
    try:
        async with api.begin() as connection:
            credential = await load_credential(connection, "queue-a-ingest")
        for index in range(2):
            body = booking_bytes(f"{prefix}-{index}")
            signed = SignedHeaders(credential.key_id, int(time.time()), uuid4().hex, "unused")
            accepted = await accept_event(api, credential, signed, body, parse_event(body), uuid4())
            events.append(accepted.event_ref)
        runtime = Worker(
            Settings(
                profile="queue", sink_port=server.sockets[0].getsockname()[1], worker_concurrency=1
            ),
            f.worker,
        )
        task = asyncio.create_task(runtime.run())
        await asyncio.wait_for(received.wait(), timeout=5)
        runtime.request_drain()
        release.set()
        await asyncio.wait_for(task, timeout=8)
        async with f.owner.connect() as connection:
            results = (
                (
                    await connection.execute(
                        text("""
                SELECT state FROM sender.jobs WHERE event_id IN (:a,:b) ORDER BY state
            """),
                        {"a": events[0], "b": events[1]},
                    )
                )
                .scalars()
                .all()
            )
        assert results == ["delivered", "ready"]
    finally:
        release.set()
        if runtime is not None:
            runtime.request_drain()
        if task is not None and not task.done():
            await asyncio.wait_for(task, timeout=8)
        server.close()
        await server.wait_closed()
        async with f.owner.begin() as connection:
            for table in ("late_observations", "attempts", "transitions"):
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
                WHERE (j.tenant_id,j.event_id)=(e.tenant_id,e.id) AND e.external_event_id LIKE :prefix
            """),
                {"prefix": prefix + "%"},
            )
            await connection.execute(
                text("DELETE FROM sender.events WHERE external_event_id LIKE :prefix"),
                {"prefix": prefix + "%"},
            )
        await api.dispose()
