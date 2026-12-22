"""Bounded commit-aware loopback HTTP proxy for dedicated runs."""

from __future__ import annotations

import asyncio
import json
from http import HTTPStatus
from uuid import UUID

import httpx
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from lab.coordinator import Scenario, ensure_lab, observe
from relayledger.settings import Settings
from relayledger.signing import MAX_BODY, WireError, digest, parse_event, strict_json
from relayledger.wire import Receipt
from relayledger.worker.dispatch import DELIVERY_PATH, MAX_RECEIPT

SIGNING_HEADERS = ("x-rl-key-id", "x-rl-timestamp", "x-rl-nonce", "x-rl-signature")


async def read_signed_request(reader: asyncio.StreamReader) -> tuple[dict[str, str], bytes]:
    raw = await reader.readuntil(b"\r\n\r\n")
    if len(raw) > 16384:
        raise WireError("headers_too_large", 413, "Header limit")
    lines = raw.decode("ascii").split("\r\n")
    if lines[0] != f"POST {DELIVERY_PATH} HTTP/1.1":
        raise WireError("invalid_target", 400, "Unsupported proxy target")
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if not line:
            continue
        name, separator, value = line.partition(":")
        name = name.lower()
        if not separator or name in headers:
            raise WireError("invalid_headers", 400, "Duplicate or malformed header")
        headers[name] = value.strip()
    length = headers.get("content-length", "")
    if not length.isdecimal() or len(length) > 6 or int(length) > MAX_BODY:
        raise WireError("invalid_length", 413, "Invalid body length")
    if "transfer-encoding" in headers or "content-encoding" in headers:
        raise WireError("invalid_encoding", 415, "Unsupported encoding")
    if headers.get("content-type") != "application/json" or any(
        name not in headers for name in SIGNING_HEADERS
    ):
        raise WireError("invalid_headers", 400, "Missing signed headers")
    body = await reader.readexactly(int(length))
    forwarded = {name: headers[name] for name in (*SIGNING_HEADERS, "content-type")}
    trace = headers.get("x-rl-trace-id")
    if trace is not None:
        try:
            forwarded["x-rl-trace-id"] = str(UUID(trace))
        except ValueError:
            pass
    return forwarded, body


async def write_proxy_response(
    writer: asyncio.StreamWriter, status: int, body: bytes, retry_after: str | None = None
) -> None:
    phrase = HTTPStatus(status).phrase if status in HTTPStatus._value2member_map_ else "Response"
    lines = [
        f"HTTP/1.1 {status} {phrase}",
        "Content-Type: application/json",
        f"Content-Length: {len(body)}",
        "Connection: close",
    ]
    if retry_after is not None:
        lines.append(f"Retry-After: {retry_after}")
    writer.write(("\r\n".join(lines) + "\r\n\r\n").encode() + body)
    await writer.drain()


class FaultProxy:
    def __init__(
        self,
        settings: Settings,
        run_id: UUID,
        scenario: Scenario,
        seed: int,
        journal: AsyncEngine,
        evaluator: AsyncEngine,
    ) -> None:
        ensure_lab(settings)
        self.settings = settings
        self.run_id = run_id
        self.scenario = scenario
        self.seed = seed
        self.journal = journal
        self.evaluator = evaluator
        self.calls = 0
        self.drop_done = False
        self.slots = asyncio.Semaphore(4)
        self.active: set[asyncio.Task[None]] = set()
        self.server: asyncio.Server | None = None
        self.client = httpx.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(4, connect=1),
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=4),
        )

    async def start(self) -> None:
        async with self.journal.connect() as connection:
            result = await connection.execute(
                text("""
                SELECT kind,count(*) AS total FROM lab.observations
                WHERE run_id=:run AND kind IN ('proxy_received','proxy_drop') GROUP BY kind
            """),
                {"run": self.run_id},
            )
            counts = {row.kind: row.total for row in result}
            self.calls = counts.get("proxy_received", 0)
            self.drop_done = counts.get("proxy_drop", 0) > 0
        self.server = await asyncio.start_server(
            self.handle, "127.0.0.1", self.settings.proxy_port, limit=16384, backlog=16
        )

    async def close(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
        for task in tuple(self.active):
            task.cancel()
        if self.active:
            await asyncio.gather(*self.active, return_exceptions=True)
        await self.client.aclose()

    async def read_request(self, reader: asyncio.StreamReader) -> tuple[dict[str, str], bytes]:
        headers, body = await read_signed_request(reader)
        event = parse_event(body)
        if not event.event_id.startswith(f"lab-{self.run_id.hex}"):
            raise WireError("lab_scope", 403, "Event is outside run namespace")
        return headers, body

    async def respond(
        self, writer: asyncio.StreamWriter, status: int, body: bytes, retry_after: str | None = None
    ) -> None:
        await write_proxy_response(writer, status, body, retry_after)

    async def valid_committed_receipt(self, body: bytes, response: bytes) -> Receipt | None:
        try:
            receipt = Receipt.model_validate(strict_json(response))
        except (ValidationError, WireError):
            return None
        event = parse_event(body)
        if receipt.event_id != event.event_id or receipt.payload_sha256 != digest(body):
            return None
        async with self.evaluator.connect() as connection:
            result = await connection.execute(
                text("""
                SELECT r.response_bytes,b.id AS reservation_id FROM sink.receipts r
                JOIN sink.reservations b ON (r.tenant_id,r.receipt_id)=(b.tenant_id,b.receipt_id)
                WHERE r.receipt_id=:receipt AND r.external_event_id=:event AND r.digest=:digest
            """),
                {
                    "receipt": receipt.receipt_id,
                    "event": receipt.event_id,
                    "digest": receipt.payload_sha256,
                },
            )
            row = result.mappings().one_or_none()
        if (
            row is None
            or row["response_bytes"] != response
            or row["reservation_id"] != receipt.reservation_id
        ):
            return None
        return receipt

    async def process(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        headers, body = await self.read_request(reader)
        self.calls += 1
        call = self.calls
        event = parse_event(body)
        await observe(
            self.journal, self.run_id, "proxy_received", {"call": call, "event_id": event.event_id}
        )
        if self.scenario == Scenario.NETWORK_TIMEOUT and call == 1:
            await observe(
                self.journal, self.run_id, "timeout_before_forward", {"call": call, "hold_ms": 6000}
            )
            await asyncio.sleep(6)
            return
        if self.scenario in (Scenario.RATE_LIMIT, Scenario.RATE_LIMIT_RESTART) and call == 1:
            retry_after = str(1 + self.seed % 2)
            await observe(
                self.journal, self.run_id, "proxy_429", {"call": call, "retry_after": retry_after}
            )
            await self.respond(writer, 429, b'{"code":"synthetic_rate_limit"}', retry_after)
            return
        if self.scenario == Scenario.REPLAY_RACE and call <= 5:
            await observe(self.journal, self.run_id, "proxy_status", {"call": call, "status": 503})
            await self.respond(writer, 503, b'{"code":"synthetic_error"}')
            return
        if self.scenario == Scenario.SERVER_ERROR and call <= 2:
            status = 500 if call == 1 else 503
            await observe(
                self.journal, self.run_id, "proxy_status", {"call": call, "status": status}
            )
            await self.respond(writer, status, b'{"code":"synthetic_error"}')
            return
        async with self.client.stream(
            "POST",
            f"http://127.0.0.1:{self.settings.sink_port}{DELIVERY_PATH}",
            headers=headers,
            content=body,
        ) as upstream:
            response = bytearray()
            async for chunk in upstream.aiter_raw():
                if len(response) + len(chunk) > MAX_RECEIPT:
                    raise WireError("upstream_limit", 502, "Upstream response limit")
                response.extend(chunk)
            status = upstream.status_code
        raw = bytes(response)
        receipt = await self.valid_committed_receipt(body, raw) if status == 200 else None
        if receipt is not None:
            await observe(
                self.journal,
                self.run_id,
                "receiver_commit",
                {
                    "call": call,
                    "receipt_id": str(receipt.receipt_id),
                    "reservation_id": str(receipt.reservation_id),
                },
            )
            if self.scenario in (Scenario.LOST_ACK, Scenario.LOST_ACK_CRASH) and not self.drop_done:
                self.drop_done = True
                await observe(
                    self.journal,
                    self.run_id,
                    "proxy_drop",
                    {"call": call, "receipt_id": str(receipt.receipt_id)},
                )
                return
        if self.scenario == Scenario.SLOW_REPLY and call == 1:
            delay = 1 if self.seed % 2 == 0 else 4
            await observe(
                self.journal, self.run_id, "slow_reply", {"call": call, "hold_ms": delay * 1000}
            )
            await asyncio.sleep(delay)
        await self.respond(writer, status, raw)

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        if task is not None:
            self.active.add(task)
        try:
            async with asyncio.timeout(8):
                async with self.slots:
                    await self.process(reader, writer)
        except WireError as error:
            await self.respond(writer, error.status, json.dumps({"code": error.code}).encode())
        except (ValueError, UnicodeError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            await self.respond(writer, 400, b'{"code":"invalid_proxy_request"}')
        except (httpx.HTTPError, TimeoutError, OSError):
            # Socket closure is an uncertain result. No fabricated upstream success.
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass
            if task is not None:
                self.active.discard(task)
