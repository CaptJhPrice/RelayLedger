"""Signed, bounded transport outside database transactions."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

import httpx
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from relayledger.credentials import resolve_secret
from relayledger.queue import Claim
from relayledger.settings import Settings
from relayledger.signing import WireError, digest, parse_event, sign, strict_json
from relayledger.wire import Receipt

DELIVERY_PATH = "/internal/v1/bookings"
MAX_RECEIPT = 16384
TOTAL_TIMEOUT = 5.0


@dataclass(frozen=True)
class Observation:
    status_code: int | None
    receipt: Receipt | None
    error_code: str | None
    elapsed_ms: int
    retry_after: str | None = None


def delivery_client(concurrency: int) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(5, connect=1, pool=1, read=3, write=3),
        limits=httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency),
        trust_env=False,
        follow_redirects=False,
    )


async def prepare_dispatch(engine: AsyncEngine, claim: Claim) -> str | None:
    identity = {
        "tenant": claim.tenant_id,
        "job": claim.job_id,
        "worker": claim.worker_id,
        "generation": claim.generation,
        "producer": claim.producer_id,
    }
    async with engine.begin() as connection:
        await connection.execute(
            text("""
            SELECT id FROM sender.jobs WHERE tenant_id=:tenant AND id=:job FOR UPDATE
        """),
            identity,
        )
        valid = await connection.execute(
            text("""
            SELECT d.enabled, k.key_id IS NOT NULL AS key_active,t.state AS tenant_state FROM sender.jobs j JOIN sender.destinations d
              ON (j.tenant_id,j.destination_id)=(d.tenant_id,d.id)
            JOIN sender.tenants t ON t.id=j.tenant_id
            LEFT JOIN sender.delivery_credentials k ON k.tenant_id=j.tenant_id
              AND k.key_id=d.signing_key_ref AND k.consumer_id=j.consumer_id
              AND k.producer_id=:producer AND k.revoked_at IS NULL
              AND k.valid_from<=clock_timestamp() AND k.valid_until>clock_timestamp()
            WHERE j.tenant_id=:tenant AND j.id=:job AND j.state='leased'
              AND j.lease_owner=:worker AND j.generation=:generation
              AND j.lease_until>clock_timestamp()
        """),
            identity,
        )
        route = valid.mappings().one_or_none()
        if route is None:
            return "stale_lease"
        if route["tenant_state"] != "active":
            return "tenant_disabled"
        if not route["enabled"]:
            return "destination_disabled"
        if not route["key_active"]:
            return "delivery_key_unavailable"
        updated = await connection.execute(
            text("""
            UPDATE sender.attempts SET dispatched_at=clock_timestamp()
            WHERE tenant_id=:tenant AND job_id=:job AND generation=:generation AND worker_id=:worker
              AND dispatched_at IS NULL RETURNING id
        """),
            identity,
        )
        if updated.scalar_one_or_none() is None:
            return "dispatch_already_recorded"
    return None


async def dispatch(
    engine: AsyncEngine, client: httpx.AsyncClient, settings: Settings, claim: Claim
) -> Observation:
    if claim.alias == "receiver":
        port = settings.sink_port
    elif (
        claim.alias == "fault_proxy"
        and settings.lab_enabled
        and settings.profile in ("lab", "baseline", "candidate")
    ):
        port = settings.proxy_port
    else:
        return Observation(None, None, "destination_not_allowed", 0)
    if digest(claim.body) != claim.sha256:
        return Observation(None, None, "payload_digest_mismatch", 0)
    try:
        event = parse_event(claim.body)
        secret = resolve_secret(settings.database, claim.signing_key_ref, direction="deliver")
    except WireError as error:
        return Observation(None, None, error.code, 0)
    failure = await prepare_dispatch(engine, claim)
    if failure is not None:
        return Observation(None, None, failure, 0)
    headers = sign(secret, "deliver", "POST", DELIVERY_PATH, claim.signing_key_ref, claim.body)
    headers["Content-Type"] = "application/json"
    headers["X-RL-Trace-Id"] = str(claim.trace_id)
    started = time.monotonic()

    def elapsed() -> int:
        return int((time.monotonic() - started) * 1000)

    code = None
    retry_after = None
    try:
        async with asyncio.timeout(TOTAL_TIMEOUT):
            async with client.stream(
                "POST",
                f"http://127.0.0.1:{port}{DELIVERY_PATH}",
                headers=headers,
                content=claim.body,
            ) as response:
                code = response.status_code
                retry_after = response.headers.get("retry-after")
                if retry_after is not None and len(retry_after) > 128:
                    retry_after = None
                if not 200 <= code < 300:
                    return Observation(code, None, "http_status", elapsed(), retry_after)
                if response.headers.get("content-type", "").split(";")[
                    0
                ].strip().lower() != "application/json" or response.headers.get("content-encoding"):
                    return Observation(code, None, "invalid_receipt", elapsed())
                raw = bytearray()
                async for block in response.aiter_raw():
                    if len(raw) + len(block) > MAX_RECEIPT:
                        return Observation(code, None, "invalid_receipt", elapsed())
                    raw.extend(block)
                try:
                    receipt = Receipt.model_validate(strict_json(bytes(raw)))
                except (ValidationError, WireError):
                    return Observation(code, None, "invalid_receipt", elapsed())
                if (
                    receipt.event_id != claim.external_event_id
                    or receipt.payload_sha256 != claim.sha256
                    or receipt.booking_ref != event.data.booking_ref
                ):
                    return Observation(code, None, "invalid_receipt", elapsed())
                return Observation(code, receipt, None, elapsed())
    except (TimeoutError, httpx.TimeoutException):
        return Observation(code, None, "timeout", elapsed(), retry_after)
    except httpx.ConnectError:
        return Observation(code, None, "connect_error", elapsed(), retry_after)
    except httpx.HTTPError:
        return Observation(code, None, "transport_error", elapsed(), retry_after)
