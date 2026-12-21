"""Console session, tenant membership and producer key HTTP controls."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from relayledger.auth import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    TOKEN_PATTERN,
    Actor,
    audit,
    authenticate_session,
    check_csrf,
    lock_admin,
    login,
    require_tenant_role,
    token_hash,
    validate_origin,
)
from relayledger.credentials import provision_ingest_secret
from relayledger.limits import AnonymousLimits
from relayledger.settings import Settings
from relayledger.signing import WireError
from relayledger.wire import Identifier

Role = Literal["viewer", "operator", "admin"]


class LoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class Membership(BaseModel):
    tenant_id: UUID
    slug: str
    role: Role


class Me(BaseModel):
    principal_id: UUID
    login: str
    platform_admin: bool
    memberships: list[Membership]


class MemberBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login: str = Field(min_length=1, max_length=64)
    role: Role


class MemberChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role | None = None
    state: Literal["active", "disabled"] | None = None

    @model_validator(mode="after")
    def require_change(self) -> MemberChange:
        if self.role is None and self.state is None:
            raise ValueError("Expected membership change")
        return self


class MemberInfo(BaseModel):
    id: UUID
    principal_id: UUID
    login: str
    role: Role
    state: str


class KeyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    producer_id: Identifier
    valid_days: int = Field(default=30, ge=1, le=90)


class KeyInfo(BaseModel):
    id: UUID
    key_id: str
    producer_id: str
    key_version: int
    valid_from: datetime
    valid_until: datetime
    revoked_at: datetime | None


class NewKey(KeyInfo):
    secret_hex: str


async def member_snapshot(connection: AsyncConnection, tenant: UUID, member: UUID) -> MemberInfo:
    result = await connection.execute(
        text("""
        SELECT m.id,m.principal_id,p.login,m.role,m.state
        FROM sender.memberships m JOIN sender.principals p ON p.id=m.principal_id
        WHERE m.tenant_id=:tenant AND m.id=:member
    """),
        {"tenant": tenant, "member": member},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise WireError("not_found", 404, "Member not found")
    return MemberInfo.model_validate(dict(row))


def console_routes(settings: Settings, engine: AsyncEngine) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    login_limit = AnonymousLimits(30, 60)

    async def actor_for(request: Request, *, mutation: bool = False) -> Actor:
        async with engine.begin() as connection:
            actor = await authenticate_session(connection, request)
        if mutation:
            check_csrf(request, actor, settings)
        return actor

    async def me_view(actor: Actor) -> Me:
        async with engine.connect() as connection:
            result = await connection.execute(
                text("SELECT * FROM sender.visible_memberships(:principal)"),
                {"principal": actor.principal_id},
            )
            memberships = [Membership.model_validate(dict(row)) for row in result.mappings()]
        return Me(
            principal_id=actor.principal_id,
            login=actor.login,
            platform_admin=actor.platform_admin,
            memberships=memberships,
        )

    @router.post("/auth/login", response_model=Me)
    async def sign_in(body: LoginBody, request: Request, response: Response) -> Me:
        login_limit.admit()
        validate_origin(request, settings)
        actor, token, csrf = await login(engine, body.login, body.password)
        previous = request.cookies.get(SESSION_COOKIE, "")
        if TOKEN_PATTERN.fullmatch(previous):
            async with engine.begin() as connection:
                await connection.execute(
                    text("""
                    UPDATE sender.sessions SET revoked_at=clock_timestamp()
                    WHERE token_hash=:previous AND principal_id=:principal
                """),
                    {"previous": token_hash(previous), "principal": actor.principal_id},
                )
        response.set_cookie(
            SESSION_COOKIE,
            token,
            httponly=True,
            samesite="strict",
            secure=False,
            path="/api/v1",
            max_age=28800,
        )
        response.set_cookie(
            CSRF_COOKIE,
            csrf,
            httponly=False,
            samesite="strict",
            secure=False,
            path="/",
            max_age=28800,
        )
        return await me_view(actor)

    @router.post("/auth/logout", status_code=204)
    async def sign_out(request: Request, response: Response) -> None:
        actor = await actor_for(request, mutation=True)
        async with engine.begin() as connection:
            await connection.execute(
                text("""
                UPDATE sender.sessions SET revoked_at=clock_timestamp() WHERE token_hash=:token
            """),
                {"token": actor.token_hash},
            )
        response.delete_cookie(SESSION_COOKIE, path="/api/v1")
        response.delete_cookie(CSRF_COOKIE, path="/")

    @router.get("/me", response_model=Me)
    async def me(request: Request) -> Me:
        return await me_view(await actor_for(request))

    @router.get("/tenants", response_model=list[Membership])
    async def visible_tenants(request: Request) -> list[Membership]:
        return (await me_view(await actor_for(request))).memberships

    @router.get("/tenants/{tenant_id}/members", response_model=list[MemberInfo])
    async def members(tenant_id: UUID, request: Request) -> list[MemberInfo]:
        actor = await actor_for(request)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "admin")
            result = await connection.execute(
                text("""
                SELECT m.id,m.principal_id,p.login,m.role,m.state
                FROM sender.memberships m JOIN sender.principals p ON p.id=m.principal_id
                WHERE m.tenant_id=:tenant ORDER BY p.login LIMIT 100
            """),
                {"tenant": tenant_id},
            )
            return [MemberInfo.model_validate(dict(row)) for row in result.mappings()]

    @router.post("/tenants/{tenant_id}/members", response_model=MemberInfo, status_code=201)
    async def add_member(tenant_id: UUID, body: MemberBody, request: Request) -> MemberInfo:
        actor = await actor_for(request, mutation=True)
        async with engine.begin() as connection:
            await lock_admin(connection, actor, tenant_id)
            result = await connection.execute(
                text("""
                INSERT INTO sender.memberships(tenant_id,principal_id,role)
                SELECT :tenant,p.id,:role FROM sender.principals p WHERE p.login=:login AND p.state='active'
                ON CONFLICT (tenant_id,principal_id) DO NOTHING RETURNING id
            """),
                {"tenant": tenant_id, "role": body.role, "login": body.login.lower().strip()},
            )
            member = result.scalar_one_or_none()
            if member is None:
                raise WireError("member_conflict", 409, "Member unavailable or already assigned")
            await audit(
                connection,
                actor,
                tenant_id,
                "member_added",
                member,
                "local assignment",
                request.state.request_id,
            )
            snapshot = await member_snapshot(connection, tenant_id, member)
            await connection.execute(
                text("""
                UPDATE sender.sessions SET revoked_at=clock_timestamp()
                WHERE principal_id=:principal AND revoked_at IS NULL
            """),
                {"principal": snapshot.principal_id},
            )
            return snapshot

    @router.patch("/tenants/{tenant_id}/members/{member_id}", response_model=MemberInfo)
    async def change_member(
        tenant_id: UUID, member_id: UUID, body: MemberChange, request: Request
    ) -> MemberInfo:
        actor = await actor_for(request, mutation=True)
        async with engine.begin() as connection:
            await lock_admin(connection, actor, tenant_id)
            member = await member_snapshot(connection, tenant_id, member_id)
            role, state = body.role or member.role, body.state or member.state
            if (
                member.role == "admin"
                and member.state == "active"
                and (role != "admin" or state != "active")
            ):
                count = (
                    await connection.execute(
                        text("""
                    SELECT count(*) FROM sender.memberships
                    WHERE tenant_id=:tenant AND role='admin' AND state='active'
                """),
                        {"tenant": tenant_id},
                    )
                ).scalar_one()
                if count <= 1:
                    raise WireError("last_admin", 409, "Tenant requires an active administrator")
            if role != member.role or state != member.state:
                await connection.execute(
                    text("""
                    UPDATE sender.memberships SET role=:role,state=:state
                    WHERE tenant_id=:tenant AND id=:member
                """),
                    {"role": role, "state": state, "tenant": tenant_id, "member": member_id},
                )
                await connection.execute(
                    text("""
                    UPDATE sender.sessions SET revoked_at=clock_timestamp()
                    WHERE principal_id=:principal AND revoked_at IS NULL
                """),
                    {"principal": member.principal_id},
                )
                await audit(
                    connection,
                    actor,
                    tenant_id,
                    "member_changed",
                    member_id,
                    "role or state changed",
                    request.state.request_id,
                )
            return await member_snapshot(connection, tenant_id, member_id)

    async def new_key(
        connection: AsyncConnection, tenant_id: UUID, producer: str, days: int
    ) -> NewKey:
        version = (
            await connection.execute(
                text("""
            SELECT coalesce(max(key_version),0)+1 FROM sender.credentials
            WHERE tenant_id=:tenant AND producer_id=:producer
        """),
                {"tenant": tenant_id, "producer": producer},
            )
        ).scalar_one()
        key_id = "k-" + uuid4().hex
        secret = provision_ingest_secret(settings.database, key_id)
        result = await connection.execute(
            text("""
            INSERT INTO sender.credentials
                (tenant_id,key_id,producer_id,key_version,secret_ref,valid_until)
            VALUES (:tenant,:key,:producer,:version,:key,clock_timestamp()+(:days*interval '1 day'))
            RETURNING id,key_id,producer_id,key_version,valid_from,valid_until,revoked_at
        """),
            {
                "tenant": tenant_id,
                "key": key_id,
                "producer": producer,
                "version": version,
                "days": days,
            },
        )
        return NewKey(**dict(result.mappings().one()), secret_hex=secret)

    @router.get("/tenants/{tenant_id}/keys", response_model=list[KeyInfo])
    async def keys(tenant_id: UUID, request: Request) -> list[KeyInfo]:
        actor = await actor_for(request)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "admin")
            result = await connection.execute(
                text("""
                SELECT id,key_id,producer_id,key_version,valid_from,valid_until,revoked_at
                FROM sender.credentials WHERE tenant_id=:tenant ORDER BY key_version DESC,id LIMIT 100
            """),
                {"tenant": tenant_id},
            )
            return [KeyInfo.model_validate(dict(row)) for row in result.mappings()]

    @router.post("/tenants/{tenant_id}/keys", response_model=NewKey, status_code=201)
    async def create_key(tenant_id: UUID, body: KeyBody, request: Request) -> NewKey:
        actor = await actor_for(request, mutation=True)
        async with engine.begin() as connection:
            await lock_admin(connection, actor, tenant_id)
            result = await new_key(connection, tenant_id, body.producer_id, body.valid_days)
            await audit(
                connection,
                actor,
                tenant_id,
                "key_created",
                result.id,
                "producer key provisioned",
                request.state.request_id,
            )
            return result

    @router.post(
        "/tenants/{tenant_id}/keys/{key_id}/rotate", response_model=NewKey, status_code=201
    )
    async def rotate_key(tenant_id: UUID, key_id: UUID, request: Request) -> NewKey:
        actor = await actor_for(request, mutation=True)
        async with engine.begin() as connection:
            await lock_admin(connection, actor, tenant_id)
            active = await connection.execute(
                text("""
                UPDATE sender.credentials c SET valid_until=least(c.valid_until,clock_timestamp()+interval '5 minutes')
                WHERE c.tenant_id=:tenant AND c.id=:key AND c.revoked_at IS NULL
                  AND c.valid_from<=clock_timestamp() AND c.valid_until>clock_timestamp()
                  AND c.key_version=(SELECT max(v.key_version) FROM sender.credentials v
                    WHERE v.tenant_id=c.tenant_id AND v.producer_id=c.producer_id)
                RETURNING c.producer_id
            """),
                {"tenant": tenant_id, "key": key_id},
            )
            producer = active.scalar_one_or_none()
            if producer is None:
                raise WireError("not_found", 404, "Active key not found")
            result = await new_key(connection, tenant_id, producer, 30)
            await audit(
                connection,
                actor,
                tenant_id,
                "key_rotated",
                key_id,
                "five-minute maximum overlap",
                request.state.request_id,
            )
            return result

    @router.post("/tenants/{tenant_id}/keys/{key_id}/revoke", response_model=KeyInfo)
    async def revoke_key(tenant_id: UUID, key_id: UUID, request: Request) -> KeyInfo:
        actor = await actor_for(request, mutation=True)
        async with engine.begin() as connection:
            await lock_admin(connection, actor, tenant_id)
            result = await connection.execute(
                text("""
                UPDATE sender.credentials SET revoked_at=coalesce(revoked_at,clock_timestamp())
                WHERE tenant_id=:tenant AND id=:key
                RETURNING id,key_id,producer_id,key_version,valid_from,valid_until,revoked_at
            """),
                {"tenant": tenant_id, "key": key_id},
            )
            row = result.mappings().one_or_none()
            if row is None:
                raise WireError("not_found", 404, "Key not found")
            await audit(
                connection,
                actor,
                tenant_id,
                "key_revoked",
                key_id,
                "producer key revoked",
                request.state.request_id,
            )
            return KeyInfo.model_validate(dict(row))

    return router
