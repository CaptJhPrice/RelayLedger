import json
import time
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text

from receiver.app import create_receiver
from relayledger.analytics import sample_queues
from relayledger.app import create_app
from relayledger.credentials import resolve_secret
from relayledger.database import make_engine
from relayledger.profiles import Profile
from relayledger.queue import claim_one
from relayledger.retry import decide
from relayledger.settings import Settings
from relayledger.signing import sign
from relayledger.telemetry import heartbeat
from relayledger.wire import Receipt
from relayledger.worker.dispatch import Observation, prepare_dispatch
from relayledger.worker.finalize import finalize
from tools.producer import booking_bytes


@pytest.mark.asyncio
async def test_scoped_aggregates_cursor_history_and_trace_details() -> None:
    profile = Profile("test")
    owner, api, worker, sink = (
        make_engine(profile, "migrator"),
        make_engine(profile, "api"),
        make_engine(profile, "worker"),
        make_engine(profile, "sink"),
    )
    app = create_app(Settings(profile="test"), api)
    receiver = create_receiver(Settings(profile="test"), sink)
    prefix = f"metrics-{uuid4().hex}"
    boot = uuid4()
    passwords = json.loads(profile.credential_path.with_suffix(".console.json").read_text())
    origin = {"Origin": "http://127.0.0.1:8000"}

    async def login(client, name):
        response = await client.post(
            "/api/v1/auth/login", headers=origin, json={"login": name, "password": passwords[name]}
        )
        assert response.status_code == 200
        return response.json()

    async def submit(client, suffix, tenant):
        body = booking_bytes(f"{prefix}-{suffix}")
        key = f"test-{tenant}-ingest"
        path = "/api/v1/events"
        response = await client.post(
            path,
            headers={
                "Content-Type": "application/json",
                **sign(resolve_secret(profile, key), "ingest", "POST", path, key, body),
            },
            content=body,
        )
        assert response.status_code == 202
        return response.json()["event_ref"]

    try:
        async with (
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as a,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as b,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as platform,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=receiver), base_url="http://127.0.0.1:8001"
            ) as receiver_client,
        ):
            a_id = (await login(a, "test-a-viewer"))["memberships"][0]["tenant_id"]
            b_id = (await login(b, "test-b-viewer"))["memberships"][0]["tenant_id"]
            await login(platform, "test-platform")
            refs = [await submit(a, str(i), "a") for i in range(3)]
            await submit(b, "b", "b")
            first = (
                await a.get(
                    "/api/v1/events", params={"tenant_id": a_id, "limit": 2, "consumer": "bookings"}
                )
            ).json()
            assert [item["event_ref"] for item in first["items"]] == refs[::-1][:2]
            fresh = await submit(a, "new", "a")
            next_page = (
                await a.get(
                    "/api/v1/events",
                    params={
                        "tenant_id": a_id,
                        "limit": 2,
                        "consumer": "bookings",
                        "cursor": first["next_cursor"],
                    },
                )
            ).json()
            assert refs[0] in [item["event_ref"] for item in next_page["items"]]
            assert fresh not in [item["event_ref"] for item in next_page["items"]]
            invalid = await a.get(
                "/api/v1/events", params={"tenant_id": a_id, "from": "2000-01-01T00:00:00Z"}
            )
            assert invalid.status_code == 400
            await heartbeat(worker, boot, 2, False)
            claim = await claim_one(worker, boot)
            assert claim is not None and claim.external_event_id.startswith(prefix)
            assert await prepare_dispatch(worker, claim) is None
            path = "/internal/v1/bookings"
            started = time.monotonic()
            response = await receiver_client.post(
                path,
                headers={
                    "Content-Type": "application/json",
                    **sign(
                        resolve_secret(profile, claim.signing_key_ref, direction="deliver"),
                        "deliver",
                        "POST",
                        path,
                        claim.signing_key_ref,
                        claim.body,
                    ),
                },
                content=claim.body,
            )
            assert response.status_code == 200
            observed = Observation(
                200,
                Receipt.model_validate_json(response.content),
                None,
                int((time.monotonic() - started) * 1000),
            )
            assert await finalize(worker, claim, observed, decide(observed, 1))
            await sample_queues(worker)
            for client, tenant in ((a, a_id), (b, b_id)):
                summary = await client.get("/api/v1/metrics/summary", params={"tenant_id": tenant})
                assert summary.status_code == 200, summary.text
                data = summary.json()
                async with owner.connect() as db:
                    truth = (
                        await db.execute(
                            text("""
                        SELECT (SELECT count(*) FROM sender.events WHERE tenant_id=:tenant),
                               (SELECT count(*) FROM sender.jobs WHERE tenant_id=:tenant AND state='ready'),
                               (SELECT count(*) FROM sender.jobs WHERE tenant_id=:tenant AND state='delivered'),
                               (SELECT count(*) FROM sender.attempts WHERE tenant_id=:tenant)
                    """),
                            {"tenant": UUID(tenant)},
                        )
                    ).one()
                assert (
                    data["events"],
                    data["ready"],
                    data["delivered"],
                    data["total_attempts"],
                ) == tuple(truth)
                history = (
                    await client.get("/api/v1/metrics/history", params={"tenant_id": tenant})
                ).json()
                assert history and history[-1]["delivered"] == data["delivered"]
            client = a if str(claim.tenant_id) == a_id else b
            tenant = str(claim.tenant_id)
            path = f"/api/v1/events/{claim.event_ref}"
            attempts = (await client.get(path + "/attempts", params={"tenant_id": tenant})).json()
            timeline = (await client.get(path + "/timeline", params={"tenant_id": tenant})).json()
            assert attempts["items"][0]["generation"] == claim.generation
            assert attempts["items"][0]["outcome"] == "acknowledged"
            assert {item["reason_code"] for item in timeline["items"]} >= {
                "accepted",
                "claimed",
                "receipt_valid",
            }
            jobs = (
                await client.get(
                    "/api/v1/queues/jobs",
                    params={"tenant_id": tenant, "availability": "due", "consumer": "bookings"},
                )
            ).json()
            assert all(row["consumer_id"] == "bookings" for row in jobs["items"])
            other_client = b if client is a else a
            assert (
                await other_client.get("/api/v1/queues/jobs", params={"tenant_id": tenant})
            ).status_code == 404
            assert (
                await client.get(
                    "/api/v1/queues/jobs", params={"tenant_id": tenant, "availability": "invalid"}
                )
            ).status_code == 400
            missing_route = (
                await client.get(
                    "/api/v1/queues", params={"tenant_id": tenant, "consumer": "nonexistent"}
                )
            ).json()
            assert missing_route["due"] == missing_route["delayed"] == missing_route["leased"] == 0
            tenant_workers = (
                await client.get("/api/v1/workers", params={"tenant_id": tenant})
            ).json()["items"]
            assert any(row["boot_id"] == str(boot) for row in tenant_workers)
            assert all("process_id" not in row for row in tenant_workers)
            observed = next(row for row in tenant_workers if row["boot_id"] == str(boot))
            assert observed["scoped_claims"] >= 1 and observed["scoped_in_flight"] == 0
            platform_workers = (await platform.get("/api/v1/workers")).json()["items"]
            assert any(
                row["boot_id"] == str(boot) and row["process_id"] > 0 for row in platform_workers
            )
    finally:
        async with owner.begin() as connection:
            for table in ("late_observations", "attempts", "transitions"):
                await connection.execute(
                    text(f"""
                    DELETE FROM sender.{table} c USING sender.jobs j,sender.events e
                    WHERE (c.tenant_id,c.job_id)=(j.tenant_id,j.id)
                      AND (j.tenant_id,j.event_id)=(e.tenant_id,e.id) AND e.external_event_id LIKE :prefix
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
            for table in ("observations", "reservations"):
                await connection.execute(
                    text(f"""
                    DELETE FROM sink.{table} c USING sink.receipts r
                    WHERE (c.tenant_id,c.receipt_id)=(r.tenant_id,r.receipt_id)
                      AND r.external_event_id LIKE :prefix
                """),
                    {"prefix": prefix + "%"},
                )
            await connection.execute(
                text("DELETE FROM sink.receipts WHERE external_event_id LIKE :prefix"),
                {"prefix": prefix + "%"},
            )
            await connection.execute(
                text("DELETE FROM sender.workers WHERE boot_id=:boot"), {"boot": boot}
            )
        await api.dispose()
        await worker.dispose()
        await sink.dispose()
        await owner.dispose()
