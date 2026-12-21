"""Receiver HTTP app, using only the independent receiver login."""

import time

from fastapi import FastAPI, Request, Response
from sqlalchemy.ext.asyncio import AsyncEngine

from receiver.auth import DELIVERY_PATH, authenticate_delivery
from receiver.booking import commit_booking
from relayledger.database import make_engine
from relayledger.limits import AnonymousLimits
from relayledger.service import service_app
from relayledger.settings import Settings
from relayledger.signing import headers_from, parse_event, read_body
from relayledger.wire import Receipt


def create_receiver(settings: Settings, engine: AsyncEngine | None = None) -> FastAPI:
    db = engine if engine is not None else make_engine(settings.database, "sink")
    app = service_app("RelayLedger receiver", settings, db)
    limits = AnonymousLimits()

    @app.post(DELIVERY_PATH, response_model=Receipt, status_code=200)
    async def receive_booking(request: Request) -> Response:
        limits.admit()
        headers = headers_from(request, path=DELIVERY_PATH, now=int(time.time()))
        body = await read_body(request)
        async with db.begin() as connection:
            credential = await authenticate_delivery(connection, settings, headers, body)
        event = parse_event(body)
        result = await commit_booking(db, credential, headers, body, event)
        return Response(content=result, media_type="application/json")

    return app
