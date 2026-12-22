"""Deliberately naive isolated receiver. Every authenticated delivery commits one effect."""

from __future__ import annotations

import time
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from receiver.auth import (
    DELIVERY_PATH,
    authenticate_delivery,
    load_delivery_credential,
    reserve_delivery_nonce,
)
from relayledger.database import make_engine
from relayledger.limits import AnonymousLimits
from relayledger.service import service_app
from relayledger.settings import Settings
from relayledger.signing import digest, headers_from, invalid_signature, parse_event, read_body
from relayledger.wire import Receipt


def create_naive_receiver(settings: Settings, engine: AsyncEngine | None = None) -> FastAPI:
    if settings.profile != "baseline" or not settings.lab_enabled:
        raise ValueError("Naive receiver is available only in the explicit baseline fixture")
    db = engine if engine is not None else make_engine(settings.database, "sink")
    app = service_app("Evaluation naive receiver", settings, db)
    limits = AnonymousLimits()

    @app.post(DELIVERY_PATH, response_model=Receipt, status_code=200)
    async def naive_receive(request: Request) -> Response:
        limits.admit()
        headers = headers_from(request, path=DELIVERY_PATH, now=int(time.time()))
        body = await read_body(request)
        async with db.begin() as connection:
            credential = await authenticate_delivery(connection, settings, headers, body)
        event = parse_event(body)
        receipt = Receipt(
            receipt_id=uuid4(),
            reservation_id=uuid4(),
            event_id=event.event_id,
            booking_ref=event.data.booking_ref,
            payload_sha256=digest(body),
        )
        response = receipt.model_dump_json().encode()
        async with db.begin() as connection:
            if await load_delivery_credential(connection, headers.key_id) != credential:
                raise invalid_signature()
            await reserve_delivery_nonce(connection, credential, headers, body)
            await connection.execute(
                text("""
                INSERT INTO evaluation_naive.effects
                    (receipt_id,reservation_id,tenant_id,producer_id,consumer_id,external_event_id,booking_ref,digest,response_bytes)
                VALUES (:receipt,:reservation,:tenant,:producer,:consumer,:event,:booking,:digest,:response)
            """),
                {
                    "receipt": receipt.receipt_id,
                    "reservation": receipt.reservation_id,
                    "tenant": credential.tenant_id,
                    "producer": credential.producer_id,
                    "consumer": credential.consumer_id,
                    "event": event.event_id,
                    "booking": event.data.booking_ref,
                    "digest": receipt.payload_sha256,
                    "response": response,
                },
            )
        return Response(content=response, media_type="application/json")

    return app
