import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from relayledger.credentials import resolve_secret
from relayledger.database import make_engine
from relayledger.settings import Settings
from relayledger.signing import SignedHeaders, WireError, parse_event, verify
from relayledger.wire import Receipt
from relayledger.worker.dispatch import DELIVERY_PATH, delivery_client, dispatch


@pytest.mark.asyncio
@pytest.mark.parametrize("valid_receipt", [True, False])
async def test_dispatch_real_peer_no_open_transaction(worker_fixture, valid_receipt: bool) -> None:
    fixture = worker_fixture
    claim = fixture.claim
    observer = make_engine(fixture.profile, "worker")
    event = parse_event(claim.body)
    received = asyncio.Event()
    failures = []

    async def peer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            block = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=3)
            lines = block.decode("ascii").split("\r\n")
            assert lines[0] == f"POST {DELIVERY_PATH} HTTP/1.1"
            metadata = {
                name.lower(): value.strip()
                for name, value in (line.split(":", 1) for line in lines[1:] if line)
            }
            raw = await reader.readexactly(int(metadata["content-length"]))
            assert raw == claim.body
            headers = SignedHeaders(
                metadata["x-rl-key-id"],
                int(metadata["x-rl-timestamp"]),
                metadata["x-rl-nonce"],
                metadata["x-rl-signature"],
            )
            secret = resolve_secret(fixture.profile, claim.signing_key_ref, direction="deliver")
            verify(secret, headers, "deliver", "POST", DELIVERY_PATH, raw)
            async with observer.connect() as connection:
                count = (
                    await connection.execute(
                        text("""
                    SELECT count(*) FROM pg_stat_activity
                    WHERE usename=current_user AND pid<>pg_backend_pid() AND xact_start IS NOT NULL
                """)
                    )
                ).scalar_one()
            assert count == 0
            await asyncio.sleep(0.1)
            if valid_receipt:
                response = (
                    Receipt(
                        receipt_id=uuid4(),
                        event_id=claim.external_event_id,
                        booking_ref=event.data.booking_ref,
                        payload_sha256=claim.sha256,
                        reservation_id=uuid4(),
                    )
                    .model_dump_json()
                    .encode()
                )
            else:
                response = b'{"receipt_id":"malformed"}'
            writer.write(
                f"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {len(response)}\r\nConnection: close\r\n\r\n".encode()
                + response
            )
            await writer.drain()
            received.set()
        except (
            AssertionError,
            OSError,
            TimeoutError,
            asyncio.IncompleteReadError,
            KeyError,
            ValueError,
            SQLAlchemyError,
            WireError,
        ) as error:
            failures.append(str(error))
        finally:
            writer.close()
            await writer.wait_closed()

    server = await asyncio.start_server(peer, "127.0.0.1", 0)
    try:
        port = server.sockets[0].getsockname()[1]
        settings = Settings(profile="queue", sink_port=port)
        async with delivery_client(2) as client:
            observation = await dispatch(fixture.worker, client, settings, claim)
        assert not failures
        assert received.is_set() and observation.status_code == 200
        if valid_receipt:
            assert observation.receipt is not None and observation.error_code is None
        else:
            assert observation.receipt is None and observation.error_code == "invalid_receipt"
        async with fixture.owner.connect() as connection:
            marker = (
                await connection.execute(
                    text("""
                SELECT dispatched_at FROM sender.attempts WHERE tenant_id=:tenant AND job_id=:job
            """),
                    {"tenant": claim.tenant_id, "job": claim.job_id},
                )
            ).scalar_one()
        assert marker is not None
    finally:
        server.close()
        await server.wait_closed()
        await observer.dispose()


@pytest.mark.asyncio
async def test_expired_lease_does_not_dispatch(worker_fixture) -> None:
    fixture = worker_fixture
    claim = fixture.claim
    async with fixture.owner.begin() as connection:
        await connection.execute(
            text("""
            UPDATE sender.jobs SET lease_until=clock_timestamp()-interval '1 second'
            WHERE tenant_id=:tenant AND id=:job
        """),
            {"tenant": claim.tenant_id, "job": claim.job_id},
        )
    async with delivery_client(1) as client:
        result = await dispatch(fixture.worker, client, Settings(profile="queue"), claim)
    assert result.error_code == "stale_lease"
    async with fixture.owner.connect() as connection:
        assert (
            await connection.execute(
                text("""
            SELECT dispatched_at FROM sender.attempts WHERE tenant_id=:tenant AND job_id=:job
        """),
                {"tenant": claim.tenant_id, "job": claim.job_id},
            )
        ).scalar_one_or_none() is None
