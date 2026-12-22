"""Explicit owner-scoped API for the dedicated laboratory."""

from __future__ import annotations

import asyncio
import subprocess
from uuid import UUID

import httpx
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from evaluation.coordination import available as evaluation_available
from lab.coordinator import RunRequest, RunState, Scenario, create_run, ensure_lab
from lab.presentation import RunView, project
from lab.recording import RecordingEnvelope, load_recording, markdown
from lab.runner import evidence, free_ports, run_scenario
from relayledger.auth import request_actor, require_tenant_role
from relayledger.database import make_engine, verify_profile
from relayledger.settings import Settings
from relayledger.signing import WireError


class LabCapability(BaseModel):
    enabled: bool
    scenarios: list[Scenario]


class ResetBody(BaseModel):
    expected_version: int = Field(ge=1)


class LabController:
    def __init__(self, settings: Settings) -> None:
        ensure_lab(settings)
        self.settings = settings
        self.journal = make_engine(settings.database, "lab")
        self.evaluator = make_engine(settings.database, "evaluator")
        self.tasks: set[asyncio.Task[None]] = set()

    async def close(self) -> None:
        # Each run owns bounded processes and tears them down in its finally block.
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
        await self.evaluator.dispose()
        await self.journal.dispose()

    async def launch(self, owner: UUID, request: RunRequest) -> RunState:
        if not evaluation_available():
            raise WireError("evaluation_busy", 409, "Local evaluation currently active")
        if not await verify_profile(
            self.journal, self.settings.database
        ) or not await verify_profile(self.evaluator, self.settings.database):
            raise WireError("lab_scope", 403, "Invalid laboratory database marker")
        run = await create_run(self.settings, self.journal, owner, request)
        task = asyncio.create_task(self.execute(owner, request, run))
        self.tasks.add(task)
        task.add_done_callback(self.finished)
        return run

    def finished(self, task: asyncio.Task[None]) -> None:
        self.tasks.discard(task)
        if not task.cancelled():
            task.exception()

    async def execute(self, owner: UUID, request: RunRequest, run: RunState) -> None:
        try:
            api, sink, proxy = free_ports()
            settings = self.settings.model_copy(
                update={"api_port": api, "sink_port": sink, "proxy_port": proxy}
            )
            await run_scenario(settings, owner, request, existing=run)
        except (
            RuntimeError,
            OSError,
            ValueError,
            WireError,
            SQLAlchemyError,
            httpx.HTTPError,
            subprocess.TimeoutExpired,
        ):
            # The bounded runner records its sanitized failure, finalizes state and closes owned children.
            # A pre-run setup failure must also leave a terminal row.
            async with self.journal.begin() as db:
                await db.execute(
                    text("""
                    UPDATE lab.control SET status='failed', control_version=control_version+1,
                        updated_at=clock_timestamp()
                    WHERE run_id=:run AND owner_id=:owner AND status='created'
                """),
                    {"run": run.run_id, "owner": owner},
                )

    async def list_runs(self, owner: UUID) -> list[RunState]:
        async with self.journal.connect() as db:
            rows = await db.execute(
                text("""
                SELECT * FROM lab.control WHERE owner_id=:owner ORDER BY created_at DESC,run_id LIMIT 25
            """),
                {"owner": owner},
            )
            return [RunState.model_validate(dict(row)) for row in rows.mappings()]

    async def owned_run(self, owner: UUID, run_id: UUID) -> RunState:
        async with self.journal.connect() as db:
            row = (
                (
                    await db.execute(
                        text("SELECT * FROM lab.control WHERE run_id=:run AND owner_id=:owner"),
                        {"run": run_id, "owner": owner},
                    )
                )
                .mappings()
                .one_or_none()
            )
        if row is None:
            raise WireError("not_found", 404, "Lab run not found")
        return RunState.model_validate(dict(row))

    async def view(self, owner: UUID, run_id: UUID) -> RunView:
        run = await self.owned_run(owner, run_id)
        return project(run, await evidence(self.evaluator, self.journal, run_id))


def lab_routes(settings: Settings, db: AsyncEngine, controller: LabController | None) -> APIRouter:
    router = APIRouter(prefix="/api/v1/lab")

    async def scope(request: Request, tenant_id: UUID, mutation: bool = False) -> UUID:
        ensure_lab(settings)
        actor = await request_actor(db, request, settings, mutation=mutation)
        async with db.begin() as connection:
            await require_tenant_role(connection, actor, tenant_id, "operator")
        return actor.principal_id

    def active() -> LabController:
        if controller is None:
            raise WireError("lab_disabled", 403, "Dedicated laboratory required")
        return controller

    @router.get("/capabilities", response_model=LabCapability)
    async def capability(request: Request) -> LabCapability:
        await request_actor(db, request, settings)
        enabled = controller is not None
        return LabCapability(enabled=enabled, scenarios=list(Scenario) if enabled else [])

    @router.get("/runs", response_model=list[RunState])
    async def runs(request: Request, tenant_id: UUID) -> list[RunState]:
        owner = await scope(request, tenant_id)
        return await active().list_runs(owner)

    @router.post("/runs", response_model=RunState, status_code=202)
    async def launch(request: Request, tenant_id: UUID, body: RunRequest) -> RunState:
        owner = await scope(request, tenant_id, mutation=True)
        return await active().launch(owner, body)

    @router.get("/runs/{run_id}", response_model=RunView)
    async def view(request: Request, tenant_id: UUID, run_id: UUID) -> RunView:
        owner = await scope(request, tenant_id)
        return await active().view(owner, run_id)

    @router.post("/runs/{run_id}/reset", response_model=RunState, status_code=202)
    async def reset(request: Request, tenant_id: UUID, run_id: UUID, body: ResetBody) -> RunState:
        owner = await scope(request, tenant_id, mutation=True)
        control = active()
        run = await control.owned_run(owner, run_id)
        if run.control_version != body.expected_version or run.status not in (
            "completed",
            "failed",
            "cancelled",
        ):
            raise WireError("lab_stale", 409, "Run must be terminal and current before reset")
        return await control.launch(
            owner,
            RunRequest(scenario=run.scenario, seed=run.seed, timeout_seconds=run.timeout_seconds),
        )

    @router.get("/runs/{run_id}/recording", response_model=RecordingEnvelope)
    async def recording(request: Request, tenant_id: UUID, run_id: UUID) -> RecordingEnvelope:
        owner = await scope(request, tenant_id)
        run = await active().owned_run(owner, run_id)
        return await asyncio.to_thread(load_recording, run)

    @router.get("/runs/{run_id}/export.json", response_class=Response)
    async def export_json(request: Request, tenant_id: UUID, run_id: UUID) -> Response:
        envelope = await recording(request, tenant_id, run_id)
        return Response(
            envelope.model_dump_json(indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="relayledger-recording.json"'},
        )

    @router.get("/runs/{run_id}/export.md", response_class=Response)
    async def export_markdown(request: Request, tenant_id: UUID, run_id: UUID) -> Response:
        envelope = await recording(request, tenant_id, run_id)
        return Response(
            markdown(envelope),
            media_type="text/markdown",
            headers={"Content-Disposition": 'attachment; filename="relayledger-recording.md"'},
        )

    return router
