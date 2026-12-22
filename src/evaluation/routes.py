"""Local aggregate evaluation reports and explicitly enabled owned launch controls."""

from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from evaluation.artifacts import atomic_json, now
from evaluation.coordination import BASE, available, request_cancel
from evaluation.reports.models import PairReport, RunReport
from evaluation.reports.pairs import comparison_markdown, pair_directory, run_directory
from evaluation.reports.reconcile import load_json
from lab.routes import LabController
from relayledger.auth import request_actor, require_tenant_role
from relayledger.processes import stop_owned_process
from relayledger.profiles import ROOT
from relayledger.settings import Settings
from relayledger.signing import WireError, digest


class Progress(BaseModel):
    submitted: int
    total: int
    elapsed_seconds: float
    observed_at: str
    due: int
    delayed: int
    leased: int
    dead: int
    delivered: int


class LaneCard(BaseModel):
    profile: str
    run_id: UUID
    status: str
    progress: Progress | None = None


class PairCard(BaseModel):
    pair_id: UUID
    preset: str
    seed: int | None
    status: str
    created_at: str
    assigned_losses: int | None = None
    verified: bool | None = None
    report_available: bool = False
    lanes: list[LaneCard]


class PairDetail(BaseModel):
    pair: PairCard
    report: PairReport | None = None


class EvaluationCapability(BaseModel):
    launch_enabled: bool
    busy: bool


class BenchmarkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preset: Literal["smoke", "reference"] = "smoke"
    seed: int = Field(default=41, ge=0, le=2147483647)


class LaunchResponse(BaseModel):
    pair_id: UUID


def read_verified(path: Path, model: type[PairReport | RunReport]) -> PairReport | RunReport:
    try:
        content = path.read_bytes()
        if digest(content) != path.with_suffix(".sha256").read_text().strip():
            raise ValueError("Report checksum mismatch")
        return model.model_validate_json(content)
    except (OSError, ValueError, ValidationError) as error:
        raise WireError("report_unavailable", 409, "Validated report unavailable") from error


def read_pair_report(pair_id: UUID) -> PairReport:
    result = read_verified(pair_directory(pair_id) / "pair-report.json", PairReport)
    if not isinstance(result, PairReport) or result.pair_id != str(pair_id):
        raise WireError("report_unavailable", 409, "Pair identity mismatch")
    return result


def request_record(pair_id: UUID) -> Path:
    return BASE / "requests" / f"{pair_id}.json"


def read_detail(pair_id: UUID) -> PairDetail:
    path = pair_directory(pair_id) / "pair.json"
    try:
        if path.exists():
            record = load_json(path)
        elif request_record(pair_id).exists():
            record = load_json(request_record(pair_id))
        else:
            raise WireError("not_found", 404, "Evaluation pair not found")
        pair_status = record["status"]
        if pair_status == "running" and available():
            pair_status = "interrupted"
        lanes = []
        for item in record.get("lanes", []):
            run_id = UUID(item["run_id"])
            directory = run_directory(str(run_id))
            status = item["status"]
            if (directory / "status.json").exists():
                status = load_json(directory / "status.json")["status"]
            progress = None
            if (directory / "progress.json").exists():
                progress = Progress.model_validate(load_json(directory / "progress.json"))
            if progress and (directory / "execution.json").exists():
                execution = load_json(directory / "execution.json")
                if execution.get("cutoff_counts"):
                    progress = Progress.model_validate(
                        {
                            "submitted": execution["submitted"],
                            "total": progress.total,
                            "elapsed_seconds": execution["elapsed_seconds"],
                            "observed_at": execution["finished_at"],
                            **execution["cutoff_counts"],
                        }
                    )
            lanes.append(
                LaneCard(profile=item["profile"], run_id=run_id, status=status, progress=progress)
            )
        report = None
        if (path.parent / "pair-report.json").exists():
            report = read_pair_report(pair_id)
        return PairDetail(
            pair=PairCard(
                pair_id=pair_id,
                preset=record["preset"],
                seed=record["seed"],
                status=pair_status,
                created_at=record["created_at"],
                assigned_losses=record.get("assigned_losses"),
                verified=report.verified if report else None,
                report_available=report is not None,
                lanes=lanes,
            ),
            report=report,
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise WireError("report_unavailable", 409, "Evaluation metadata unavailable") from error


def list_pairs() -> list[PairCard]:
    directory = BASE / "pairs"
    identifiers = set()
    for path in directory.glob("*/pair.json"):
        try:
            identifiers.add(UUID(path.parent.name))
        except ValueError:
            continue
    for path in (BASE / "requests").glob("*.json"):
        try:
            identifiers.add(UUID(path.stem))
        except ValueError:
            continue
    results = []
    for identifier in identifiers:
        try:
            results.append(read_detail(identifier).pair)
        except WireError:
            results.append(
                PairCard(
                    pair_id=identifier,
                    preset="unavailable",
                    seed=None,
                    status="report_unavailable",
                    created_at="",
                    lanes=[],
                    verified=False,
                )
            )
    return sorted(results, key=lambda card: card.created_at, reverse=True)[:50]


class EvaluationManager:
    def __init__(self, lab: LabController) -> None:
        self.lab = lab
        self.process: subprocess.Popen[bytes] | None = None
        self.pair_id: UUID | None = None
        self.owner: UUID | None = None
        self.lock = asyncio.Lock()

    def reconcile(self) -> None:
        if self.process and self.process.poll() is not None and self.pair_id:
            path = request_record(self.pair_id)
            if path.exists():
                record = load_json(path)
                record["status"] = "completed" if self.process.returncode == 0 else "failed"
                atomic_json(path, record)
            self.process = None

    async def start(self, body: BenchmarkRequest, owner: UUID) -> UUID:
        async with self.lock:
            self.reconcile()
            if self.process is not None or not available():
                raise WireError("evaluation_busy", 409, "An evaluation is already active")
            async with self.lab.journal.connect() as connection:
                exists = (
                    await connection.execute(
                        text(
                            "SELECT 1 FROM lab.control WHERE status IN ('created','running','paused') LIMIT 1"
                        )
                    )
                ).scalar_one_or_none()
            if exists:
                raise WireError("lab_busy", 409, "A controlled lab run is already active")
            self.pair_id = uuid4()
            self.owner = owner
            path = request_record(self.pair_id)
            path.parent.mkdir(parents=True, exist_ok=True)
            atomic_json(
                path,
                {
                    "pair_id": str(self.pair_id),
                    "preset": body.preset,
                    "seed": body.seed,
                    "status": "preparing",
                    "created_at": now(),
                    "lanes": [],
                },
            )
            try:
                with path.with_suffix(".log").open("xb") as log:
                    self.process = await asyncio.to_thread(
                        subprocess.Popen,
                        [
                            sys.executable,
                            "-m",
                            "tools.bench",
                            "--preset",
                            body.preset,
                            "--paired",
                            "--seeds",
                            str(body.seed),
                            "--pair-id",
                            str(self.pair_id),
                        ],
                        cwd=ROOT,
                        stdout=log,
                        stderr=log,
                        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                    )
            except OSError as error:
                record = load_json(path)
                record["status"] = "failed"
                atomic_json(path, record)
                raise WireError("launch_failed", 503, "Local benchmark launch failed") from error
            return self.pair_id

    def cancel(self, pair_id: UUID, owner: UUID) -> None:
        self.reconcile()
        if self.process is None or self.pair_id != pair_id or self.owner != owner:
            raise WireError("not_found", 404, "Owned active evaluation not found")
        request_cancel(pair_id)

    async def close(self) -> None:
        self.reconcile()
        if self.process and self.pair_id:
            request_cancel(self.pair_id)
            try:
                await asyncio.to_thread(self.process.wait, timeout=45)
            except subprocess.TimeoutExpired:
                await asyncio.to_thread(stop_owned_process, self.process)
            self.reconcile()


def evaluation_routes(
    settings: Settings, db: AsyncEngine, manager: EvaluationManager | None
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/evaluation")

    async def scope(request: Request, tenant_id: UUID | None, mutation: bool = False) -> UUID:
        actor = await request_actor(db, request, settings, mutation=mutation)
        if tenant_id is None:
            if mutation or not actor.platform_admin:
                raise WireError("forbidden", 403, "Workspace membership required")
        else:
            async with db.begin() as connection:
                await require_tenant_role(
                    connection, actor, tenant_id, "operator" if mutation else "viewer"
                )
        return actor.principal_id

    @router.get("/capabilities", response_model=EvaluationCapability)
    async def capabilities(request: Request, tenant_id: UUID | None = None) -> EvaluationCapability:
        await scope(request, tenant_id)
        if manager:
            manager.reconcile()
        return EvaluationCapability(
            launch_enabled=manager is not None,
            busy=not available() or bool(manager and manager.process),
        )

    @router.get("/pairs", response_model=list[PairCard])
    async def pairs(request: Request, tenant_id: UUID | None = None) -> list[PairCard]:
        await scope(request, tenant_id)
        if manager:
            manager.reconcile()
        return await asyncio.to_thread(list_pairs)

    @router.post("/pairs", response_model=LaunchResponse, status_code=202)
    async def launch(request: Request, body: BenchmarkRequest, tenant_id: UUID) -> LaunchResponse:
        owner = await scope(request, tenant_id, True)
        if manager is None:
            raise WireError("evaluation_disabled", 403, "Explicit dedicated lab profile required")
        return LaunchResponse(pair_id=await manager.start(body, owner))

    @router.post("/pairs/{pair_id}/cancel", status_code=204)
    async def cancel(request: Request, pair_id: UUID, tenant_id: UUID) -> Response:
        owner = await scope(request, tenant_id, True)
        if manager is None:
            raise WireError("evaluation_disabled", 403, "Explicit dedicated lab profile required")
        manager.cancel(pair_id, owner)
        return Response(status_code=204)

    @router.get("/pairs/{pair_id}", response_model=PairDetail)
    async def detail(request: Request, pair_id: UUID, tenant_id: UUID | None = None) -> PairDetail:
        await scope(request, tenant_id)
        if manager:
            manager.reconcile()
        return await asyncio.to_thread(read_detail, pair_id)

    @router.get("/pairs/{pair_id}/export.json", response_class=Response)
    async def export_json(
        request: Request, pair_id: UUID, tenant_id: UUID | None = None
    ) -> Response:
        await scope(request, tenant_id)
        report = await asyncio.to_thread(read_pair_report, pair_id)
        return Response(
            report.model_dump_json(indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="relayledger-comparison.json"'},
        )

    @router.get("/pairs/{pair_id}/export.md", response_class=Response)
    async def export_md(request: Request, pair_id: UUID, tenant_id: UUID | None = None) -> Response:
        await scope(request, tenant_id)
        report = await asyncio.to_thread(read_pair_report, pair_id)
        return Response(
            comparison_markdown(report),
            media_type="text/markdown",
            headers={"Content-Disposition": 'attachment; filename="relayledger-comparison.md"'},
        )

    @router.get("/compare", response_model=PairReport)
    async def compare(
        request: Request, baseline_id: UUID, candidate_id: UUID, tenant_id: UUID | None = None
    ) -> PairReport:
        await scope(request, tenant_id)
        baseline = await asyncio.to_thread(
            read_verified, run_directory(str(baseline_id)) / "results.json", RunReport
        )
        candidate = await asyncio.to_thread(
            read_verified, run_directory(str(candidate_id)) / "results.json", RunReport
        )
        if (
            not isinstance(baseline, RunReport)
            or not isinstance(candidate, RunReport)
            or baseline.profile != "baseline"
            or candidate.profile != "candidate"
            or baseline.pair_id != candidate.pair_id
        ):
            raise WireError(
                "comparison_mismatch",
                409,
                "Choose the baseline and candidate from the same paired workload",
            )
        report = await asyncio.to_thread(read_pair_report, UUID(baseline.pair_id))
        if (
            not report.comparable
            or not report.baseline
            or not report.candidate
            or report.baseline.run_id != str(baseline_id)
            or report.candidate.run_id != str(candidate_id)
        ):
            raise WireError("comparison_mismatch", 409, "Paired workload or provenance mismatch")
        return report

    return router
