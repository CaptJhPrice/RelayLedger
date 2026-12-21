import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from relayledger.credentials import Credential
from relayledger.database import make_engine
from relayledger.ingestion import accept_event
from relayledger.profiles import Profile
from relayledger.signing import SignedHeaders, WireError, parse_event

BODY = (
    b'{"event_id":"evt_demo_1","type":"booking.created","schema_version":1,'
    b'"occurred_at":"2026-12-21T08:00:00Z","data":{"booking_ref":"B-1",'
    b'"check_in":"2027-02-01","check_out":"2027-02-03","guest_ref":"fictional-1"}}'
)


@dataclass
class Fixture:
    owner: AsyncEngine
    api: AsyncEngine
    credential: Credential
    destination: UUID

    async def ingest(self, body: bytes = BODY, *, fault=None):
        headers = SignedHeaders(self.credential.key_id, int(time.time()), uuid4().hex, "unused")
        return await accept_event(
            self.api,
            self.credential,
            headers,
            body,
            parse_event(body),
            uuid4(),
            after_event_insert=fault,
        )

    async def counts(self) -> tuple[int, int, int, int]:
        values = []
        async with self.owner.connect() as connection:
            for table in ("events", "jobs", "transitions", "signed_requests"):
                result = await connection.execute(
                    text(f"SELECT count(*) FROM sender.{table} WHERE tenant_id=:tenant"),
                    {"tenant": self.credential.tenant_id},
                )
                values.append(result.scalar_one())
        return tuple(values)


@asynccontextmanager
async def create_fixture() -> AsyncIterator[Fixture]:
    profile = Profile("test")
    owner, api = make_engine(profile, "migrator"), make_engine(profile, "api")
    tenant, key, destination = uuid4(), uuid4(), uuid4()
    key_id = f"k-{key.hex}"
    credential = Credential(key, tenant, "fixture", key_id, "dummy")
    try:
        async with owner.begin() as connection:
            await connection.execute(
                text("""
                INSERT INTO sender.tenants(id,slug,backlog_limit) VALUES (:id,:slug,1)
            """),
                {"id": tenant, "slug": f"t-{tenant.hex}"},
            )
            await connection.execute(
                text("""
                INSERT INTO sender.credentials
                   (id,tenant_id,key_id,producer_id,key_version,secret_ref,valid_until)
                VALUES (:id,:tenant,:key,'fixture',1,'dummy',now()+interval '1 day')
            """),
                {"id": key, "tenant": tenant, "key": key_id},
            )
            await connection.execute(
                text("""
                INSERT INTO sender.destinations
                    (id,tenant_id,consumer_id,alias,version,signing_key_ref)
                VALUES (:id,:tenant,'bookings','receiver',1,'dummy')
            """),
                {"id": destination, "tenant": tenant},
            )
            await connection.execute(
                text("""
                INSERT INTO sender.subscriptions
                    (tenant_id,producer_id,event_type,consumer_id,destination_id,version)
                VALUES (:tenant,'fixture','booking.created','bookings',:destination,1)
            """),
                {"tenant": tenant, "destination": destination},
            )
        yield Fixture(owner, api, credential, destination)
    finally:
        async with owner.begin() as connection:
            for table in (
                "transitions",
                "jobs",
                "events",
                "subscriptions",
                "destinations",
                "signed_requests",
                "credentials",
                "scheduler",
                "limits",
                "tenants",
            ):
                column = "id" if table == "tenants" else "tenant_id"
                await connection.execute(
                    text(f"DELETE FROM sender.{table} WHERE {column}=:tenant"), {"tenant": tenant}
                )
        await api.dispose()
        await owner.dispose()


@pytest.fixture
async def fixture() -> AsyncIterator[Fixture]:
    async with create_fixture() as value:
        yield value


@pytest.mark.asyncio
async def test_parallel_duplicates_and_quota(fixture: Fixture) -> None:
    gate = asyncio.Event()

    async def concurrent():
        await gate.wait()
        return await fixture.ingest()

    tasks = [asyncio.create_task(concurrent()) for _ in range(2)]
    gate.set()
    first, second = await asyncio.wait_for(asyncio.gather(*tasks), timeout=15)
    assert first.event_ref == second.event_ref
    assert sorted((first.duplicate, second.duplicate)) == [False, True]
    assert sorted((first.jobs_created, second.jobs_created)) == [0, 1]
    assert await fixture.counts() == (1, 1, 1, 2)
    with pytest.raises(WireError) as error:
        await fixture.ingest(BODY.replace(b'"evt_demo_1"', b'"evt_demo_2"'))
    assert error.value.status == 429
    assert (await fixture.ingest()).duplicate
    assert await fixture.counts() == (1, 1, 1, 3)


@pytest.mark.asyncio
async def test_conflict_keeps_immutable_event_and_jobs(fixture: Fixture) -> None:
    accepted = await fixture.ingest()
    with pytest.raises(WireError) as exc:
        await fixture.ingest(BODY.replace(b'"B-1"', b'"B-2"'))
    assert exc.value.status == 409
    assert await fixture.counts() == (1, 1, 1, 2)
    async with fixture.owner.connect() as connection:
        row = (
            await connection.execute(
                text("SELECT raw_body FROM sender.events WHERE id=:id AND tenant_id=:tenant"),
                {"id": accepted.event_ref, "tenant": fixture.credential.tenant_id},
            )
        ).scalar_one()
    assert row == BODY


@pytest.mark.asyncio
async def test_injected_event_job_failure_rolls_back_everything(fixture: Fixture) -> None:
    def fault() -> None:
        raise RuntimeError("intentional transaction failure")

    with pytest.raises(RuntimeError, match="intentional transaction failure"):
        await fixture.ingest(fault=fault)
    assert await fixture.counts() == (0, 0, 0, 0)
    assert (await fixture.ingest()).jobs_created == 1
    assert await fixture.counts() == (1, 1, 1, 1)


@pytest.mark.asyncio
async def test_no_active_route_rolls_back(fixture: Fixture) -> None:
    async with fixture.owner.begin() as connection:
        await connection.execute(
            text("UPDATE sender.destinations SET enabled=false WHERE id=:id AND tenant_id=:tenant"),
            {"id": fixture.destination, "tenant": fixture.credential.tenant_id},
        )
    with pytest.raises(WireError) as exc:
        await fixture.ingest()
    assert exc.value.status == 409
    assert await fixture.counts() == (0, 0, 0, 0)


@pytest.mark.asyncio
async def test_same_external_identity_across_two_tenants(fixture: Fixture) -> None:
    async with create_fixture() as other:
        first, second = await asyncio.gather(fixture.ingest(), other.ingest())
        assert first.event_ref != second.event_ref
        assert first.jobs_created == second.jobs_created == 1
        assert (await fixture.counts())[:2] == (1, 1)
        assert (await other.counts())[:2] == (1, 1)
