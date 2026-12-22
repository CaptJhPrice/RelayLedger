"""Deterministic paired evaluation workloads and immutable schedule hashes."""

from __future__ import annotations

import json
import random
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from relayledger.signing import digest
from tools.producer import booking_bytes


class WorkloadConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    preset: Literal["smoke", "reference"] = "smoke"
    seed: int = Field(default=41, ge=0, le=2147483647)
    rate: int = Field(default=20, ge=1, le=50)
    concurrency: int = Field(default=8, ge=1, le=8)
    workers: int = Field(default=2, ge=1, le=2)
    slots: int = Field(default=2, ge=1, le=4)
    delay_ms: int = Field(default=20, ge=0, le=1000)
    jitter_ms: int = Field(default=0, ge=0, le=250)
    loss_rate: float = Field(default=0.05, ge=0, le=0.25)
    drain_seconds: int = Field(default=180, ge=10, le=600)


class Identity(BaseModel):
    event_id: str
    booking_ref: str
    payload_sha256: str
    lose_first_reply: bool
    delay_ms: int


class Submission(BaseModel):
    ordinal: int
    event_id: str
    scheduled_us: int


class Workload(BaseModel):
    schema_version: Literal[1] = 1
    config: WorkloadConfig
    identities: list[Identity]
    submissions: list[Submission]

    @property
    def sha256(self) -> str:
        return digest(canonical(self))

    @property
    def assigned_losses(self) -> int:
        return sum(item.lose_first_reply for item in self.identities)


def canonical(workload: Workload) -> bytes:
    return json.dumps(
        workload.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode()


def generate(config: WorkloadConfig) -> Workload:
    unique, repeats = (9000, 1000) if config.preset == "reference" else (90, 10)
    faults = random.Random(config.seed)
    ordering = random.Random(config.seed ^ 0x524C)
    latency = random.Random(config.seed ^ 0xBEEF)
    identities = []
    for index in range(unique):
        event_id = f"{config.preset}-{config.seed}-{index:05d}"
        assigned = faults.random() < config.loss_rate
        identities.append(
            Identity(
                event_id=event_id,
                booking_ref=f"B-{event_id}",
                payload_sha256=digest(booking_bytes(event_id)),
                lose_first_reply=assigned or (config.preset == "smoke" and index == 0),
                delay_ms=max(
                    0, config.delay_ms + latency.randint(-config.jitter_ms, config.jitter_ms)
                ),
            )
        )
    inputs = [item.event_id for item in identities]
    inputs.extend(ordering.sample(inputs, repeats))
    ordering.shuffle(inputs)
    submissions = [
        Submission(
            ordinal=index + 1, event_id=event_id, scheduled_us=round(index * 1000000 / config.rate)
        )
        for index, event_id in enumerate(inputs)
    ]
    return Workload(config=config, identities=identities, submissions=submissions)
