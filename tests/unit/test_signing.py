import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import text
from starlette.requests import Request

from relayledger.credentials import load_credential, reserve_nonce
from relayledger.database import make_engine
from relayledger.profiles import Profile
from relayledger.signing import (
    MAX_BODY,
    SignedHeaders,
    WireError,
    headers_from,
    parse_event,
    read_body,
    sign,
    verify,
)

PATH = "/api/v1/events"
SECRET = bytes([7]) * 32
NOW = 1730000000
NONCE = "0123456789abcdef0123456789abcdef"
BODY = b'{"x":1}'
EVENT = (
    b'{"event_id":"evt_demo_1","type":"booking.created","schema_version":1,'
    b'"occurred_at":"2026-12-21T08:00:00Z","data":{"booking_ref":"B-1",'
    b'"check_in":"2027-02-01","check_out":"2027-02-03","guest_ref":"fictional-1"}}'
)


def request_for(
    headers: list[tuple[bytes, bytes]], chunks: list[bytes], query: bytes = b""
) -> Request:
    queue = iter(chunks)

    async def receive() -> dict:
        chunk = next(queue, None)
        return {"type": "http.request", "body": chunk or b"", "more_body": chunk is not None}

    return Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "http",
            "path": PATH,
            "raw_path": PATH.encode(),
            "query_string": query,
            "headers": headers,
            "server": ("127.0.0.1", 8000),
        },
        receive,
    )


def raw_headers(stamp: int = NOW) -> list[tuple[bytes, bytes]]:
    return [
        (key.lower().encode(), value.encode())
        for key, value in sign(
            SECRET, "ingest", "POST", PATH, "key-test", BODY, timestamp=stamp, nonce=NONCE
        ).items()
    ]


def test_independent_hmac_vector_and_tamper() -> None:
    headers = headers_from(request_for(raw_headers(), []), path=PATH, now=NOW)
    assert (
        headers.signature == "v1=a4379eea5eeb95ac707f031a259fc7bc27d0adb9b1bd193b3da69a12c2e06614"
    )
    verify(SECRET, headers, "ingest", "POST", PATH, BODY)
    for purpose, body in (("deliver", BODY), ("ingest", b'{"x":2}')):
        with pytest.raises(WireError) as exc:
            verify(SECRET, headers, purpose, "POST", PATH, body)
        assert exc.value.status == 401


@pytest.mark.parametrize("shift", [-301, -300, 300, 301])
def test_skew_boundary(shift: int) -> None:
    request = request_for(raw_headers(NOW + shift), [])
    if abs(shift) <= 300:
        headers = headers_from(request, path=PATH, now=NOW)
        assert headers.expires_at == NOW + shift + 360
    else:
        with pytest.raises(WireError):
            headers_from(request, path=PATH, now=NOW)


def test_duplicate_signature_and_query_rejected() -> None:
    for request in (
        request_for(raw_headers() + raw_headers()[:1], []),
        request_for(raw_headers(), [], query=b"a=1"),
    ):
        with pytest.raises(WireError):
            headers_from(request, path=PATH, now=NOW)


@pytest.mark.asyncio
async def test_chunked_size_limit_and_encoding() -> None:
    headers = [(b"content-type", b"application/json")]
    assert len(await read_body(request_for(headers, [b"1" * MAX_BODY]))) == MAX_BODY
    with pytest.raises(WireError) as exc:
        await read_body(request_for(headers, [b"1" * MAX_BODY, b"1"]))
    assert exc.value.status == 413
    with pytest.raises(WireError) as exc:
        await read_body(request_for(headers + [(b"content-encoding", b"gzip")], []))
    assert exc.value.status == 415


@pytest.mark.parametrize(
    "body",
    [
        EVENT.replace(b'"schema_version":1', b'"schema_version":true'),
        EVENT.replace(b'"schema_version":1', b'"schema_version":1,"schema_version":1'),
        EVENT.replace(b'"schema_version":1', b'"schema_version":NaN'),
        EVENT.replace(b'"fictional-1"', b'"bad guest"'),
        EVENT.replace(b'"fictional-1"', b'"\\ud800"'),
        EVENT.replace(b'"2027-02-03"', b'"2027-01-01"'),
        EVENT.replace(b'"2027-02-01"', b'"2027-02-30"'),
        EVENT.replace(b'"fictional-1"', b'"fictional-1","unexpected":1'),
        EVENT + b"\xff",
    ],
)
def test_strict_payload_invalid(body: bytes) -> None:
    with pytest.raises(WireError):
        parse_event(body)


def test_valid_payload() -> None:
    assert parse_event(EVENT).event_id == "evt_demo_1"


@pytest.mark.asyncio
async def test_nonce_race_real_postgres() -> None:
    profile = Profile("test")
    tenant, credential_id = uuid4(), uuid4()
    key_id = f"k-{credential_id.hex}"
    owner, api = make_engine(profile, "migrator"), make_engine(profile, "api")
    try:
        async with owner.begin() as connection:
            await connection.execute(
                text("INSERT INTO sender.tenants(id,slug) VALUES (:id,:slug)"),
                {"id": tenant, "slug": f"t-{tenant.hex}"},
            )
            await connection.execute(
                text("""
                INSERT INTO sender.credentials
                    (id,tenant_id,key_id,producer_id,key_version,secret_ref,valid_until)
                VALUES (:id,:tenant,:key,'fixture',1,'dummy',now()+interval '1 day')
            """),
                {"id": credential_id, "tenant": tenant, "key": key_id},
            )
        gate = asyncio.Event()
        stamp = int(__import__("time").time())
        headers = SignedHeaders(key_id, stamp, NONCE, "v1=" + "0" * 64)

        async def attempt() -> str:
            await gate.wait()
            try:
                async with api.begin() as connection:
                    credential = await load_credential(connection, key_id)
                    await reserve_nonce(connection, credential, headers, EVENT)
                return "accepted"
            except WireError as exc:
                return exc.code

        contenders = [asyncio.create_task(attempt()) for _ in range(2)]
        gate.set()
        assert sorted(await asyncio.wait_for(asyncio.gather(*contenders), timeout=10)) == [
            "accepted",
            "nonce_reused",
        ]
        async with owner.connect() as connection:
            assert (
                await connection.execute(
                    text("SELECT count(*) FROM sender.signed_requests WHERE credential_id=:id"),
                    {"id": credential_id},
                )
            ).scalar_one() == 1
    finally:
        async with owner.begin() as connection:
            await connection.execute(
                text("DELETE FROM sender.signed_requests WHERE credential_id=:id"),
                {"id": credential_id},
            )
            await connection.execute(
                text("DELETE FROM sender.credentials WHERE id=:id"), {"id": credential_id}
            )
            for table in ("scheduler", "limits"):
                await connection.execute(
                    text(f"DELETE FROM sender.{table} WHERE tenant_id=:id"), {"id": tenant}
                )
            await connection.execute(
                text("DELETE FROM sender.tenants WHERE id=:id"), {"id": tenant}
            )
        await api.dispose()
        await owner.dispose()
