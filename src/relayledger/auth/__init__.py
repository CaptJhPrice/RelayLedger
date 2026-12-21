"""Local opaque-cookie session authentication and authorization boundaries."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from relayledger.credentials import set_tenant
from relayledger.settings import Settings
from relayledger.signing import WireError

SESSION_COOKIE = "rl_session"
CSRF_COOKIE = "rl_csrf"
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}\Z")
HASHER = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
DUMMY_HASH = HASHER.hash(secrets.token_urlsafe(32))
ROLES = {"viewer": 0, "operator": 1, "admin": 2}


@dataclass(frozen=True)
class Actor:
    principal_id: UUID
    login: str
    platform_admin: bool
    token_hash: str
    csrf_hash: str


def token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def validate_origin(request: Request, settings: Settings) -> None:
    allowed = {
        f"http://{host}:{port}"
        for host in ("127.0.0.1", "localhost")
        for port in (settings.api_port, settings.web_port)
    }
    origins = request.headers.getlist("origin")
    if len(origins) != 1 or origins[0] not in allowed:
        raise WireError("origin_denied", 403, "Origin is not allowed")


def check_csrf(request: Request, actor: Actor, settings: Settings) -> None:
    validate_origin(request, settings)
    values = request.headers.getlist("x-rl-csrf")
    if len(values) != 1 or not TOKEN_PATTERN.fullmatch(values[0]):
        raise WireError("csrf_denied", 403, "Invalid CSRF token")
    if not hmac.compare_digest(token_hash(values[0]), actor.csrf_hash):
        raise WireError("csrf_denied", 403, "Invalid CSRF token")


def unauthorized() -> WireError:
    return WireError("authentication_required", 401, "Authentication required")


async def login(engine: AsyncEngine, login_name: str, password: str) -> tuple[Actor, str, str]:
    normalized = login_name.lower().strip()
    async with engine.connect() as connection:
        result = await connection.execute(
            text("""
            SELECT id,login,password_hash,platform_admin,state FROM sender.principals WHERE login=:login
        """),
            {"login": normalized},
        )
        principal = result.mappings().one_or_none()
    hashed = principal["password_hash"] if principal else DUMMY_HASH
    valid: bool
    try:
        valid = await asyncio.to_thread(HASHER.verify, hashed, password)
    except (VerificationError, InvalidHashError):
        valid = False
    if not valid or principal is None or principal["state"] != "active":
        raise WireError("invalid_login", 401, "Invalid credentials")
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    actor = Actor(
        principal["id"],
        principal["login"],
        principal["platform_admin"],
        token_hash(token),
        token_hash(csrf),
    )
    async with engine.begin() as connection:
        result = await connection.execute(
            text("""
            INSERT INTO sender.sessions (token_hash,csrf_hash,principal_id,expires_at)
            SELECT :token,:csrf,p.id,clock_timestamp()+interval '8 hours'
            FROM sender.principals p WHERE p.id=:principal AND p.state='active' AND p.password_hash=:password_hash
            RETURNING token_hash
        """),
            {
                "token": actor.token_hash,
                "csrf": actor.csrf_hash,
                "principal": actor.principal_id,
                "password_hash": hashed,
            },
        )
        if result.scalar_one_or_none() is None:
            raise unauthorized()
    return actor, token, csrf


async def authenticate_session(connection: AsyncConnection, request: Request) -> Actor:
    token = request.cookies.get(SESSION_COOKIE, "")
    if not TOKEN_PATTERN.fullmatch(token):
        raise unauthorized()
    result = await connection.execute(
        text("""
        UPDATE sender.sessions s SET last_seen_at=clock_timestamp()
        FROM sender.principals p
        WHERE s.token_hash=:token AND p.id=s.principal_id AND p.state='active'
          AND s.revoked_at IS NULL AND s.expires_at>clock_timestamp()
          AND s.last_seen_at>clock_timestamp()-interval '30 minutes'
        RETURNING s.principal_id,p.login,p.platform_admin,s.token_hash,s.csrf_hash
    """),
        {"token": token_hash(token)},
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise unauthorized()
    return Actor(
        row["principal_id"],
        row["login"],
        row["platform_admin"],
        row["token_hash"],
        row["csrf_hash"],
    )


async def recheck_actor(connection: AsyncConnection, actor: Actor) -> None:
    valid = await connection.execute(
        text("""
        SELECT 1 FROM sender.sessions s JOIN sender.principals p ON p.id=s.principal_id
          WHERE s.token_hash=:token AND s.principal_id=:principal AND p.state='active'
          AND p.platform_admin=:platform
          AND revoked_at IS NULL AND expires_at>clock_timestamp()
          AND last_seen_at>clock_timestamp()-interval '30 minutes'
    """),
        {
            "token": actor.token_hash,
            "principal": actor.principal_id,
            "platform": actor.platform_admin,
        },
    )
    if valid.scalar_one_or_none() is None:
        raise unauthorized()


async def require_tenant_role(
    connection: AsyncConnection, actor: Actor, tenant_id: UUID, minimum: str
) -> str:
    await recheck_actor(connection, actor)
    await set_tenant(connection, tenant_id)
    result = await connection.execute(
        text("""
        SELECT m.role FROM sender.memberships m JOIN sender.tenants t ON t.id=m.tenant_id
        WHERE m.tenant_id=:tenant AND m.principal_id=:principal
          AND m.state='active' AND t.state='active'
    """),
        {"tenant": tenant_id, "principal": actor.principal_id},
    )
    role = result.scalar_one_or_none()
    if role is None:
        raise WireError("not_found", 404, "Tenant not found")
    if ROLES[role] < ROLES[minimum]:
        raise WireError("forbidden", 403, "Insufficient role")
    return str(role)


async def lock_admin(connection: AsyncConnection, actor: Actor, tenant_id: UUID) -> None:
    await require_tenant_role(connection, actor, tenant_id, "admin")
    result = await connection.execute(
        text("SELECT sender.lock_ingest_tenant(:tenant)"), {"tenant": tenant_id}
    )
    if result.scalar_one_or_none() is None:
        raise WireError("not_found", 404, "Tenant not found")
    await require_tenant_role(connection, actor, tenant_id, "admin")


async def audit(
    connection: AsyncConnection,
    actor: Actor,
    tenant_id: UUID,
    action: str,
    target_id: UUID,
    reason: str,
    request_id: UUID,
) -> None:
    await connection.execute(
        text("""
        INSERT INTO sender.audit(tenant_id,actor_id,action,target_id,reason,request_id)
        VALUES (:tenant,:actor,:action,:target,:reason,:request)
    """),
        {
            "tenant": tenant_id,
            "actor": actor.principal_id,
            "action": action,
            "target": target_id,
            "reason": reason,
            "request": request_id,
        },
    )


async def request_actor(
    engine: AsyncEngine, request: Request, settings: Settings, *, mutation: bool = False
) -> Actor:
    async with engine.begin() as connection:
        actor = await authenticate_session(connection, request)
    if mutation:
        check_csrf(request, actor, settings)
    return actor
