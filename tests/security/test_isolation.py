import json
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from relayledger.app import create_app
from relayledger.credentials import resolve_secret
from relayledger.database import make_engine
from relayledger.policies import safe_csv_cell
from relayledger.profiles import Profile
from relayledger.settings import Settings
from relayledger.signing import sign
from tools.producer import booking_bytes

ORIGIN = {"Origin": "http://127.0.0.1:8000"}


async def login(client: httpx.AsyncClient, name: str) -> dict:
    material = json.loads(Profile("test").credential_path.with_suffix(".console.json").read_text())
    response = await client.post(
        "/api/v1/auth/login", headers=ORIGIN, json={"login": name, "password": material[name]}
    )
    assert response.status_code == 200
    return response.json()


def mutation(client: httpx.AsyncClient) -> dict[str, str]:
    return {**ORIGIN, "X-RL-CSRF": client.cookies.get("rl_csrf")}


async def send(client: httpx.AsyncClient, event_id: str, tenant: str) -> httpx.Response:
    body = booking_bytes(event_id)
    key = f"test-{tenant}-ingest"
    secret = resolve_secret(Profile("test"), key)
    path = "/api/v1/events"
    return await client.post(
        path,
        content=body,
        headers={
            "Content-Type": "application/json",
            **sign(secret, "ingest", "POST", path, key, body),
        },
    )


@pytest.mark.asyncio
async def test_scoped_details_list_export_cursor_and_database_context() -> None:
    profile = Profile("test")
    engine = make_engine(profile, "api")
    owner = make_engine(profile, "migrator")
    app = create_app(Settings(profile="test"), engine)
    prefix = f"scope-{uuid4().hex}"
    try:
        async with (
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as a,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as b,
        ):
            me_a = await login(a, "test-a-viewer")
            me_b = await login(b, "test-b-admin")
            a_id = me_a["memberships"][0]["tenant_id"]
            b_id = me_b["memberships"][0]["tenant_id"]
            first = await send(a, prefix, "a")
            second = await send(a, prefix + "-next", "a")
            other = await send(b, prefix, "b")
            assert first.status_code == second.status_code == other.status_code == 202
            a_ref = first.json()["event_ref"]
            b_ref = other.json()["event_ref"]
            assert (
                await a.get(f"/api/v1/events/{a_ref}", params={"tenant_id": a_id})
            ).status_code == 200
            assert (
                await a.get(f"/api/v1/events/{b_ref}", params={"tenant_id": a_id})
            ).status_code == 404
            assert (await a.get("/api/v1/events", params={"tenant_id": b_id})).status_code == 404
            page = (
                await a.get(
                    "/api/v1/events", params={"tenant_id": a_id, "limit": 1, "state": "ready"}
                )
            ).json()
            assert page["items"][0]["event_ref"] == second.json()["event_ref"]
            assert page["next_cursor"]
            next_page = (
                await a.get(
                    "/api/v1/events",
                    params={"tenant_id": a_id, "limit": 1, "cursor": page["next_cursor"]},
                )
            ).json()
            assert next_page["items"][0]["event_ref"] == a_ref
            assert (
                await b.get(
                    "/api/v1/events", params={"tenant_id": b_id, "cursor": page["next_cursor"]}
                )
            ).status_code == 400
            export = await a.get("/api/v1/events/export.csv", params={"tenant_id": a_id})
            assert export.status_code == 200 and a_ref in export.text and b_ref not in export.text
            assert (
                await a.get("/api/v1/events/export.csv", params={"tenant_id": b_id})
            ).status_code == 404
            assert "no-store" in export.headers["cache-control"]
            async with engine.connect() as connection:
                assert (
                    await connection.execute(text("SELECT count(*) FROM sender.events"))
                ).scalar_one() == 0
                await connection.execute(
                    text("SELECT set_config('rl.tenant_id',:tenant,true)"), {"tenant": a_id}
                )
                assert (
                    await connection.execute(
                        text("SELECT count(*) FROM sender.events WHERE id=:event"),
                        {"event": UUID(b_ref)},
                    )
                ).scalar_one() == 0
                await connection.commit()
                assert (
                    await connection.execute(text("SELECT count(*) FROM sender.events"))
                ).scalar_one() == 0
    finally:
        async with owner.begin() as connection:
            for table in ("transitions", "jobs"):
                await connection.execute(
                    text(f"""
                    DELETE FROM sender.{table} c USING sender.events e
                    WHERE (c.tenant_id,c.event_id)=(e.tenant_id,e.id)
                      AND e.external_event_id LIKE :prefix
                """),
                    {"prefix": prefix + "%"},
                )
            await connection.execute(
                text("DELETE FROM sender.events WHERE external_event_id LIKE :prefix"),
                {"prefix": prefix + "%"},
            )
        await engine.dispose()
        await owner.dispose()


@pytest.mark.asyncio
async def test_platform_tenant_create_and_explicit_lifecycle() -> None:
    profile = Profile("test")
    engine = make_engine(profile, "api")
    owner = make_engine(profile, "migrator")
    app = create_app(Settings(profile="test"), engine)
    tenant = None
    try:
        async with (
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as platform,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as admin,
        ):
            await login(platform, "test-platform")
            await login(admin, "test-b-admin")
            body = {
                "slug": f"test-{uuid4().hex}",
                "admin_login": "test-b-admin",
                "backlog_limit": 5,
            }
            denied = await admin.post("/api/v1/tenants", json=body, headers=mutation(admin))
            assert denied.status_code == 403
            created = await platform.post("/api/v1/tenants", json=body, headers=mutation(platform))
            assert created.status_code == 201, created.text
            tenant = created.json()["tenant_id"]
            listed = (await platform.get("/api/v1/tenants")).json()
            assert any(row["tenant_id"] == tenant for row in listed)
            patched = await platform.patch(
                f"/api/v1/tenants/{tenant}", json={"state": "disabled"}, headers=mutation(platform)
            )
            assert patched.status_code == 200 and patched.json()["state"] == "disabled"
            assert not any(
                row["tenant_id"] == tenant
                for row in (await admin.get("/api/v1/me")).json()["memberships"]
            )
            enabled = await platform.patch(
                f"/api/v1/tenants/{tenant}", json={"state": "active"}, headers=mutation(platform)
            )
            assert enabled.status_code == 200
    finally:
        if tenant:
            async with owner.begin() as db:
                for table in ("audit", "memberships", "scheduler", "limits"):
                    await db.execute(
                        text(f"DELETE FROM sender.{table} WHERE tenant_id=:tenant"),
                        {"tenant": UUID(tenant)},
                    )
                await db.execute(
                    text("DELETE FROM sender.tenants WHERE id=:tenant"), {"tenant": UUID(tenant)}
                )
        await engine.dispose()
        await owner.dispose()


@pytest.mark.asyncio
async def test_routes_only_approved_aliases_and_versioned_pause() -> None:
    profile = Profile("test")
    engine = make_engine(profile, "api")
    owner = make_engine(profile, "migrator")
    app = create_app(Settings(profile="test"), engine)
    route = None
    tenant = None
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
        ) as client:
            me = await login(client, "test-a-admin")
            tenant = me["memberships"][0]["tenant_id"]
            path = f"/api/v1/tenants/{tenant}/routes"
            invalid = await client.post(
                path,
                headers=mutation(client),
                json={
                    "producer_id": "producer",
                    "consumer_id": "bookings",
                    "alias": "http://example.invalid",
                    "delivery_key": "test-a-deliver",
                },
            )
            assert invalid.status_code == 422
            route = (await client.get(path)).json()[0]
            pause = await client.patch(
                f"{path}/{route['id']}",
                headers=mutation(client),
                json={"enabled": False, "expected_version": route["version"]},
            )
            assert pause.status_code == 200 and not pause.json()["enabled"]
            stale = await client.patch(
                f"{path}/{route['id']}",
                headers=mutation(client),
                json={"enabled": True, "expected_version": route["version"]},
            )
            assert stale.status_code == 409
            assert (await send(client, f"paused-{uuid4().hex}", "a")).status_code == 409
            resumed = await client.patch(
                f"{path}/{route['id']}",
                headers=mutation(client),
                json={"enabled": True, "expected_version": pause.json()["version"]},
            )
            assert (
                resumed.status_code == 200
                and resumed.json()["destination_id"] == route["destination_id"]
            )
    finally:
        if route and tenant:
            async with owner.begin() as connection:
                await connection.execute(
                    text("""
                    UPDATE sender.subscriptions SET enabled=:enabled,version=:version WHERE tenant_id=:tenant AND id=:route
                """),
                    {
                        "enabled": route["enabled"],
                        "version": route["version"],
                        "tenant": UUID(tenant),
                        "route": UUID(route["id"]),
                    },
                )
        await engine.dispose()
        await owner.dispose()


@pytest.mark.parametrize("value", ["=CMD", "+SUM", "-1", "@A1", "\t=1", "  =2"])
def test_csv_formula_protection(value: str) -> None:
    assert safe_csv_cell(value).startswith("'")
    assert safe_csv_cell("safe-id") == "safe-id"


@pytest.mark.asyncio
async def test_rls_denies_cross_tenant_write_and_offline_docs_headers() -> None:
    profile = Profile("test")
    engine = make_engine(profile, "api")
    owner = make_engine(profile, "migrator")
    app = create_app(Settings(profile="test"), engine)
    try:
        async with owner.connect() as connection:
            rows = (
                (
                    await connection.execute(
                        text(
                            "SELECT id FROM sender.tenants WHERE slug IN ('synthetic-a','synthetic-b') ORDER BY slug"
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert len(rows) == 2
        async with engine.begin() as connection:
            await connection.execute(
                text("SELECT set_config('rl.tenant_id',:tenant,true)"), {"tenant": str(rows[0])}
            )
            with pytest.raises(SQLAlchemyError):
                await connection.execute(
                    text("""
                    INSERT INTO sender.events(tenant_id,producer_id,external_event_id,type,schema_version,raw_body,sha256,summary,correlation_id)
                    VALUES (:tenant,'probe','probe','booking.created',1,:body,:sha,'{}',:request)
                """),
                    {"tenant": rows[1], "body": b"{}", "sha": "0" * 64, "request": uuid4()},
                )
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
        ) as client:
            docs = await client.get("/docs")
            assert docs.status_code == 200 and "openapi.json" in docs.text
            assert "https://" not in docs.text
            assert "object-src 'none'" in docs.headers["content-security-policy"]
            assert (
                await client.get("/health/live", headers={"Host": "example.invalid"})
            ).status_code == 400
    finally:
        await engine.dispose()
        await owner.dispose()


@pytest.mark.asyncio
async def test_revoked_membership_cannot_reuse_cached_event() -> None:
    profile = Profile("test")
    engine = make_engine(profile, "api")
    owner = make_engine(profile, "migrator")
    app = create_app(Settings(profile="test"), engine)
    event_id = f"cached-{uuid4().hex}"
    member_id = None
    try:
        async with (
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as admin,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as viewer,
        ):
            me = await login(admin, "test-a-admin")
            await login(viewer, "test-a-viewer")
            tenant = me["memberships"][0]["tenant_id"]
            accepted = await send(admin, event_id, "a")
            assert accepted.status_code == 202
            path = f"/api/v1/events/{accepted.json()['event_ref']}"
            params = {"tenant_id": tenant}
            cached = await viewer.get(path, params=params)
            assert cached.status_code == 200 and cached.json()["event_id"] == event_id
            assert cached.headers["cache-control"] == "no-store"
            base = f"/api/v1/tenants/{tenant}/members"
            members = (await admin.get(base)).json()
            member_id = next(row["id"] for row in members if row["login"] == "test-a-viewer")
            revoked = await admin.patch(
                f"{base}/{member_id}", headers=mutation(admin), json={"state": "disabled"}
            )
            assert revoked.status_code == 200
            assert (await viewer.get(path, params=params)).status_code == 401
            login_result = await login(viewer, "test-a-viewer")
            assert login_result["memberships"] == []
            assert (await viewer.get(path, params=params)).status_code == 404
            assert (
                await admin.patch(
                    f"{base}/{member_id}", headers=mutation(admin), json={"state": "active"}
                )
            ).status_code == 200
    finally:
        async with owner.begin() as connection:
            if member_id is not None:
                await connection.execute(
                    text("UPDATE sender.memberships SET state='active' WHERE id=:id"),
                    {"id": UUID(member_id)},
                )
            for table in ("transitions", "jobs"):
                await connection.execute(
                    text(f"""
                    DELETE FROM sender.{table} child USING sender.events e
                    WHERE (child.tenant_id,child.event_id)=(e.tenant_id,e.id) AND e.external_event_id=:event
                """),
                    {"event": event_id},
                )
            await connection.execute(
                text("DELETE FROM sender.events WHERE external_event_id=:event"),
                {"event": event_id},
            )
        await engine.dispose()
        await owner.dispose()
