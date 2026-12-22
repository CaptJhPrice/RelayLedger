"""Allowlisted structured process logs and durable worker heartbeats."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from uuid import UUID, uuid4

import psutil
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from relayledger.profiles import DATA_ROOT

SAFE_CODE = re.compile(r"[a-z0-9_]{1,64}\Z")
OBSERVATION_CODES = {
    "receipt_valid",
    "http_status",
    "timeout",
    "connect_error",
    "transport_error",
    "invalid_receipt",
    "dispatch_already_recorded",
    "stale_lease",
    "lease_expired",
    "tenant_disabled",
    "attempt_budget",
    "retry_horizon",
    "destination_disabled",
    "destination_not_allowed",
    "delivery_key_unavailable",
    "payload_digest_mismatch",
    "credential_unavailable",
    "invalid_event",
    "malformed_json",
}


class EventLog:
    def __init__(self, component: str, root: Path | None = None) -> None:
        if component not in ("sender", "receiver", "worker", "lab"):
            raise ValueError("Invalid component")
        self.component = component
        folder = root if root is not None else DATA_ROOT / "runs" / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        instance = uuid4().hex
        self.path = folder / f"{component}-{os.getpid()}-{instance}.jsonl"
        self.logger = logging.getLogger(f"relayledger.{component}.{instance}")
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        self.handler = RotatingFileHandler(
            self.path, maxBytes=10 * 1024 * 1024, backupCount=4, encoding="utf-8"
        )
        self.handler.setFormatter(logging.Formatter("%(message)s"))
        self.logger.addHandler(self.handler)

    def emit(
        self,
        kind: str,
        *,
        tenant_id: UUID | None = None,
        request_id: UUID | None = None,
        trace_id: UUID | None = None,
        event_ref: UUID | None = None,
        job_id: UUID | None = None,
        worker_id: UUID | None = None,
        receipt_id: UUID | None = None,
        generation: int | None = None,
        attempt: int | None = None,
        code: str | None = None,
        status: int | None = None,
        elapsed_ms: int | None = None,
        pool_checkout_ms: int | None = None,
    ) -> None:
        fields: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "level": "INFO",
            "component": self.component,
            "kind": kind if SAFE_CODE.fullmatch(kind) else "redacted",
        }
        if tenant_id is not None:
            fields["tenant"] = hashlib.sha256(str(tenant_id).encode()).hexdigest()[:16]
        for name, value in (
            ("request_id", request_id),
            ("trace_id", trace_id),
            ("event_ref", event_ref),
            ("job_id", job_id),
            ("worker_id", worker_id),
            ("receipt_id", receipt_id),
        ):
            if value is not None:
                fields[name] = str(value)
        for name, number in (
            ("generation", generation),
            ("attempt", attempt),
            ("status", status),
            ("elapsed_ms", elapsed_ms),
            ("pool_checkout_ms", pool_checkout_ms),
        ):
            if number is not None and 0 <= number <= 2**63 - 1:
                fields[name] = number
        if code is not None:
            fields["code"] = (
                code
                if code in OBSERVATION_CODES or re.fullmatch(r"http_[1-5][0-9]{2}", code)
                else "redacted"
            )
        self.logger.info(json.dumps(fields, separators=(",", ":")))

    def close(self) -> None:
        self.logger.removeHandler(self.handler)
        self.handler.close()


_LOGS: dict[str, EventLog] = {}


def process_log(component: str) -> EventLog:
    if component not in _LOGS:
        _LOGS[component] = EventLog(component)
    return _LOGS[component]


async def heartbeat(engine: AsyncEngine, boot_id: UUID, concurrency: int, draining: bool) -> None:
    process = psutil.Process()
    cpu = process.cpu_times()
    params = {
        "boot": boot_id,
        "pid": process.pid,
        "concurrency": concurrency,
        "draining": draining,
        "rss": process.memory_info().rss,
        "cpu": int((cpu.user + cpu.system) * 1000),
    }
    async with engine.begin() as connection:
        result = await connection.execute(
            text("""
            INSERT INTO sender.workers(boot_id,process_id,concurrency,draining,rss_bytes,cpu_ms)
            VALUES(:boot,:pid,:concurrency,:draining,:rss,:cpu)
            ON CONFLICT(boot_id) DO UPDATE SET heartbeat_at=clock_timestamp(),
               draining=excluded.draining,rss_bytes=excluded.rss_bytes,cpu_ms=excluded.cpu_ms
            WHERE sender.workers.process_id=:pid RETURNING boot_id
        """),
            params,
        )
        if result.scalar_one_or_none() is None:
            raise RuntimeError("Worker boot identity collision")
