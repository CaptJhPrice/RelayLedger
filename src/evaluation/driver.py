"""Run bounded paired workloads through actual isolated sender, worker and receiver processes."""

from __future__ import annotations

import asyncio
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import psutil
import psycopg
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from evaluation.artifacts import CsvLog, atomic_json, now, provenance, snapshot
from evaluation.coordination import cancel_path
from evaluation.manifest import Identity, Submission, Workload, canonical
from evaluation.namespace import Namespace, disable, provision
from evaluation.proxy import Allowed, EvaluationProxy
from lab.runner import free_ports, ready
from relayledger.credentials import resolve_secret
from relayledger.database import make_engine, verify_profile
from relayledger.processes import owned_descendants, stop_owned_process
from relayledger.profiles import ROOT, Profile
from relayledger.signing import digest, sign
from tools.producer import booking_bytes


@dataclass
class Child:
    role: str
    process: subprocess.Popen[bytes]


def spawn(profile: Profile, role: str, module: str, *args: str) -> Child:
    return Child(
        role,
        subprocess.Popen(
            [sys.executable, "-m", module, "--profile", profile.name, *args],
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        ),
    )


async def counts(engine: AsyncEngine, tenant: UUID) -> dict[str, int]:
    async with engine.connect() as connection:
        row = (
            (
                await connection.execute(
                    text("""
            SELECT count(*) FILTER(WHERE state IN ('ready','retry_wait') AND available_at<=statement_timestamp()) AS due,
              count(*) FILTER(WHERE state IN ('ready','retry_wait') AND available_at>statement_timestamp()) AS delayed,
              count(*) FILTER(WHERE state='leased') AS leased,
              count(*) FILTER(WHERE state='dead') AS dead,
              count(*) FILTER(WHERE state='delivered') AS delivered
            FROM sender.jobs WHERE tenant_id=:tenant
        """),
                    {"tenant": tenant},
                )
            )
            .mappings()
            .one()
        )
        return dict(row)


def active(row: dict[str, int]) -> int:
    return row["due"] + row["delayed"] + row["leased"]


class Guard:
    def __init__(self) -> None:
        self.reason: str | None = None
        self.stop = asyncio.Event()


def resources(children: list[Child]) -> dict[str, float]:
    result: dict[str, float] = {}
    groups = {"driver": [psutil.Process()], "sender": [], "receiver": [], "worker": []}
    for child in children:
        if child.process.poll() is None:
            try:
                groups[child.role].extend(
                    [psutil.Process(child.process.pid), *owned_descendants(child.process)]
                )
            except psutil.NoSuchProcess:
                pass
    for role, processes in groups.items():
        rss = cpu = 0.0
        for process in processes:
            try:
                times = process.cpu_times()
                cpu += times.user + times.system
                rss += process.memory_info().rss / 1048576
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        result[f"{role}_cpu_s"] = round(cpu, 4)
        result[f"{role}_rss_mib"] = round(rss, 3)
    return result


async def sample(
    engine: AsyncEngine,
    tenant: UUID,
    children: list[Child],
    start: float,
    guard: Guard,
    log: CsvLog,
    submissions: CsvLog,
    directory: Path,
    pair_id: UUID,
    total: int,
) -> None:
    pressure = 0
    psutil.cpu_percent()
    while not guard.stop.is_set():
        queue = await counts(engine, tenant)
        async with engine.connect() as db:
            blocked = (
                await db.execute(
                    text("""
                SELECT count(DISTINCT a.pid) FROM pg_stat_activity a JOIN pg_locks l ON a.pid=l.pid
                WHERE a.datname=current_database() AND NOT l.granted
            """)
                )
            ).scalar_one()
        observed = resources(children)
        available = psutil.virtual_memory().available / 1048576
        rss = sum(value for name, value in observed.items() if name.endswith("_rss_mib"))
        log.write(
            {
                "elapsed_s": round(time.monotonic() - start, 3),
                "observed_at": now(),
                **queue,
                "active": active(queue),
                "blocked_count": blocked,
                "host_cpu_percent": psutil.cpu_percent(),
                "available_mib": round(available, 3),
                "app_rss_mib": round(rss, 3),
                **observed,
            }
        )
        atomic_json(
            directory / "progress.json",
            {
                "submitted": submissions.count,
                "total": total,
                "elapsed_seconds": round(time.monotonic() - start, 3),
                "observed_at": now(),
                **queue,
            },
        )
        if cancel_path(pair_id).is_file():
            guard.reason = "cancel_requested"
        if available < 1024 or rss > 6144:
            pressure += 1
        else:
            pressure = 0
        if pressure >= 3:
            guard.reason = "resource_pressure"
        if any(child.process.poll() is not None for child in children):
            guard.reason = "owned_process_exited"
        try:
            await asyncio.wait_for(guard.stop.wait(), 1)
        except TimeoutError:
            pass


SUBMISSION_COLUMNS = (
    "ordinal",
    "event_id",
    "scheduled_us",
    "actual_start_us",
    "drift_us",
    "status_code",
    "event_ref",
    "elapsed_ms",
    "error_code",
)
SAMPLE_COLUMNS = (
    "elapsed_s",
    "observed_at",
    "due",
    "delayed",
    "leased",
    "dead",
    "delivered",
    "active",
    "blocked_count",
    "host_cpu_percent",
    "available_mib",
    "app_rss_mib",
    "driver_cpu_s",
    "driver_rss_mib",
    "sender_cpu_s",
    "sender_rss_mib",
    "receiver_cpu_s",
    "receiver_rss_mib",
    "worker_cpu_s",
    "worker_rss_mib",
)


async def submit(
    client: httpx.AsyncClient,
    port: int,
    key: str,
    secret: bytes,
    plan: Submission,
    start: float,
    log: CsvLog,
) -> None:
    actual = round((time.monotonic() - start) * 1000000)
    body = booking_bytes(plan.event_id)
    path = "/api/v1/events"
    status = None
    ref = ""
    error = ""
    try:
        response = await client.post(
            f"http://127.0.0.1:{port}{path}",
            content=body,
            headers={
                "Content-Type": "application/json",
                **sign(secret, "ingest", "POST", path, key, body),
            },
        )
        status = response.status_code
        payload = response.json()
        if status in (200, 202):
            ref = str(payload["event_ref"])
        else:
            error = str(payload.get("code", "rejected"))[:64]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        error = type(exc).__name__
    log.write(
        {
            "ordinal": plan.ordinal,
            "event_id": plan.event_id,
            "scheduled_us": plan.scheduled_us,
            "actual_start_us": actual,
            "drift_us": actual - plan.scheduled_us,
            "status_code": status,
            "event_ref": ref,
            "elapsed_ms": round((time.monotonic() - start) * 1000 - actual / 1000, 3),
            "error_code": error,
        }
    )


async def send_all(
    client: httpx.AsyncClient,
    profile: Profile,
    port: int,
    namespace: Namespace,
    plans: list[Submission],
    concurrency: int,
    start: float,
    guard: Guard,
    log: CsvLog,
) -> int:
    secret = resolve_secret(profile, namespace.ingest_key)
    tasks: set[asyncio.Task[None]] = set()
    sent = 0
    try:
        for plan in plans:
            if guard.reason:
                break
            await asyncio.sleep(max(0, start + plan.scheduled_us / 1000000 - time.monotonic()))
            if len(tasks) >= concurrency:
                done, tasks = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
            if guard.reason:
                break
            tasks.add(
                asyncio.create_task(
                    submit(client, port, namespace.ingest_key, secret, plan, start, log)
                )
            )
            sent += 1
    finally:
        if tasks:
            await asyncio.gather(*tasks)
    return sent


async def drain(engine: AsyncEngine, tenant: UUID, deadline: float, guard: Guard) -> dict[str, int]:
    row = await counts(engine, tenant)
    while active(row) and time.monotonic() < deadline and not guard.reason:
        await asyncio.sleep(0.25)
        row = await counts(engine, tenant)
    return row


async def run_lane(
    profile_name: str, workload: Workload, pair_id: UUID, run_id: UUID | None = None
) -> Path:
    if profile_name not in ("baseline", "candidate"):
        raise ValueError("Dedicated benchmark profile required")
    profile = Profile(profile_name)
    run_id = run_id or uuid4()
    directory = ROOT / "runs" / "evaluation" / str(run_id)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "workload.json").write_bytes(canonical(workload))
    atomic_json(
        directory / "status.json",
        {"run_id": str(run_id), "status": "preparing", "updated_at": now()},
    )
    evaluator = make_engine(profile, "evaluator")
    children: list[Child] = []
    proxy = None
    measured = None
    warm = None
    sample_task = None
    guard = Guard()
    logs = []
    status = "failed"
    failure = None
    result: dict[str, object] = {
        "run_id": str(run_id),
        "pair_id": str(pair_id),
        "profile": profile_name,
        "workload_sha256": workload.sha256,
        "started_at": None,
    }
    try:
        if not await verify_profile(evaluator, profile):
            raise RuntimeError("Unexpected evaluation database marker")
        async with evaluator.connect() as db:
            prior = (
                await db.execute(
                    text("""
                SELECT count(*) FROM sender.jobs j JOIN sender.tenants t ON j.tenant_id=t.id
                WHERE t.state='active' AND j.state IN ('ready','retry_wait','leased')
            """)
                )
            ).scalar_one()
        if prior:
            raise RuntimeError("Unresolved active prior evaluation jobs")
        config = workload.config
        measured = provision(profile, config.workers * config.slots, run_id)
        warm = provision(profile, config.workers * config.slots, run_id, warmup=True)
        manifest = {
            "schema_version": 1,
            "run_id": str(run_id),
            "pair_id": str(pair_id),
            "profile": profile_name,
            "variant": "same sender + naive receiver"
            if profile_name == "baseline"
            else "RelayLedger candidate",
            "tenant_id": str(measured.tenant_id),
            "warmup_tenant_id": str(warm.tenant_id),
            "workload_sha256": workload.sha256,
            "config": config.model_dump(mode="json"),
            "assigned_losses": workload.assigned_losses,
            "created_at": now(),
            **provenance(profile),
        }
        atomic_json(directory / "manifest.json", manifest)
        api_port, sink_port, proxy_port = free_ports()
        warm_identities = [
            Identity(
                event_id=f"warm-{run_id.hex[:12]}-{index:02d}",
                booking_ref=f"B-warm-{run_id.hex[:12]}-{index:02d}",
                payload_sha256=digest(booking_bytes(f"warm-{run_id.hex[:12]}-{index:02d}")),
                lose_first_reply=False,
                delay_ms=config.delay_ms,
            )
            for index in range(10)
        ]
        allowed = {
            identity.event_id: Allowed(identity, measured, True) for identity in workload.identities
        }
        allowed.update(
            {identity.event_id: Allowed(identity, warm, False) for identity in warm_identities}
        )
        proxy = EvaluationProxy(
            profile_name,
            proxy_port,
            sink_port,
            allowed,
            evaluator,
            directory / "proxy.csv",
            config.workers * config.slots,
        )
        await proxy.start()
        receiver = spawn(
            profile,
            "receiver",
            "tools.evaluation_receiver" if profile_name == "baseline" else "tools.receiver",
            "--port",
            str(sink_port),
        )
        children.append(receiver)
        sender = spawn(profile, "sender", "tools.server", "--port", str(api_port))
        children.append(sender)
        async with httpx.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            timeout=6,
            limits=httpx.Limits(
                max_connections=config.concurrency, max_keepalive_connections=config.concurrency
            ),
        ) as client:
            await ready(client, sink_port, receiver.process)
            await ready(client, api_port, sender.process)
            for _ in range(config.workers):
                children.append(
                    spawn(
                        profile,
                        "worker",
                        "tools.worker",
                        "--lab",
                        "--sink-port",
                        str(sink_port),
                        "--proxy-port",
                        str(proxy_port),
                        "--concurrency",
                        str(config.slots),
                    )
                )
            result["warmup_started_at"] = now()
            warm_log = CsvLog(directory / "warmup.csv", SUBMISSION_COLUMNS)
            logs.append(warm_log)
            warm_plans = [
                Submission(
                    ordinal=index + 1,
                    event_id=identity.event_id,
                    scheduled_us=round(index * 1000000 / config.rate),
                )
                for index, identity in enumerate(warm_identities)
            ]
            await send_all(
                client,
                profile,
                api_port,
                warm,
                warm_plans,
                config.concurrency,
                time.monotonic(),
                guard,
                warm_log,
            )
            warm_state = await drain(evaluator, warm.tenant_id, time.monotonic() + 30, guard)
            if warm_state["delivered"] != len(warm_plans) or active(warm_state):
                raise RuntimeError("Warmup could not reconcile")
            disable(profile, warm)
            if cancel_path(pair_id).is_file():
                guard.reason = "cancel_requested"
                raise RuntimeError("Evaluation cancelled")
            result["warmup_delivered"] = warm_state["delivered"]
            result["warmup_finished_at"] = now()
            submission_log = CsvLog(directory / "submissions.csv", SUBMISSION_COLUMNS)
            sample_log = CsvLog(directory / "samples.csv", SAMPLE_COLUMNS)
            logs.extend((submission_log, sample_log))
            started = time.monotonic()
            result["started_at"] = now()
            atomic_json(
                directory / "status.json",
                {"run_id": str(run_id), "status": "running", "updated_at": now()},
            )
            sample_task = asyncio.create_task(
                sample(
                    evaluator,
                    measured.tenant_id,
                    children,
                    started,
                    guard,
                    sample_log,
                    submission_log,
                    directory,
                    pair_id,
                    len(workload.submissions),
                )
            )

            def sample_finished(task: asyncio.Task[None]) -> None:
                if not task.cancelled() and task.exception() is not None:
                    guard.reason = "sampling_failed"

            sample_task.add_done_callback(sample_finished)
            sent = await send_all(
                client,
                profile,
                api_port,
                measured,
                workload.submissions,
                config.concurrency,
                started,
                guard,
                submission_log,
            )
            submitted = time.monotonic()
            result["submission_finished_at"] = now()
            result["submitted"] = sent
            result["submission_seconds"] = submitted - started
            row = await drain(
                evaluator, measured.tenant_id, submitted + config.drain_seconds, guard
            )
            finished = time.monotonic()
            result.update(
                elapsed_seconds=finished - started,
                drain_seconds=finished - submitted,
                cutoff_counts=row,
                finished_at=now(),
            )
            status = (
                "completed"
                if sent == len(workload.submissions) and not active(row) and not guard.reason
                else "incomplete"
            )
            failure = guard.reason or ("drain_deadline" if status == "incomplete" else None)
    except asyncio.CancelledError:
        status = "interrupted"
        failure = "cancelled"
        raise
    except (
        RuntimeError,
        OSError,
        ValueError,
        TimeoutError,
        httpx.HTTPError,
        SQLAlchemyError,
        psycopg.Error,
        subprocess.SubprocessError,
    ) as error:
        failure = guard.reason or type(error).__name__
    finally:
        guard.stop.set()
        if sample_task:
            await asyncio.gather(sample_task, return_exceptions=True)
            if not sample_task.cancelled() and sample_task.exception() is not None:
                status = "incomplete"
                failure = "sampling_failed"
        teardown = []
        for namespace in (measured, warm):
            if namespace:
                try:
                    disable(profile, namespace)
                except (psycopg.Error, ValueError, OSError):
                    teardown.append("namespace_disable")
        for child in reversed(children):
            try:
                await asyncio.to_thread(stop_owned_process, child.process)
            except (RuntimeError, OSError, subprocess.SubprocessError):
                teardown.append(child.role)
        if proxy:
            await proxy.close()
        for log in logs:
            log.close()
        await evaluator.dispose()
        if measured:
            try:
                result["snapshot_counts"] = await asyncio.to_thread(
                    snapshot, profile, measured.tenant_id, directory
                )
                result["snapshot_at"] = now()
            except (psycopg.Error, OSError, ValueError):
                status = "failed"
                failure = "snapshot_failed"
        if teardown:
            status = "failed"
            failure = "teardown_failed"
            result["teardown_failures"] = teardown
        result.update(status=status, failure_code=failure)
        atomic_json(directory / "execution.json", result)
        atomic_json(
            directory / "status.json",
            {"run_id": str(run_id), "status": status, "updated_at": now(), "failure_code": failure},
        )
    return directory
