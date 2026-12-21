import json
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import text

from relayledger.app import create_app
from relayledger.auth import CSRF_COOKIE, SESSION_COOKIE
from relayledger.database import make_engine
from relayledger.profiles import Profile
from relayledger.settings import Settings
from relayledger.signing import sign

ORIGIN = {"Origin": "http://127.0.0.1:8000"}


def password(login: str) -> str:
    return json.loads(Profile("test").credential_path.with_suffix(".console.json").read_text())[
        login
    ]


async def login(client: httpx.AsyncClient, name: str) -> dict:
    response = await client.post(
        "/api/v1/auth/login", headers=ORIGIN, json={"login": name, "password": password(name)}
    )
    assert response.status_code == 200
    return response.json()


def mutation(client: httpx.AsyncClient) -> dict[str, str]:
    return {**ORIGIN, "X-RL-CSRF": client.cookies.get(CSRF_COOKIE)}


@pytest.mark.asyncio
async def test_login_session_csrf_logout_and_tenant_roles() -> None:
    profile = Profile("test")
    engine = make_engine(profile, "api")
    app = create_app(Settings(profile="test"), engine)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
        ) as client:
            assert (await client.get("/api/v1/me")).status_code == 401
            missing = await client.post(
                "/api/v1/auth/login", json={"login": "test-a-viewer", "password": "wrong"}
            )
            assert missing.status_code == 403
            failed = await client.post(
                "/api/v1/auth/login",
                headers=ORIGIN,
                json={"login": "test-a-viewer", "password": "wrong"},
            )
            assert failed.status_code == 401
            user = await login(client, "test-a-viewer")
            assert user["memberships"][0]["role"] == "viewer"
            tenant = user["memberships"][0]["tenant_id"]
            assert (await client.get(f"/api/v1/tenants/{tenant}/keys")).status_code == 403
            cookie = client.cookies.get(SESSION_COOKIE)
            assert cookie
            assert (await client.post("/api/v1/auth/logout", headers=ORIGIN)).status_code == 403
            assert (
                await client.post("/api/v1/auth/logout", headers=mutation(client))
            ).status_code == 204
            assert (await client.get("/api/v1/me")).status_code == 401
            client.cookies.set(SESSION_COOKIE, cookie, path="/api/v1")
            assert (await client.get("/api/v1/me")).status_code == 401
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_membership_change_revokes_session_and_last_admin_protected() -> None:
    profile = Profile("test")
    engine = make_engine(profile, "api")
    owner = make_engine(profile, "migrator")
    app = create_app(Settings(profile="test"), engine)
    viewer_id = None
    try:
        async with (
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as admin,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as viewer,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as other,
        ):
            admin_me = await login(admin, "test-a-admin")
            await login(viewer, "test-a-viewer")
            other_me = await login(other, "test-b-admin")
            tenant = admin_me["memberships"][0]["tenant_id"]
            other_tenant = other_me["memberships"][0]["tenant_id"]
            assert (await other.get(f"/api/v1/tenants/{tenant}/members")).status_code == 404
            assert (await admin.get(f"/api/v1/tenants/{other_tenant}/members")).status_code == 404
            base = f"/api/v1/tenants/{tenant}/members"
            members = (await admin.get(base)).json()
            viewer_id = next(row["id"] for row in members if row["login"] == "test-a-viewer")
            admin_id = next(row["id"] for row in members if row["login"] == "test-a-admin")
            response = await admin.patch(
                f"{base}/{admin_id}", json={"role": "viewer"}, headers=mutation(admin)
            )
            assert response.status_code == 409 and response.json()["code"] == "last_admin"
            response = await admin.patch(
                f"{base}/{viewer_id}", json={"role": "operator"}, headers=mutation(admin)
            )
            assert response.status_code == 200
            assert (await viewer.get("/api/v1/me")).status_code == 401
            updated = await login(viewer, "test-a-viewer")
            assert updated["memberships"][0]["role"] == "operator"
            response = await admin.patch(
                f"{base}/{viewer_id}", json={"role": "viewer"}, headers=mutation(admin)
            )
            assert response.status_code == 200
            assert (await viewer.get("/api/v1/me")).status_code == 401
    finally:
        if viewer_id is not None:
            async with owner.begin() as connection:
                await connection.execute(
                    text("UPDATE sender.memberships SET role='viewer' WHERE id=:member"),
                    {"member": UUID(viewer_id)},
                )
        await engine.dispose()
        await owner.dispose()


@pytest.mark.asyncio
async def test_key_rotation_overlap_revoke_and_secret_shown_once() -> None:
    profile = Profile("test")
    engine = make_engine(profile, "api")
    owner = make_engine(profile, "migrator")
    app = create_app(Settings(profile="test"), engine)
    created = []
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
        ) as client:
            identity = await login(client, "test-a-admin")
            tenant = identity["memberships"][0]["tenant_id"]
            path = f"/api/v1/tenants/{tenant}/keys"
            result = await client.post(
                path, json={"producer_id": "producer", "valid_days": 1}, headers=mutation(client)
            )
            assert result.status_code == 201
            first = result.json()
            created.append(first)
            assert len(bytes.fromhex(first["secret_hex"])) == 32
            rotated = await client.post(f"{path}/{first['id']}/rotate", headers=mutation(client))
            assert rotated.status_code == 201
            second = rotated.json()
            created.append(second)
            assert second["key_version"] == first["key_version"] + 1
            listed = (await client.get(path)).json()
            assert all("secret_hex" not in row and "secret_ref" not in row for row in listed)
            status_path = f"/api/v1/events/{uuid4()}/status"

            def headers(key):
                return sign(
                    bytes.fromhex(key["secret_hex"]),
                    "status",
                    "GET",
                    status_path,
                    key["key_id"],
                    b"",
                )

            assert (await client.get(status_path, headers=headers(first))).status_code == 404
            assert (await client.get(status_path, headers=headers(second))).status_code == 404
            revoked = await client.post(f"{path}/{first['id']}/revoke", headers=mutation(client))
            assert revoked.status_code == 200 and revoked.json()["revoked_at"] is not None
            assert (await client.get(status_path, headers=headers(first))).status_code == 401
            assert (await client.get(status_path, headers=headers(second))).status_code == 404
    finally:
        async with owner.begin() as connection:
            for key in created:
                key_id = UUID(key["id"])
                await connection.execute(
                    text("DELETE FROM sender.signed_requests WHERE credential_id=:id"),
                    {"id": key_id},
                )
                await connection.execute(
                    text("DELETE FROM sender.audit WHERE target_id=:id"), {"id": key_id}
                )
                await connection.execute(
                    text("DELETE FROM sender.credentials WHERE id=:id"), {"id": key_id}
                )
                path = (
                    profile.credential_path.parent
                    / f"{profile.name}-secrets"
                    / "ingest"
                    / f"{key['key_id']}.key"
                )
                path.unlink(missing_ok=True)
        await engine.dispose()
        await owner.dispose()
