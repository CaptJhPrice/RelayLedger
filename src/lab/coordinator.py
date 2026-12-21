"""Durable run controls, fixed local child ownership and manifest recording."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from enum import StrEnum
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from relayledger.profiles import ROOT
from relayledger.settings import Settings
from relayledger.signing import WireError, digest


class Scenario(StrEnum):
    LOST_ACK = "lost_ack"
    NETWORK_TIMEOUT = "network_timeout"
    CRASH_AFTER_CLAIM = "crash_after_claim"
    CRASH_AFTER_COMMIT = "crash_after_commit"
    OUTAGE = "outage"
    SLOW_REPLY = "slow_reply"
    DUPLICATES = "duplicates"
    RATE_LIMIT = "rate_limit"
    SERVER_ERROR = "server_error"
    LEASE_EXPIRY = "lease_expiry"
    INVALID_SIGNATURE = "invalid_signature"
    CONFLICTING_ID = "conflicting_id"
    RESTART = "restart"
    ATOMICITY = "atomicity"
    REPLAY_RACE = "replay_race"
    TENANT_CONTENTION = "tenant_contention"
    LOST_ACK_CRASH = "lost_ack_crash"
    RATE_LIMIT_RESTART = "rate_limit_restart"


class Action(StrEnum):
    START = "start"
    PAUSE = "pause"
    RESUME = "resume"
    STEP = "step"
    CANCEL = "cancel"


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: Scenario
    seed: int = Field(default=41, ge=0, le=2147483647)
    timeout_seconds: int = Field(default=60, ge=5, le=120)


class RunControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Action
    expected_version: int = Field(ge=1)


class Manifest(BaseModel):
    run_id: UUID
    owner_id: UUID
    profile: str = "lab"
    scenario: Scenario
    seed: int
    timeout_seconds: int
    revision: str
    dirty: bool


class RunState(BaseModel):
    run_id: UUID
    owner_id: UUID
    scenario: Scenario
    seed: int
    status: str
    control_version: int
    step_cursor: int
    step_requested: bool
    timeout_seconds: int
    manifest_hash: str


def ensure_lab(settings: Settings) -> None:
    if not settings.lab_enabled or settings.profile != "lab":
        raise WireError("lab_disabled", 403, "Dedicated lab profile and enable flag required")


def manifest_path(run_id: UUID) -> Path:
    return ROOT / "runs" / "lab" / str(run_id) / "manifest.json"


def create_manifest(owner: UUID, request: RunRequest) -> Manifest:
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    ).stdout.strip()
    dirty = bool(
        subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        ).stdout
    )
    return Manifest(
        run_id=uuid4(),
        owner_id=owner,
        scenario=request.scenario,
        seed=request.seed,
        timeout_seconds=request.timeout_seconds,
        revision=revision,
        dirty=dirty,
    )


async def create_run(
    settings: Settings, engine: AsyncEngine, owner: UUID, request: RunRequest
) -> RunState:
    ensure_lab(settings)
    manifest = create_manifest(owner, request)
    content = manifest.model_dump_json().encode()
    async with engine.begin() as connection:
        marker = await connection.execute(text("SELECT profile FROM rl_meta.profile"))
        if marker.scalars().all() != ["lab"]:
            raise WireError("lab_scope", 403, "Invalid lab database marker")
        result = await connection.execute(
            text("""
            INSERT INTO lab.control(run_id,owner_id,scenario,seed,timeout_seconds,manifest_hash)
            VALUES(:run,:owner,:scenario,:seed,:timeout,:hash)
            ON CONFLICT DO NOTHING RETURNING *
        """),
            {
                "run": manifest.run_id,
                "owner": owner,
                "scenario": request.scenario.value,
                "seed": request.seed,
                "timeout": request.timeout_seconds,
                "hash": digest(content),
            },
        )
        row = result.mappings().one_or_none()
        if row is None:
            raise WireError("lab_busy", 409, "An active lab run already exists")
        state = RunState.model_validate(dict(row))
    try:
        path = manifest_path(manifest.run_id)
        path.parent.mkdir(parents=True, exist_ok=False)
        temp = path.with_suffix(".tmp")
        temp.write_bytes(content)
        os.replace(temp, path)
    except OSError as exc:
        async with engine.begin() as connection:
            await connection.execute(
                text("""
                UPDATE lab.control SET status='failed',control_version=control_version+1,
                    updated_at=clock_timestamp() WHERE run_id=:run AND status='created'
            """),
                {"run": manifest.run_id},
            )
        raise WireError("manifest_unavailable", 503, "Run manifest unavailable") from exc
    return state


async def control_run(
    settings: Settings, engine: AsyncEngine, run_id: UUID, owner: UUID, command: RunControl
) -> RunState:
    ensure_lab(settings)
    transitions = {
        ("created", Action.START): "running",
        ("running", Action.PAUSE): "paused",
        ("paused", Action.RESUME): "running",
        ("paused", Action.STEP): "paused",
        ("created", Action.CANCEL): "cancelled",
        ("running", Action.CANCEL): "cancelled",
        ("paused", Action.CANCEL): "cancelled",
    }
    async with engine.begin() as connection:
        result = await connection.execute(
            text("""
            SELECT * FROM lab.control WHERE run_id=:run AND owner_id=:owner FOR UPDATE
        """),
            {"run": run_id, "owner": owner},
        )
        row = result.mappings().one_or_none()
        if row is None:
            raise WireError("not_found", 404, "Lab run not found")
        if row["control_version"] != command.expected_version:
            raise WireError("lab_stale", 409, "Lab control changed")
        status = transitions.get((row["status"], command.action))
        if status is None:
            raise WireError("lab_transition", 409, "Control unavailable in current state")
        updated = await connection.execute(
            text("""
            UPDATE lab.control SET status=:status,control_version=control_version+1,
                step_requested=:step,updated_at=clock_timestamp()
            WHERE run_id=:run AND owner_id=:owner RETURNING *
        """),
            {
                "run": run_id,
                "owner": owner,
                "status": status,
                "step": command.action == Action.STEP,
            },
        )
        return RunState.model_validate(dict(updated.mappings().one()))


async def observe(engine: AsyncEngine, run_id: UUID, kind: str, detail: dict[str, object]) -> int:
    payload = json.dumps(detail, separators=(",", ":"), ensure_ascii=True)
    if len(payload.encode()) > 4000 or not 1 <= len(kind) <= 64:
        raise ValueError("Observation out of bounds")
    async with engine.begin() as connection:
        updated = await connection.execute(
            text("""
            UPDATE lab.control SET step_cursor=step_cursor+1,updated_at=clock_timestamp()
            WHERE run_id=:run AND step_cursor<256 AND status IN ('running','paused') RETURNING step_cursor
        """),
            {"run": run_id},
        )
        ordinal = updated.scalar_one_or_none()
        if ordinal is None:
            raise WireError("lab_observation_limit", 409, "Run not active or journal full")
        await connection.execute(
            text("""
            INSERT INTO lab.observations(run_id,ordinal,kind,detail)
            VALUES(:run,:ordinal,:kind,CAST(:detail AS jsonb))
        """),
            {"run": run_id, "ordinal": ordinal, "kind": kind, "detail": payload},
        )
        return int(ordinal)


class ChildRole(StrEnum):
    SENDER = "sender"
    RECEIVER = "receiver"
    WORKER = "worker"
    PROXY = "proxy"
    BARRIER = "barrier"


class BarrierStage(StrEnum):
    CLAIM = "claim"
    COMMIT = "commit"
    LOST_ACK = "lost_ack"


class OwnedChildren:
    def __init__(self, settings: Settings, run_id: UUID) -> None:
        ensure_lab(settings)
        self.settings = settings
        self.run_id = run_id
        self.children: dict[ChildRole, subprocess.Popen[bytes]] = {}

    def launch(self, role: ChildRole) -> subprocess.Popen[bytes]:
        if not isinstance(role, ChildRole):
            raise TypeError("Unknown managed role")
        existing = self.children.get(role)
        if existing is not None and existing.poll() is None:
            raise ValueError("Role already running for this run")
        commands = {
            ChildRole.SENDER: ("tools.server", "--port", str(self.settings.api_port)),
            ChildRole.RECEIVER: ("tools.receiver", "--port", str(self.settings.sink_port)),
            ChildRole.WORKER: (
                "tools.worker",
                "--sink-port",
                str(self.settings.sink_port),
                "--proxy-port",
                str(self.settings.proxy_port),
                "--lab",
            ),
            ChildRole.PROXY: (
                "tools.proxy",
                "--run-id",
                str(self.run_id),
                "--port",
                str(self.settings.proxy_port),
                "--sink-port",
                str(self.settings.sink_port),
            ),
        }
        if role not in commands:
            raise ValueError("Use explicit managed barrier launch")
        module, *args = commands[role]
        return self._spawn(role, module, args)

    def launch_barrier(self, stage: BarrierStage) -> subprocess.Popen[bytes]:
        if not isinstance(stage, BarrierStage):
            raise TypeError("Unknown crash barrier")
        return self._spawn(
            ChildRole.BARRIER,
            "tools.lab_worker",
            [
                "--run-id",
                str(self.run_id),
                "--stage",
                stage.value,
                "--sink-port",
                str(self.settings.sink_port),
                "--proxy-port",
                str(self.settings.proxy_port),
            ],
        )

    def _spawn(self, role: ChildRole, module: str, args: list[str]) -> subprocess.Popen[bytes]:
        existing = self.children.get(role)
        if existing is not None and existing.poll() is None:
            raise ValueError("Role already running")
        process = subprocess.Popen(
            [sys.executable, "-m", module, "--profile", "lab", *args],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        self.children[role] = process
        return process

    def stop(self, role: ChildRole) -> None:
        if not isinstance(role, ChildRole) or role not in self.children:
            raise ValueError("Process is not owned by this run")
        process = self.children[role]
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    def close(self) -> None:
        failures = []
        for role in reversed(tuple(self.children)):
            try:
                self.stop(role)
            except (OSError, subprocess.TimeoutExpired):
                failures.append(role.value)
        if failures:
            raise RuntimeError("Owned teardown failed: " + ", ".join(failures))


async def finish_run(engine: AsyncEngine, run_id: UUID, owner: UUID, success: bool) -> None:
    async with engine.begin() as connection:
        result = await connection.execute(
            text("""
            UPDATE lab.control SET status=:status,control_version=control_version+1,updated_at=clock_timestamp()
            WHERE run_id=:run AND owner_id=:owner AND status IN ('running','paused','created') RETURNING run_id
        """),
            {"run": run_id, "owner": owner, "status": "completed" if success else "failed"},
        )
        if result.scalar_one_or_none() is None:
            raise WireError("lab_transition", 409, "Run no longer active")
