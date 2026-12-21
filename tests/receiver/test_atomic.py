import asyncio
import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from receiver.app import create_receiver
from receiver.auth import DELIVERY_PATH, authenticate_delivery
from receiver.booking import commit_booking
from relayledger.credentials import resolve_secret
from relayledger.database import make_engine
from relayledger.profiles import Profile
from relayledger.settings import Settings
from relayledger.signing import SignedHeaders, parse_event, sign
from tools.producer import booking_bytes


@dataclass
class ReceiverFixture:
    owner: AsyncEngine
    engine: AsyncEngine
    client: httpx.AsyncClient
    event_id: str
    body: bytes

    def headers(self, body: bytes, tenant: str = "a") -> dict[str, str]:
        profile = Profile("test")
        key = f"test-{tenant}-deliver"
        secret = resolve_secret(profile, key, direction="deliver")
        return {
            "Content-Type": "application/json",
            **sign(secret, "deliver", "POST", DELIVERY_PATH, key, body),
        }

    async def counts(self) -> tuple[int, int]:
        async with self.owner.connect() as connection:
            result = await connection.execute(
                text("""
                SELECT (SELECT count(*) FROM sink.receipts WHERE external_event_id LIKE :prefix),
                       (SELECT count(*) FROM sink.reservations b JOIN sink.receipts r
                        ON (b.tenant_id,b.receipt_id)=(r.tenant_id,r.receipt_id)
                        WHERE r.external_event_id LIKE :prefix)
            """),
                {"prefix": self.event_id + "%"},
            )
            row = result.one()
            return row[0], row[1]


@pytest.fixture
async def receiver_fixture() -> AsyncIterator[ReceiverFixture]:
    profile = Profile("test")
    engine, owner = make_engine(profile, "sink"), make_engine(profile, "migrator")
    app = create_receiver(Settings(profile="test"), engine)
    event_id = f"sink-{uuid4().hex}"
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            yield ReceiverFixture(owner, engine, client, event_id, booking_bytes(event_id))
    finally:
        async with owner.begin() as connection:
            for table in ("observations", "reservations"):
                await connection.execute(
                    text(f"""
                    DELETE FROM sink.{table} child USING sink.receipts r
                    WHERE (child.tenant_id,child.receipt_id)=(r.tenant_id,r.receipt_id)
                    AND r.external_event_id LIKE :prefix
                """),
                    {"prefix": event_id + "%"},
                )
            await connection.execute(
                text("DELETE FROM sink.receipts WHERE external_event_id LIKE :prefix"),
                {"prefix": event_id + "%"},
            )
        await engine.dispose()
        await owner.dispose()


@pytest.mark.asyncio
async def test_concurrent_same_receipt_and_one_reservation(
    receiver_fixture: ReceiverFixture,
) -> None:
    f = receiver_fixture
    gate = asyncio.Event()

    async def deliver():
        await gate.wait()
        return await f.client.post(DELIVERY_PATH, content=f.body, headers=f.headers(f.body))

    pending = [asyncio.create_task(deliver()) for _ in range(2)]
    gate.set()
    first, second = await asyncio.wait_for(asyncio.gather(*pending), timeout=10)
    assert first.status_code == second.status_code == 200
    assert first.content == second.content
    assert await f.counts() == (1, 1)
    async with f.owner.connect() as connection:
        observations = (
            (
                await connection.execute(
                    text("""
            SELECT duplicate FROM sink.observations WHERE receipt_id=:id ORDER BY id
        """),
                    {"id": first.json()["receipt_id"]},
                )
            )
            .scalars()
            .all()
        )
    assert observations == [False, True]


@pytest.mark.asyncio
async def test_business_conflict_and_event_digest_conflict(
    receiver_fixture: ReceiverFixture,
) -> None:
    f = receiver_fixture
    first = await f.client.post(DELIVERY_PATH, content=f.body, headers=f.headers(f.body))
    assert first.status_code == 200
    new_event = json.loads(f.body)
    new_event["event_id"] += "-other"
    changed = json.dumps(new_event, separators=(",", ":")).encode()
    conflict = await f.client.post(DELIVERY_PATH, content=changed, headers=f.headers(changed))
    assert conflict.status_code == 409 and conflict.json()["code"] == "booking_conflict"
    event_conflict = f.body + b" "
    result = await f.client.post(
        DELIVERY_PATH, content=event_conflict, headers=f.headers(event_conflict)
    )
    assert result.status_code == 409 and result.json()["code"] == "event_conflict"
    assert await f.counts() == (1, 1)
    other_tenant = await f.client.post(
        DELIVERY_PATH, content=f.body, headers=f.headers(f.body, "b")
    )
    assert (
        other_tenant.status_code == 200
        and other_tenant.json()["receipt_id"] != first.json()["receipt_id"]
    )
    assert await f.counts() == (2, 2)


@pytest.mark.asyncio
async def test_receiver_rolls_back_injected_failure(receiver_fixture: ReceiverFixture) -> None:
    f = receiver_fixture
    settings = Settings(profile="test")
    key = "test-a-deliver"
    nonce = uuid4().hex
    stamp = int(time.time())
    secret = resolve_secret(settings.database, key, direction="deliver")
    signed = sign(
        secret, "deliver", "POST", DELIVERY_PATH, key, f.body, timestamp=stamp, nonce=nonce
    )
    headers = SignedHeaders(key, stamp, nonce, signed["X-RL-Signature"])
    async with f.engine.begin() as connection:
        credential = await authenticate_delivery(connection, settings, headers, f.body)

    def fault() -> None:
        raise RuntimeError("intentional receipt fault")

    with pytest.raises(RuntimeError, match="intentional receipt fault"):
        await commit_booking(
            f.engine, credential, headers, f.body, parse_event(f.body), after_receipt_insert=fault
        )
    assert await f.counts() == (0, 0)
    stored = await commit_booking(f.engine, credential, headers, f.body, parse_event(f.body))
    assert await f.counts() == (1, 1)
    transport_retry = await f.client.post(DELIVERY_PATH, content=f.body, headers=f.headers(f.body))
    assert transport_retry.content == stored
