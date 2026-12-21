import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from receiver.app import create_receiver
from receiver.auth import DELIVERY_PATH, authenticate_delivery
from relayledger.credentials import resolve_secret
from relayledger.database import make_engine
from relayledger.profiles import Profile
from relayledger.settings import Settings
from relayledger.signing import SignedHeaders, WireError, sign

BODY = b'{"example":1}'


@pytest.mark.asyncio
async def test_receiver_credential_mapping_and_schema_permissions() -> None:
    import time

    profile = Profile("test")
    engine = make_engine(profile, "sink")
    sender = make_engine(profile, "api")
    settings = Settings(profile="test")
    stamp = int(time.time())
    nonce = "0123456789abcdef0123456789abcdef"
    key_a, key_b = "test-a-deliver", "test-b-deliver"
    secret_a = resolve_secret(profile, key_a, direction="deliver")
    signature = sign(
        secret_a, "deliver", "POST", DELIVERY_PATH, key_a, BODY, timestamp=stamp, nonce=nonce
    )["X-RL-Signature"]
    headers = SignedHeaders(key_a, stamp, nonce, signature)
    try:
        async with engine.begin() as connection:
            credential = await authenticate_delivery(connection, settings, headers, BODY)
            assert credential.consumer_id == "bookings" and credential.producer_id == "producer"
            with pytest.raises(WireError):
                await authenticate_delivery(
                    connection, settings, SignedHeaders(key_b, stamp, nonce, signature), BODY
                )
        async with engine.begin() as connection:
            with pytest.raises(WireError):
                await authenticate_delivery(
                    connection,
                    settings,
                    SignedHeaders("test-a-ingest", stamp, nonce, signature),
                    BODY,
                )
        async with engine.connect() as connection:
            with pytest.raises(SQLAlchemyError):
                await connection.execute(text("SELECT * FROM sender.events"))
        async with sender.connect() as connection:
            with pytest.raises(SQLAlchemyError):
                await connection.execute(text("SELECT * FROM sink.receipts"))
    finally:
        await engine.dispose()
        await sender.dispose()


@pytest.mark.asyncio
async def test_receiver_uses_own_role_and_health() -> None:
    settings = Settings(profile="test")
    engine = make_engine(settings.database, "sink")
    app = create_receiver(settings, engine)
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            assert (await client.get("/health/ready")).status_code == 200
            routes = (await client.get("/openapi.json")).json()["paths"]
            assert "/api/v1/events" not in routes
    finally:
        await engine.dispose()
