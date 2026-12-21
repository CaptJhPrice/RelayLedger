"""Receipt and reservation are one local transaction, with exact stored response bytes."""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from receiver.auth import DeliveryCredential, load_delivery_credential, reserve_delivery_nonce
from relayledger.signing import SignedHeaders, WireError, digest, invalid_signature
from relayledger.wire import BookingEvent


class Receipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    receipt_id: UUID
    event_id: str
    booking_ref: str
    payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reservation_id: UUID


async def commit_booking(
    engine: AsyncEngine,
    credential: DeliveryCredential,
    headers: SignedHeaders,
    body: bytes,
    event: BookingEvent,
    *,
    after_receipt_insert: Callable[[], None] | None = None,
) -> bytes:
    body_digest = digest(body)
    response = Receipt(
        receipt_id=uuid4(),
        event_id=event.event_id,
        booking_ref=event.data.booking_ref,
        payload_sha256=body_digest,
        reservation_id=uuid4(),
    )
    response_bytes = response.model_dump_json().encode()
    identity = {
        "tenant": credential.tenant_id,
        "consumer": credential.consumer_id,
        "producer": credential.producer_id,
        "event": event.event_id,
    }
    conflict = False
    async with engine.begin() as connection:
        if await load_delivery_credential(connection, headers.key_id) != credential:
            raise invalid_signature()
        await reserve_delivery_nonce(connection, credential, headers, body)
        inserted = await connection.execute(
            text("""
            INSERT INTO sink.receipts
                (receipt_id,tenant_id,consumer_id,producer_id,external_event_id,
                 digest,booking_ref,response_bytes)
            VALUES (:receipt,:tenant,:consumer,:producer,:event,:digest,:booking,:response)
            ON CONFLICT (tenant_id,consumer_id,producer_id,external_event_id)
                DO NOTHING RETURNING receipt_id
        """),
            {
                **identity,
                "receipt": response.receipt_id,
                "digest": body_digest,
                "booking": event.data.booking_ref,
                "response": response_bytes,
            },
        )
        receipt_id = inserted.scalar_one_or_none()
        duplicate = receipt_id is None
        if duplicate:
            # New statement snapshot, after any competing insert commits.
            previous = await connection.execute(
                text("""
                SELECT receipt_id,digest,response_bytes FROM sink.receipts
                WHERE tenant_id=:tenant AND consumer_id=:consumer AND producer_id=:producer
                  AND external_event_id=:event
            """),
                identity,
            )
            row = previous.mappings().one()
            conflict = row["digest"] != body_digest
            receipt_id = row["receipt_id"]
            response_bytes = row["response_bytes"]
        else:
            if after_receipt_insert is not None:
                after_receipt_insert()
            reserved = await connection.execute(
                text("""
                INSERT INTO sink.reservations
                    (id,tenant_id,consumer_id,booking_ref,receipt_id,check_in,check_out)
                VALUES (:reservation,:tenant,:consumer,:booking,:receipt,:check_in,:check_out)
                ON CONFLICT (tenant_id,consumer_id,booking_ref)
                    DO NOTHING RETURNING id
            """),
                {
                    "reservation": response.reservation_id,
                    "tenant": credential.tenant_id,
                    "consumer": credential.consumer_id,
                    "booking": event.data.booking_ref,
                    "receipt": receipt_id,
                    "check_in": event.data.check_in,
                    "check_out": event.data.check_out,
                },
            )
            if reserved.scalar_one_or_none() is None:
                raise WireError("booking_conflict", 409, "Booking identity already reserved")
        if not conflict:
            await connection.execute(
                text("""
                INSERT INTO sink.observations
                    (tenant_id,receipt_id,credential_id,nonce,duplicate)
                VALUES (:tenant,:receipt,:credential,:nonce,:duplicate)
            """),
                {
                    "tenant": credential.tenant_id,
                    "receipt": receipt_id,
                    "credential": credential.id,
                    "nonce": headers.nonce,
                    "duplicate": duplicate,
                },
            )
    if conflict:
        raise WireError("event_conflict", 409, "Event identity has different bytes")
    return response_bytes
