import json
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text

from relayledger.app import create_app
from relayledger.credentials import resolve_secret
from relayledger.database import make_engine
from relayledger.profiles import Profile
from relayledger.settings import Settings
from relayledger.signing import sign
from tools.producer import booking_bytes


@pytest.mark.asyncio
async def test_signed_ingestion_contract_and_durable_status() -> None:
    profile = Profile("test")
    engine = make_engine(profile, "api")
    owner = make_engine(profile, "migrator")
    app = create_app(Settings(profile="test"), engine)
    key_a, key_b = "test-a-ingest", "test-b-ingest"
    secret_a, secret_b = resolve_secret(profile, key_a), resolve_secret(profile, key_b)
    event_id = f"api-{uuid4().hex}"
    body = booking_bytes(event_id)
    event_ref = None
    path = "/api/v1/events"

    def signed(body: bytes, *, key=key_a, secret=secret_a) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            **sign(secret, "ingest", "POST", path, key, body),
        }

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            headers = signed(body)
            first = await client.post(path, headers=headers, content=body)
            assert first.status_code == 202, first.text
            accepted = first.json()
            event_ref = accepted["event_ref"]
            assert accepted["jobs_created"] == 1 and not accepted["duplicate"]
            assert first.headers["x-request-id"] == accepted["request_id"]
            # An independent connection queries committed state after 202.
            async with owner.connect() as connection:
                count = (
                    await connection.execute(
                        text("""
                    SELECT count(*) FROM sender.events e JOIN sender.jobs j
                    ON (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
                    WHERE e.external_event_id=:event AND e.producer_id='producer'
                """),
                        {"event": event_id},
                    )
                ).scalar_one()
                assert count == 1
            repeated_signed_request = await client.post(path, headers=headers, content=body)
            assert repeated_signed_request.status_code == 401
            duplicate = await client.post(path, headers=signed(body), content=body)
            assert duplicate.status_code == 200
            assert duplicate.json()["event_ref"] == event_ref
            assert duplicate.json()["duplicate"] and duplicate.json()["jobs_created"] == 0
            changed = json.loads(body)
            changed["data"]["guest_ref"] = "fictional-other"
            changed_body = json.dumps(changed, separators=(",", ":")).encode()
            conflict = await client.post(path, headers=signed(changed_body), content=changed_body)
            assert conflict.status_code == 409
            assert conflict.json()["code"] == "event_conflict"
            status_path = accepted["status_url"]
            own = await client.get(
                status_path, headers=sign(secret_a, "status", "GET", status_path, key_a, b"")
            )
            assert own.status_code == 200
            assert own.json()["jobs"] == [
                {"consumer_id": "bookings", "state": "ready", "total_attempts": 0}
            ]
            hidden = await client.get(
                status_path, headers=sign(secret_b, "status", "GET", status_path, key_b, b"")
            )
            assert hidden.status_code == 404
            assert hidden.json()["code"] == "not_found"
            altered = await client.post(path, headers=signed(body), content=changed_body)
            assert altered.status_code == 401
            schema = (await client.get("/openapi.json")).json()
            assert (
                "example"
                in schema["paths"][path]["post"]["requestBody"]["content"]["application/json"]
            )
    finally:
        # Remove only this test-generated immutable event and its children.
        async with owner.begin() as connection:
            for table in ("transitions", "jobs"):
                await connection.execute(
                    text(f"""
                    DELETE FROM sender.{table} child USING sender.events e
                    WHERE (child.tenant_id,child.event_id)=(e.tenant_id,e.id)
                      AND e.external_event_id=:event AND e.producer_id='producer'
                """),
                    {"event": event_id},
                )
            await connection.execute(
                text("""
                DELETE FROM sender.events WHERE external_event_id=:event AND producer_id='producer'
            """),
                {"event": event_id},
            )
        await engine.dispose()
        await owner.dispose()


@pytest.mark.asyncio
async def test_ingestion_dependency_outage_no_false_acceptance_and_recovery() -> None:
    from uuid import uuid4

    from sqlalchemy.ext.asyncio import create_async_engine

    from relayledger.credentials import resolve_secret
    from relayledger.signing import sign
    from tools.producer import booking_bytes

    profile = Profile("test")
    good = make_engine(profile, "api")
    owner = make_engine(profile, "migrator")
    unavailable = create_async_engine(
        profile.url("api").set(database="rl_missing_fixture"), connect_args={"connect_timeout": 2}
    )
    event_id = f"dboutage-{uuid4().hex}"
    body = booking_bytes(event_id)
    key = "test-a-ingest"
    secret = resolve_secret(profile, key)
    path = "/api/v1/events"

    def headers() -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            **sign(secret, "ingest", "POST", path, key, body),
        }

    try:
        app = create_app(Settings(profile="test"), unavailable)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            response = await client.post(path, headers=headers(), content=body)
            assert response.status_code == 503 and response.json()["retryable"]
        async with owner.connect() as db:
            count = (
                await db.execute(
                    text("SELECT count(*) FROM sender.events WHERE external_event_id=:event"),
                    {"event": event_id},
                )
            ).scalar_one()
            assert count == 0
        recovered = create_app(Settings(profile="test"), good)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=recovered), base_url="http://127.0.0.1"
        ) as client:
            response = await client.post(path, headers=headers(), content=body)
            assert response.status_code == 202
            assert response.json()["jobs_created"] == 1
    finally:
        async with owner.begin() as db:
            for table in ("transitions", "jobs"):
                await db.execute(
                    text(f"""
                    DELETE FROM sender.{table} child USING sender.events e
                    WHERE (child.tenant_id,child.event_id)=(e.tenant_id,e.id) AND e.external_event_id=:event
                """),
                    {"event": event_id},
                )
            await db.execute(
                text("DELETE FROM sender.events WHERE external_event_id=:event"),
                {"event": event_id},
            )
        await good.dispose()
        await unavailable.dispose()
        await owner.dispose()
