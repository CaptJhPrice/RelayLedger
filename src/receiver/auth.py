"""Delivery key mapping and replay protection in the receiver database role."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from relayledger.credentials import resolve_secret, set_tenant
from relayledger.settings import Settings
from relayledger.signing import SignedHeaders, WireError, digest, invalid_signature, verify

DELIVERY_PATH = "/internal/v1/bookings"


@dataclass(frozen=True)
class DeliveryCredential:
    id: UUID
    tenant_id: UUID
    consumer_id: str
    producer_id: str
    key_id: str
    secret_ref: str


async def load_delivery_credential(connection: AsyncConnection, key_id: str) -> DeliveryCredential:
    result = await connection.execute(
        text("SELECT * FROM sink.lookup_credential(:key_id)"), {"key_id": key_id}
    )
    row = result.mappings().one_or_none()
    if row is None:
        raise invalid_signature()
    return DeliveryCredential(
        row["id"],
        row["tenant_id"],
        row["consumer_id"],
        row["producer_id"],
        row["key_id"],
        row["secret_ref"],
    )


async def authenticate_delivery(
    connection: AsyncConnection, settings: Settings, headers: SignedHeaders, body: bytes
) -> DeliveryCredential:
    marker = await connection.execute(text("SELECT profile FROM rl_meta.profile"))
    if marker.scalars().all() != [settings.profile]:
        raise WireError("unavailable", 503, "Dependency unavailable")
    credential = await load_delivery_credential(connection, headers.key_id)
    secret = resolve_secret(settings.database, credential.secret_ref, direction="deliver")
    verify(secret, headers, "deliver", "POST", DELIVERY_PATH, body)
    return credential


async def reserve_delivery_nonce(
    connection: AsyncConnection, credential: DeliveryCredential, headers: SignedHeaders, body: bytes
) -> None:
    await set_tenant(connection, credential.tenant_id)
    result = await connection.execute(
        text("""
        INSERT INTO sink.signed_requests
            (tenant_id,credential_id,nonce,signed_at,digest,expires_at)
        VALUES (:tenant,:credential,:nonce,:signed_at,:digest,:expires_at)
        ON CONFLICT (credential_id,nonce) DO NOTHING RETURNING nonce
    """),
        {
            "tenant": credential.tenant_id,
            "credential": credential.id,
            "nonce": headers.nonce,
            "digest": digest(body),
            "signed_at": datetime.fromtimestamp(headers.timestamp, UTC),
            "expires_at": datetime.fromtimestamp(headers.expires_at, UTC),
        },
    )
    if result.scalar_one_or_none() is None:
        raise WireError("nonce_reused", 401, "Signed request already used")
