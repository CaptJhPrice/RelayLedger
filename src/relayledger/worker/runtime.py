"""Bounded competing worker slots with coordinated drain."""

from __future__ import annotations

import asyncio
import random
from uuid import uuid4

import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from relayledger.queue import claim_one
from relayledger.reaper import reclaim_expired
from relayledger.retry import decide
from relayledger.settings import Settings
from relayledger.worker.dispatch import delivery_client, dispatch
from relayledger.worker.finalize import finalize


class Worker:
    def __init__(self, settings: Settings, engine: AsyncEngine) -> None:
        self.settings = settings
        self.engine = engine
        self.boot_id = uuid4()
        self.draining = asyncio.Event()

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
                claim = await claim_one(self.engine, self.boot_id)
                if claim is None:
                    await self.idle()
                    continue
                observation = await dispatch(self.engine, client, self.settings, claim)
                await finalize(
                    self.engine, claim, observation, decide(observation, claim.cycle_attempts)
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
            await self.draining.wait()
            try:
                async with asyncio.timeout(15):
                    await asyncio.gather(*slots)
            except TimeoutError:
                # Timed-out slots are cancelled. Existing leases retain durable work.
                pass
