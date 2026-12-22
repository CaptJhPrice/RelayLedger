"""Bounded competing worker slots with coordinated drain."""

from __future__ import annotations

import asyncio
import random
import time
from uuid import uuid4

import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from relayledger.analytics import sample_queues
from relayledger.queue import claim_one
from relayledger.reaper import reclaim_expired
from relayledger.retry import decide
from relayledger.settings import Settings
from relayledger.telemetry import heartbeat, process_log
from relayledger.worker.dispatch import delivery_client, dispatch
from relayledger.worker.finalize import finalize


class Worker:
    def __init__(self, settings: Settings, engine: AsyncEngine) -> None:
        self.settings = settings
        self.engine = engine
        self.boot_id = uuid4()
        self.draining = asyncio.Event()
        self.log = process_log("worker")

    def request_drain(self) -> None:
        self.draining.set()

    async def idle(self) -> None:
        try:
            await asyncio.wait_for(self.draining.wait(), timeout=random.uniform(0.1, 0.3))
        except TimeoutError:
            pass

    async def slot(self, client: httpx.AsyncClient) -> None:
        while not self.draining.is_set():
            try:
                started = time.monotonic()
                claim = await claim_one(self.engine, self.boot_id)
                if claim is None:
                    await self.idle()
                    continue
                self.log.emit(
                    "claimed",
                    tenant_id=claim.tenant_id,
                    trace_id=claim.trace_id,
                    event_ref=claim.event_ref,
                    job_id=claim.job_id,
                    worker_id=claim.worker_id,
                    generation=claim.generation,
                    attempt=claim.cycle_attempts,
                    elapsed_ms=int((time.monotonic() - started) * 1000),
                    pool_checkout_ms=claim.pool_checkout_ms,
                )
                observation = await dispatch(self.engine, client, self.settings, claim)
                self.log.emit(
                    "transport_observed",
                    tenant_id=claim.tenant_id,
                    trace_id=claim.trace_id,
                    event_ref=claim.event_ref,
                    job_id=claim.job_id,
                    worker_id=claim.worker_id,
                    generation=claim.generation,
                    status=observation.status_code,
                    code=observation.error_code,
                    elapsed_ms=observation.elapsed_ms,
                )
                decision = decide(observation, claim.cycle_attempts)
                won = await finalize(self.engine, claim, observation, decision)
                self.log.emit(
                    "finalized" if won else "late_observation",
                    tenant_id=claim.tenant_id,
                    trace_id=claim.trace_id,
                    event_ref=claim.event_ref,
                    job_id=claim.job_id,
                    worker_id=claim.worker_id,
                    generation=claim.generation,
                    code=decision.reason,
                )

            except SQLAlchemyError:
                # A committed but unresolved claim is recovered by expiry, never
                # guessed or retried as an unbounded network operation.
                await self.idle()

    async def reap(self) -> None:
        while not self.draining.is_set():
            try:
                await reclaim_expired(self.engine, self.boot_id)
            except SQLAlchemyError:
                pass
            try:
                await asyncio.wait_for(self.draining.wait(), timeout=1)
            except TimeoutError:
                pass

    async def heartbeats(self) -> None:
        while not self.draining.is_set():
            try:
                await heartbeat(self.engine, self.boot_id, self.settings.worker_concurrency, False)
                await sample_queues(self.engine)
            except SQLAlchemyError:
                pass
            try:
                await asyncio.wait_for(self.draining.wait(), timeout=5)
            except TimeoutError:
                pass
        try:
            await heartbeat(self.engine, self.boot_id, self.settings.worker_concurrency, True)
        except SQLAlchemyError:
            pass

    async def run(self) -> None:
        async with (
            delivery_client(self.settings.worker_concurrency) as client,
            asyncio.TaskGroup() as group,
        ):
            slots = [
                group.create_task(self.slot(client))
                for _ in range(self.settings.worker_concurrency)
            ]
            group.create_task(self.reap())
            group.create_task(self.heartbeats())
            await self.draining.wait()
            try:
                async with asyncio.timeout(15):
                    await asyncio.gather(*slots)
            except TimeoutError:
                # Timed-out slots are cancelled. Existing leases retain durable work.
                pass
