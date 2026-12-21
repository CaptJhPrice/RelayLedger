"""Explicit platform tenant and versioned route administration."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from relayledger.auth import (
    Actor,
    audit,
    lock_admin,
    recheck_actor,
    request_actor,
    require_tenant_role,
)
from relayledger.credentials import set_tenant
from relayledger.policies import safe_csv_cell
from relayledger.settings import Settings
from relayledger.signing import WireError
from relayledger.wire import Identifier

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]


class TenantInfo(BaseModel):
    tenant_id: UUID
    slug: str
    state: str
    backlog_limit: int
    role: str | None = None


class TenantBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slug: Slug
    admin_login: str = Field(min_length=1, max_length=64)
    backlog_limit: int = Field(default=10000, ge=1, le=100000)


class TenantPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Literal["active", "disabled"] | None = None
    backlog_limit: int | None = Field(default=None, ge=1, le=100000)

    @model_validator(mode="after")
    def change_required(self) -> TenantPatch:
        if self.state is None and self.backlog_limit is None:
            raise ValueError("Expected tenant change")
        return self


class RouteBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    producer_id: Identifier
    consumer_id: Identifier
    event_type: Literal["booking.created"] = "booking.created"
    alias: Literal["receiver"] = "receiver"
    delivery_key: Identifier


class RoutePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    expected_version: int = Field(ge=1)


class RouteInfo(BaseModel):
    id: UUID
    producer_id: str
    consumer_id: str
    event_type: str
    alias: str
    enabled: bool
    version: int
    destination_id: UUID


class AuditInfo(BaseModel):
    id: int
    actor_id: UUID
    action: str
    target_id: UUID
    reason: str
    request_id: UUID
    recorded_at: datetime


def platform(actor: Actor) -> None:
    if not actor.platform_admin:
        raise WireError("forbidden", 403, "Platform administrator required")


async def tenant_snapshot(connection: AsyncConnection, tenant_id: UUID) -> TenantInfo:
    await set_tenant(connection, tenant_id)
    result = await connection.execute(
        text("""
        SELECT id AS tenant_id,slug,state,backlog_limit FROM sender.tenants WHERE id=:tenant
    """),
        {"tenant": tenant_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise WireError("not_found", 404, "Tenant not found")
    return TenantInfo.model_validate(dict(row))


ROUTE_SELECT = """
    SELECT s.id,s.producer_id,s.consumer_id,s.event_type,d.alias,s.enabled,s.version,s.destination_id
    FROM sender.subscriptions s JOIN sender.destinations d
      ON (s.tenant_id,s.destination_id)=(d.tenant_id,d.id)
"""


async def route_snapshot(connection: AsyncConnection, tenant_id: UUID, route_id: UUID) -> RouteInfo:
    result = await connection.execute(
        text(ROUTE_SELECT + " WHERE s.tenant_id=:tenant AND s.id=:route"),
        {"tenant": tenant_id, "route": route_id},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise WireError("not_found", 404, "Route not found")
    return RouteInfo.model_validate(dict(row))


def admin_routes(settings: Settings, engine: AsyncEngine) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    @router.get("/tenants", response_model=list[TenantInfo])
    async def tenants(request: Request) -> list[TenantInfo]:
        actor = await request_actor(engine, request, settings)
        async with engine.begin() as connection:
            if actor.platform_admin:
                result = await connection.execute(
                    text("SELECT * FROM sender.platform_tenants(:actor)"),
                    {"actor": actor.principal_id},
                )
                return [TenantInfo.model_validate(dict(row)) for row in result.mappings()]
            memberships = await connection.execute(
                text("SELECT * FROM sender.visible_memberships(:actor)"),
                {"actor": actor.principal_id},
            )
            items = []
            for membership in memberships.mappings():
                tenant = await tenant_snapshot(connection, membership["tenant_id"])
                tenant.role = membership["role"]
                items.append(tenant)
            return items

    @router.post("/tenants", response_model=TenantInfo, status_code=201)
    async def create_tenant(request: Request, body: TenantBody) -> TenantInfo:
        actor = await request_actor(engine, request, settings, mutation=True)
        platform(actor)
        tenant_id = uuid4()
        async with engine.begin() as connection:
            await recheck_actor(connection, actor)
            await set_tenant(connection, tenant_id)
            result = await connection.execute(
                text("""
                INSERT INTO sender.tenants(id,slug,backlog_limit) VALUES(:id,:slug,:limit)
                ON CONFLICT(slug) DO NOTHING RETURNING id
            """),
                {"id": tenant_id, "slug": body.slug, "limit": body.backlog_limit},
            )
            if result.scalar_one_or_none() is None:
                raise WireError("tenant_conflict", 409, "Tenant slug already used")
            member = await connection.execute(
                text("""
                INSERT INTO sender.memberships(tenant_id,principal_id,role)
                SELECT :tenant,id,'admin' FROM sender.principals WHERE login=:login AND state='active'
                RETURNING id
            """),
                {"tenant": tenant_id, "login": body.admin_login.lower().strip()},
            )
            if member.scalar_one_or_none() is None:
                raise WireError("admin_unavailable", 409, "Initial administrator unavailable")
            await audit(
                connection,
                actor,
                tenant_id,
                "tenant_created",
                tenant_id,
                "local tenant provisioning",
                request.state.request_id,
            )
            return await tenant_snapshot(connection, tenant_id)

    @router.patch("/tenants/{tenant_id}", response_model=TenantInfo)
    async def update_tenant(tenant_id: UUID, body: TenantPatch, request: Request) -> TenantInfo:
        actor = await request_actor(engine, request, settings, mutation=True)
        platform(actor)
        async with engine.begin() as connection:
            await recheck_actor(connection, actor)
            await set_tenant(connection, tenant_id)
            result = await connection.execute(
                text("""
                UPDATE sender.tenants SET state=coalesce(:state,state),backlog_limit=coalesce(:limit,backlog_limit)
                WHERE id=:tenant RETURNING id
            """),
                {"tenant": tenant_id, "state": body.state, "limit": body.backlog_limit},
            )
            if result.scalar_one_or_none() is None:
                raise WireError("not_found", 404, "Tenant not found")
            await audit(
                connection,
                actor,
                tenant_id,
                "tenant_changed",
                tenant_id,
                "state or limits changed",
                request.state.request_id,
            )
            return await tenant_snapshot(connection, tenant_id)

    @router.get("/tenants/{tenant_id}/routes", response_model=list[RouteInfo])
    async def routes(tenant_id: UUID, request: Request) -> list[RouteInfo]:
        actor = await request_actor(engine, request, settings)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "admin")
            result = await connection.execute(
                text(ROUTE_SELECT + " WHERE s.tenant_id=:tenant ORDER BY s.id LIMIT 100"),
                {"tenant": tenant_id},
            )
            return [RouteInfo.model_validate(dict(row)) for row in result.mappings()]

    @router.post("/tenants/{tenant_id}/routes", response_model=RouteInfo, status_code=201)
    async def create_route(tenant_id: UUID, body: RouteBody, request: Request) -> RouteInfo:
        actor = await request_actor(engine, request, settings, mutation=True)
        params = {
            "tenant": tenant_id,
            "producer": body.producer_id,
            "consumer": body.consumer_id,
            "type": body.event_type,
            "alias": body.alias,
            "key": body.delivery_key,
        }
        async with engine.begin() as connection:
            await lock_admin(connection, actor, tenant_id)
            active = await connection.execute(
                text("""
                SELECT id FROM sender.subscriptions WHERE tenant_id=:tenant AND producer_id=:producer
                  AND consumer_id=:consumer AND event_type=:type AND enabled
            """),
                params,
            )
            if active.scalar_one_or_none() is not None:
                raise WireError("route_conflict", 409, "Active route already exists")
            key = await connection.execute(
                text("""
                SELECT key_id FROM sender.delivery_credentials WHERE tenant_id=:tenant
                  AND producer_id=:producer AND consumer_id=:consumer AND key_id=:key
                  AND revoked_at IS NULL AND valid_from<=clock_timestamp() AND valid_until>clock_timestamp()
            """),
                params,
            )
            if key.scalar_one_or_none() is None:
                raise WireError("invalid_destination", 409, "Approved delivery key unavailable")
            version = (
                await connection.execute(
                    text("""
                SELECT coalesce(max(version),0)+1 FROM sender.destinations
                WHERE tenant_id=:tenant AND consumer_id=:consumer
            """),
                    params,
                )
            ).scalar_one()
            destination = (
                await connection.execute(
                    text("""
                INSERT INTO sender.destinations(tenant_id,consumer_id,alias,version,signing_key_ref)
                VALUES(:tenant,:consumer,:alias,:version,:key) RETURNING id
            """),
                    {**params, "version": version},
                )
            ).scalar_one()
            route = (
                await connection.execute(
                    text("""
                INSERT INTO sender.subscriptions
                    (tenant_id,producer_id,event_type,consumer_id,destination_id,version)
                VALUES(:tenant,:producer,:type,:consumer,:destination,1) RETURNING id
            """),
                    {**params, "destination": destination},
                )
            ).scalar_one()
            await audit(
                connection,
                actor,
                tenant_id,
                "route_created",
                route,
                "approved local route",
                request.state.request_id,
            )
            return await route_snapshot(connection, tenant_id, route)

    @router.patch("/tenants/{tenant_id}/routes/{route_id}", response_model=RouteInfo)
    async def update_route(
        tenant_id: UUID, route_id: UUID, body: RoutePatch, request: Request
    ) -> RouteInfo:
        actor = await request_actor(engine, request, settings, mutation=True)
        async with engine.begin() as connection:
            await lock_admin(connection, actor, tenant_id)
            route = await route_snapshot(connection, tenant_id, route_id)
            if route.version != body.expected_version:
                raise WireError("route_stale", 409, "Route version changed")
            if route.enabled == body.enabled:
                return route
            if body.enabled:
                active = await connection.execute(
                    text("""
                    SELECT id FROM sender.subscriptions WHERE tenant_id=:tenant AND producer_id=:producer
                      AND consumer_id=:consumer AND event_type=:type AND enabled AND id<>:route
                """),
                    {
                        "tenant": tenant_id,
                        "producer": route.producer_id,
                        "consumer": route.consumer_id,
                        "type": route.event_type,
                        "route": route_id,
                    },
                )
                if active.scalar_one_or_none() is not None:
                    raise WireError("route_conflict", 409, "Active route already exists")
            await connection.execute(
                text("""
                UPDATE sender.subscriptions SET enabled=:enabled,version=version+1
                WHERE tenant_id=:tenant AND id=:route AND version=:expected
            """),
                {
                    "enabled": body.enabled,
                    "tenant": tenant_id,
                    "route": route_id,
                    "expected": route.version,
                },
            )
            await audit(
                connection,
                actor,
                tenant_id,
                "route_changed",
                route_id,
                "new acceptance paused or enabled; existing jobs retain destination",
                request.state.request_id,
            )
            return await route_snapshot(connection, tenant_id, route_id)

    async def audit_rows(
        request: Request,
        tenant_id: UUID,
        actor_id: UUID | None,
        target_id: UUID | None,
        reason: str | None,
        date_from: datetime | None,
        date_to: datetime | None,
        before_at: datetime | None,
        before_id: int | None,
        limit: int,
    ) -> list[AuditInfo]:
        actor = await request_actor(engine, request, settings)
        clauses = ["tenant_id=:tenant"]
        params: dict[str, object] = {"tenant": tenant_id, "limit": limit}
        for field, value in (("actor_id", actor_id), ("target_id", target_id)):
            if value is not None:
                clauses.append(f"{field}=:{field}")
                params[field] = value
        if reason:
            clauses.append("strpos(lower(reason),lower(:reason))>0")
            params["reason"] = reason
        for field, instant, operator in (
            ("date_from", date_from, ">="),
            ("date_to", date_to, "<="),
        ):
            if instant:
                if instant.tzinfo is None:
                    raise WireError("invalid_date_range", 400, "Date must include timezone")
                clauses.append(f"recorded_at{operator}:{field}")
                params[field] = instant
        if date_from and date_to and date_from > date_to:
            raise WireError("invalid_date_range", 400, "Invalid date range")
        if (before_at is None) != (before_id is None):
            raise WireError("invalid_cursor", 400, "Expected audit cursor")
        if before_at is not None:
            if before_at.tzinfo is None:
                raise WireError("invalid_cursor", 400, "Invalid audit cursor")
            clauses.append("(recorded_at,id)<(:before_at,:before_id)")
            params.update(before_at=before_at, before_id=before_id)
        async with engine.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "admin")
            result = await connection.execute(
                text(
                    """
                SELECT id,actor_id,action,target_id,reason,request_id,recorded_at FROM sender.audit WHERE
            """
                    + " AND ".join(clauses)
                    + " ORDER BY recorded_at DESC,id DESC LIMIT :limit"
                ),
                params,
            )
            return [AuditInfo.model_validate(dict(row)) for row in result.mappings()]

    @router.get("/audit", response_model=list[AuditInfo])
    async def audit_list(
        request: Request,
        tenant_id: UUID,
        limit: int = Query(25, ge=1, le=100),
        actor_id: UUID | None = None,
        target_id: UUID | None = None,
        reason: str | None = Query(None, max_length=256),
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        before_at: datetime | None = None,
        before_id: int | None = None,
    ) -> list[AuditInfo]:
        return await audit_rows(
            request,
            tenant_id,
            actor_id,
            target_id,
            reason,
            date_from,
            date_to,
            before_at,
            before_id,
            limit,
        )

    @router.get("/audit/export.csv", response_class=Response)
    async def audit_export(
        request: Request,
        tenant_id: UUID,
        actor_id: UUID | None = None,
        target_id: UUID | None = None,
        reason: str | None = Query(None, max_length=256),
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> Response:
        rows = await audit_rows(
            request, tenant_id, actor_id, target_id, reason, date_from, date_to, None, None, 1000
        )
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        columns = ["id", "actor_id", "action", "target_id", "reason", "request_id", "recorded_at"]
        writer.writerow(columns)
        for row in rows:
            values = row.model_dump()
            writer.writerow([safe_csv_cell(str(values[column])) for column in columns])
        return Response(
            buffer.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="relayledger-audit.csv"'},
        )

    return router
