"""Commit-aware deterministic first-response loss, matched across both receiver lanes."""

from __future__ import annotations

import asyncio
import csv
import json
import time
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from evaluation.manifest import Identity
from evaluation.namespace import Namespace
from lab.proxy import read_signed_request, write_proxy_response
from relayledger.signing import WireError, digest, parse_event
from relayledger.wire import Receipt
from relayledger.worker.dispatch import DELIVERY_PATH, MAX_RECEIPT


@dataclass(frozen=True)
class Allowed:
    identity: Identity
    namespace: Namespace
    measured: bool


class EvaluationProxy:
    columns = (
        "event_id",
        "call",
        "assigned_loss",
        "injected_loss",
        "http_status",
        "receipt_id",
        "reservation_id",
        "committed",
        "elapsed_ms",
        "receiver_http_ms",
        "observed_at",
    )

    def __init__(
        self,
        profile: str,
        port: int,
        sink_port: int,
        allowed: dict[str, Allowed],
        evaluator: AsyncEngine,
        path: Path,
        slots: int,
    ) -> None:
        if profile not in ("baseline", "candidate"):
            raise ValueError("Dedicated evaluation profile required")
        self.profile = profile
        self.port = port
        self.sink_port = sink_port
        self.allowed = allowed
        self.evaluator = evaluator
        self.calls: Counter[str] = Counter()
        self.dropped: set[str] = set()
        self.active: set[asyncio.Task[None]] = set()
        self.server: asyncio.Server | None = None
        self.client = httpx.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(4, connect=1),
            limits=httpx.Limits(max_connections=slots, max_keepalive_connections=slots),
        )
        self.slots = asyncio.Semaphore(slots)
        self.file = path.open("x", encoding="utf-8", newline="")
        self.writer = csv.DictWriter(self.file, fieldnames=self.columns)
        self.writer.writeheader()
        self.file.flush()

    async def start(self) -> None:
        self.server = await asyncio.start_server(
            self.handle, "127.0.0.1", self.port, limit=16384, backlog=32
        )

    async def close(self) -> None:
        if self.server:
            self.server.close()
            await self.server.wait_closed()
        for task in tuple(self.active):
            task.cancel()
        if self.active:
            await asyncio.gather(*self.active, return_exceptions=True)
        await self.client.aclose()
        self.file.close()

    async def committed_receipt(self, allowed: Allowed, response: bytes) -> Receipt | None:
        try:
            receipt = Receipt.model_validate_json(response)
        except ValidationError:
            return None
        identity = allowed.identity
        if (
            receipt.event_id != identity.event_id
            or receipt.payload_sha256 != identity.payload_sha256
            or receipt.booking_ref != identity.booking_ref
        ):
            return None
        query = (
            """
            SELECT response_bytes,reservation_id FROM evaluation_naive.effects
            WHERE tenant_id=:tenant AND receipt_id=:receipt AND external_event_id=:event AND digest=:digest
        """
            if self.profile == "baseline"
            else """
            SELECT r.response_bytes,b.id AS reservation_id FROM sink.receipts r JOIN sink.reservations b
              ON (r.tenant_id,r.receipt_id)=(b.tenant_id,b.receipt_id)
            WHERE r.tenant_id=:tenant AND r.receipt_id=:receipt AND r.external_event_id=:event AND r.digest=:digest
        """
        )
        async with self.evaluator.connect() as connection:
            row = (
                (
                    await connection.execute(
                        text(query),
                        {
                            "tenant": allowed.namespace.tenant_id,
                            "receipt": receipt.receipt_id,
                            "event": identity.event_id,
                            "digest": identity.payload_sha256,
                        },
                    )
                )
                .mappings()
                .one_or_none()
            )
        return (
            receipt
            if row
            and row["response_bytes"] == response
            and row["reservation_id"] == receipt.reservation_id
            else None
        )

    async def process(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        headers, body = await read_signed_request(reader)
        event = parse_event(body)
        allowed = self.allowed.get(event.event_id)
        if (
            not allowed
            or headers["x-rl-key-id"] != allowed.namespace.deliver_key
            or digest(body) != allowed.identity.payload_sha256
        ):
            raise WireError("evaluation_scope", 403, "Delivery identity outside workload")
        self.calls[event.event_id] += 1
        call = self.calls[event.event_id]
        start = time.monotonic()
        status = None
        receipt = None
        dropped = False
        receiver_ms = None
        try:
            await asyncio.sleep(allowed.identity.delay_ms / 1000)
            upstream_started = time.monotonic()
            async with self.client.stream(
                "POST",
                f"http://127.0.0.1:{self.sink_port}{DELIVERY_PATH}",
                headers=headers,
                content=body,
            ) as upstream:
                status = upstream.status_code
                raw = bytearray()
                async for chunk in upstream.aiter_raw():
                    if len(raw) + len(chunk) > MAX_RECEIPT:
                        raise WireError("response_limit", 502, "Receiver response too large")
                    raw.extend(chunk)
            receiver_ms = round((time.monotonic() - upstream_started) * 1000, 3)
            if status == 200:
                receipt = await self.committed_receipt(allowed, bytes(raw))
                if receipt is None:
                    raise WireError(
                        "receipt_unverified",
                        502,
                        "Receiver receipt could not be independently verified",
                    )
                if allowed.identity.lose_first_reply and event.event_id not in self.dropped:
                    self.dropped.add(event.event_id)
                    dropped = True
                    return
            await write_proxy_response(writer, status, bytes(raw))
        finally:
            if allowed.measured:
                self.writer.writerow(
                    {
                        "event_id": event.event_id,
                        "call": call,
                        "assigned_loss": int(allowed.identity.lose_first_reply),
                        "injected_loss": int(dropped),
                        "http_status": status,
                        "receipt_id": str(receipt.receipt_id) if receipt else "",
                        "reservation_id": str(receipt.reservation_id) if receipt else "",
                        "committed": int(receipt is not None),
                        "elapsed_ms": round((time.monotonic() - start) * 1000, 3),
                        "receiver_http_ms": receiver_ms,
                        "observed_at": datetime.now(UTC).isoformat(),
                    }
                )
                self.file.flush()

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        if task:
            self.active.add(task)
        try:
            async with asyncio.timeout(8):
                async with self.slots:
                    await self.process(reader, writer)
        except WireError as error:
            await write_proxy_response(
                writer, error.status, json.dumps({"code": error.code}).encode()
            )
        except (
            TimeoutError,
            httpx.HTTPError,
            OSError,
            ValueError,
            UnicodeError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
        ):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass
            if task:
                self.active.discard(task)
