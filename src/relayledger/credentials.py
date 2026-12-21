"""Scoped credential lookup, secret resolution and nonce reservations."""

from __future__ import annotations

import json
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from relayledger.profiles import Profile
from relayledger.signing import SignedHeaders, WireError, digest, invalid_signature


@dataclass(frozen=True)
class Credential:
    id: UUID
    tenant_id: UUID
    producer_id: str
    key_id: str
    secret_ref: str


async def load_credential(connection: AsyncConnection, key_id: str) -> Credential:
    result = await connection.execute(
        text("SELECT * FROM sender.lookup_credential(:key_id)"), {"key_id": key_id}
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise invalid_signature()
    return Credential(
        row["id"], row["tenant_id"], row["producer_id"], row["key_id"], row["secret_ref"]
    )


def resolve_secret(
    profile: Profile, reference: str, *, direction: Literal["ingest", "deliver"] = "ingest"
) -> bytes:
    if re.fullmatch(r"[A-Za-z0-9_-]{1,100}", reference) is None:
        raise invalid_signature()
    individual = (
        profile.credential_path.parent / f"{profile.name}-secrets" / direction / f"{reference}.key"
    )
    if individual.is_file():
        try:
            value = bytes.fromhex(individual.read_text(encoding="ascii"))
            if len(value) < 32:
                raise ValueError("Short secret")
            return value
        except (OSError, ValueError) as exc:
            raise WireError("credential_unavailable", 503, "Credential unavailable") from exc
    path = profile.credential_path.with_suffix(f".{direction}.json")
    try:
        secrets = json.loads(path.read_text(encoding="utf-8"))
        value = bytes.fromhex(secrets[reference])
        if len(value) < 32:
            raise ValueError("Short secret")
        return value
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise WireError("credential_unavailable", 503, "Credential unavailable") from exc


async def set_tenant(connection: AsyncConnection, tenant_id: UUID) -> None:
    await connection.execute(
        text("SELECT set_config('rl.tenant_id', :tenant_id, true)"), {"tenant_id": str(tenant_id)}
    )


async def reserve_nonce(
    connection: AsyncConnection, credential: Credential, headers: SignedHeaders, body: bytes
) -> None:
    await set_tenant(connection, credential.tenant_id)
    result = await connection.execute(
        text("""
            INSERT INTO sender.signed_requests
                (tenant_id, credential_id, nonce, signed_at, digest, expires_at)
            VALUES (:tenant, :credential, :nonce, :signed_at, :digest, :expires_at)
            ON CONFLICT (credential_id,nonce) DO NOTHING RETURNING nonce
        """),
        {
            "tenant": credential.tenant_id,
            "credential": credential.id,
            "nonce": headers.nonce,
            "signed_at": datetime.fromtimestamp(headers.timestamp, UTC),
            "digest": digest(body),
            "expires_at": datetime.fromtimestamp(headers.expires_at, UTC),
        },
    )
    if result.scalar_one_or_none() is None:
        raise WireError("nonce_reused", 401, "Signed request already used")


def provision_ingest_secret(profile: Profile, reference: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_-]{1,100}", reference) is None:
        raise ValueError("Invalid secret reference")
    directory = profile.credential_path.parent / f"{profile.name}-secrets" / "ingest"
    directory.mkdir(parents=True, exist_ok=True)
    value = secrets.token_hex(32)
    with (directory / f"{reference}.key").open("x", encoding="ascii") as file:
        file.write(value)
    return value
