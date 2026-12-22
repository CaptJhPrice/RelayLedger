"""Locally reconcile a controlled run using independent sender and receiver facts."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from lab.coordinator import (
    Action,
    BarrierStage,
    ChildRole,
    OwnedChildren,
    RunControl,
    RunRequest,
    RunState,
    Scenario,
    control_run,
    create_run,
    ensure_lab,
    finish_run,
    manifest_path,
    observe,
)
from receiver.auth import load_delivery_credential
from receiver.booking import commit_booking
from relayledger.credentials import load_credential, resolve_secret
from relayledger.database import make_engine
from relayledger.ingestion import accept_event
from relayledger.queue import claim_one
from relayledger.retry import decide
from relayledger.settings import Settings
from relayledger.signing import SignedHeaders, WireError, digest, parse_event, sign
from relayledger.worker.dispatch import delivery_client, dispatch
from relayledger.worker.finalize import finalize
from tools.producer import booking_bytes


def free_ports() -> tuple[int, int, int]:
    with socket.socket() as a, socket.socket() as b, socket.socket() as c:
        for probe in (a, b, c):
            probe.bind(("127.0.0.1", 0))
        return (a.getsockname()[1], b.getsockname()[1], c.getsockname()[1])


async def ready(client: httpx.AsyncClient, port: int, child: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if child.poll() is not None:
            raise RuntimeError("Owned service exited before readiness")
        try:
            if (await client.get(f"http://127.0.0.1:{port}/health/ready")).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        await asyncio.sleep(0.1)
    raise TimeoutError("Owned service readiness deadline")


async def evidence(
    evaluator: AsyncEngine, journal: AsyncEngine, run_id: UUID
) -> dict[str, list[dict[str, Any]]]:
    params = {"prefix": f"lab-{run_id.hex}%"}
    async with evaluator.connect() as connection:
        events = (
            (
                await connection.execute(
                    text("""
            SELECT id AS event_ref,external_event_id AS event_id,accepted_at
            FROM sender.events WHERE external_event_id LIKE :prefix ORDER BY accepted_at,id
        """),
                    params,
                )
            )
            .mappings()
            .all()
        )
        jobs = (
            (
                await connection.execute(
                    text("""
            SELECT j.id AS job_id,j.event_id AS event_ref,j.state,j.cycle,j.generation,
                j.total_attempts,j.receipt_id,j.last_error_code,j.row_version
            FROM sender.jobs j JOIN sender.events e ON (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
            WHERE e.external_event_id LIKE :prefix ORDER BY j.created_at,j.id
        """),
                    params,
                )
            )
            .mappings()
            .all()
        )
        attempts = (
            (
                await connection.execute(
                    text("""
            SELECT a.job_id,a.generation,a.cycle,a.ordinal,a.started_at,a.dispatched_at,
                   a.finished_at,a.classification,a.http_status,a.elapsed_ms,a.retry_due,a.outcome,
                   a.worker_id,a.trace_id
            FROM sender.attempts a JOIN sender.jobs j ON (a.tenant_id,a.job_id)=(j.tenant_id,j.id)
            JOIN sender.events e ON (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
            WHERE e.external_event_id LIKE :prefix ORDER BY a.started_at,a.generation
        """),
                    params,
                )
            )
            .mappings()
            .all()
        )
        receipts = (
            (
                await connection.execute(
                    text("""
            SELECT r.external_event_id AS event_id,r.receipt_id,b.id AS reservation_id,r.created_at
            FROM sink.receipts r JOIN sink.reservations b ON (r.tenant_id,r.receipt_id)=(b.tenant_id,b.receipt_id)
            WHERE r.external_event_id LIKE :prefix ORDER BY r.created_at
        """),
                    params,
                )
            )
            .mappings()
            .all()
        )
        observations = (
            (
                await connection.execute(
                    text("""
            SELECT o.receipt_id,o.duplicate,o.recorded_at FROM sink.observations o
            JOIN sink.receipts r ON (o.tenant_id,o.receipt_id)=(r.tenant_id,r.receipt_id)
            WHERE r.external_event_id LIKE :prefix ORDER BY o.id
        """),
                    params,
                )
            )
            .mappings()
            .all()
        )
    async with journal.connect() as connection:
        logs = (
            (
                await connection.execute(
                    text("""
            SELECT ordinal,kind,detail,recorded_at FROM lab.observations
            WHERE run_id=:run ORDER BY ordinal
        """),
                    {"run": run_id},
                )
            )
            .mappings()
            .all()
        )
    return {
        "events": [dict(row) for row in events],
        "jobs": [dict(row) for row in jobs],
        "attempts": [dict(row) for row in attempts],
        "receipts": [dict(row) for row in receipts],
        "receiver_observations": [dict(row) for row in observations],
        "journal": [dict(row) for row in logs],
    }


def json_default(value: object) -> str:
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    if isinstance(value, UUID):
        return str(value)
    raise TypeError("Unsupported report value")


def write_report(run_id: UUID, report: dict[str, object]) -> Path:
    directory = manifest_path(run_id).parent
    path = directory / "report.json"
    content = json.dumps(report, default=json_default, ensure_ascii=True, indent=2).encode()
    temp = path.with_suffix(".tmp")
    temp.write_bytes(content)
    os.replace(temp, path)
    (directory / "report.sha256").write_text(digest(content), encoding="ascii")
    return path


async def run_scenario(
    settings: Settings, owner: UUID, request: RunRequest, existing: RunState | None = None
) -> dict[str, object]:
    ensure_lab(settings)
    supported = {
        Scenario.LOST_ACK,
        Scenario.NETWORK_TIMEOUT,
        Scenario.OUTAGE,
        Scenario.SLOW_REPLY,
        Scenario.DUPLICATES,
        Scenario.RATE_LIMIT,
        Scenario.SERVER_ERROR,
        Scenario.INVALID_SIGNATURE,
        Scenario.CONFLICTING_ID,
        Scenario.RESTART,
        Scenario.RATE_LIMIT_RESTART,
        Scenario.CRASH_AFTER_CLAIM,
        Scenario.CRASH_AFTER_COMMIT,
        Scenario.LOST_ACK_CRASH,
        Scenario.LEASE_EXPIRY,
        Scenario.REPLAY_RACE,
        Scenario.ATOMICITY,
        Scenario.TENANT_CONTENTION,
    }
    if request.scenario not in supported:
        raise ValueError("Scenario requires the dedicated barrier check")
    journal = make_engine(settings.database, "lab")
    evaluator = make_engine(settings.database, "evaluator")
    run = existing
    children = None
    complete = False
    report: dict[str, object] = {}
    try:
        async with evaluator.connect() as connection:
            active = (
                await connection.execute(
                    text(
                        "SELECT count(*) FROM sender.jobs WHERE state IN ('ready','retry_wait','leased')"
                    )
                )
            ).scalar_one()
        if active:
            raise RuntimeError("Lab contains unresolved prior work; recover owned run first")
        if run is None:
            run = await create_run(settings, journal, owner, request)
        elif run.owner_id != owner or run.scenario != request.scenario or run.seed != request.seed:
            raise ValueError("Run identity mismatch")
        run = await control_run(
            settings,
            journal,
            run.run_id,
            owner,
            RunControl(action=Action.START, expected_version=run.control_version),
        )
        children = OwnedChildren(settings, run.run_id)
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=5) as client:
            receiver = await asyncio.to_thread(children.launch, ChildRole.RECEIVER)
            sender = await asyncio.to_thread(children.launch, ChildRole.SENDER)
            await ready(client, settings.sink_port, receiver)
            await ready(client, settings.api_port, sender)
            proxy_child = await asyncio.to_thread(children.launch, ChildRole.PROXY)
            # A socket readiness poll never submits an actual delivery.
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if proxy_child.poll() is not None:
                    raise RuntimeError("Owned proxy exited before readiness")
                try:
                    _, writer = await asyncio.open_connection("127.0.0.1", settings.proxy_port)
                    writer.close()
                    await writer.wait_closed()
                    break
                except OSError:
                    await asyncio.sleep(0.1)
            else:
                raise TimeoutError("Proxy readiness deadline")
            event_id = f"lab-{run.run_id.hex}"
            body = booking_bytes(event_id)
            path = "/api/v1/events"
            url = f"http://127.0.0.1:{settings.api_port}{path}"

            def headers(payload: bytes, tenant: str = "a") -> dict[str, str]:
                return {
                    "Content-Type": "application/json",
                    **sign(
                        resolve_secret(settings.database, f"lab-{tenant}-ingest"),
                        "ingest",
                        "POST",
                        path,
                        f"lab-{tenant}-ingest",
                        payload,
                    ),
                }

            await observe(journal, run.run_id, "producer_submitted", {"event_id": event_id})
            if request.scenario == Scenario.ATOMICITY:
                api = make_engine(settings.database, "api")
                sink = make_engine(settings.database, "sink")

                def injected() -> None:
                    raise RuntimeError("controlled rollback barrier")

                try:
                    async with api.begin() as connection:
                        ingest_credential = await load_credential(connection, "lab-a-ingest")
                    transport_nonce = SignedHeaders(
                        ingest_credential.key_id, int(time.time()), UUID(int=1).hex, "controlled"
                    )
                    try:
                        await accept_event(
                            api,
                            ingest_credential,
                            transport_nonce,
                            body,
                            parse_event(body),
                            run.run_id,
                            after_event_insert=injected,
                        )
                    except RuntimeError as error:
                        if str(error) != "controlled rollback barrier":
                            raise
                    else:
                        raise RuntimeError("Ingestion rollback barrier not reached")
                    async with sink.begin() as connection:
                        sink_credential = await load_delivery_credential(
                            connection, "lab-a-deliver"
                        )
                    sink_nonce = SignedHeaders(
                        sink_credential.key_id, int(time.time()), UUID(int=2).hex, "controlled"
                    )
                    try:
                        await commit_booking(
                            sink,
                            sink_credential,
                            sink_nonce,
                            body,
                            parse_event(body),
                            after_receipt_insert=injected,
                        )
                    except RuntimeError as error:
                        if str(error) != "controlled rollback barrier":
                            raise
                    else:
                        raise RuntimeError("Receiver rollback barrier not reached")
                    check = await evidence(evaluator, journal, run.run_id)
                    if check["events"] or check["receipts"]:
                        raise RuntimeError("Partial durable effect after rollback")
                    await observe(
                        journal, run.run_id, "atomic_rollback", {"events": 0, "reservations": 0}
                    )
                finally:
                    await sink.dispose()
                    await api.dispose()

            if request.scenario == Scenario.INVALID_SIGNATURE:
                bad = await client.post(url, headers=headers(body), content=body + b" ")
                if bad.status_code != 401:
                    raise RuntimeError("Tampered input not rejected")
                await observe(journal, run.run_id, "invalid_signature_rejected", {"status": 401})
            if request.scenario == Scenario.DUPLICATES:
                responses = await asyncio.gather(
                    *(client.post(url, headers=headers(body), content=body) for _ in range(2))
                )
                if sorted(response.status_code for response in responses) != [200, 202]:
                    raise RuntimeError("Duplicate contract mismatch")
                first = next(response for response in responses if response.status_code == 202)
                await observe(journal, run.run_id, "producer_duplicate", {"status": 200})
            else:
                first = await client.post(url, headers=headers(body), content=body)
            if first.status_code != 202:
                raise RuntimeError("New event acceptance failed")
            event_ref = first.json()["event_ref"]
            expected_count = 1
            if request.scenario == Scenario.TENANT_CONTENTION:
                for index in range(1, 5):
                    extra = booking_bytes(f"{event_id}-a{index}")
                    accepted = await client.post(url, headers=headers(extra), content=extra)
                    if accepted.status_code != 202:
                        raise RuntimeError("Noisy tenant acceptance failed")
                barrier = await asyncio.to_thread(children.launch_barrier, BarrierStage.CLAIM)
                if await asyncio.to_thread(barrier.wait, timeout=12) != 17:
                    raise RuntimeError("Contention crash barrier absent")
                await observe(
                    journal, run.run_id, "worker_crashed", {"stage": "claim", "exit_code": 17}
                )
                quiet = booking_bytes(f"{event_id}-b")
                accepted = await client.post(url, headers=headers(quiet, "b"), content=quiet)
                if accepted.status_code != 202:
                    raise RuntimeError("Quiet tenant acceptance failed")
                expected_count = 6

            initial = await evidence(evaluator, journal, run.run_id)
            if len(initial["events"]) != expected_count or len(initial["jobs"]) != expected_count:
                raise RuntimeError("Durable acceptance reconciliation failed")
            await observe(
                journal,
                run.run_id,
                "acceptance_committed",
                {"event_ref": event_ref, "jobs": expected_count},
            )
            if request.scenario == Scenario.CONFLICTING_ID:
                conflict = body + b" "
                rejected = await client.post(url, headers=headers(conflict), content=conflict)
                if rejected.status_code != 409:
                    raise RuntimeError("Conflicting bytes not rejected")
                await observe(journal, run.run_id, "conflict_rejected", {"status": 409})
            if request.scenario == Scenario.OUTAGE:
                await asyncio.to_thread(children.stop, ChildRole.RECEIVER)
                await observe(journal, run.run_id, "receiver_stopped", {"owned": True})
            if request.scenario == Scenario.RESTART:
                await asyncio.to_thread(children.stop, ChildRole.SENDER)
                sender = await asyncio.to_thread(children.launch, ChildRole.SENDER)
                await ready(client, settings.api_port, sender)
                await observe(journal, run.run_id, "sender_restarted", {"owned": True})
            barriers = {
                Scenario.CRASH_AFTER_CLAIM: BarrierStage.CLAIM,
                Scenario.CRASH_AFTER_COMMIT: BarrierStage.COMMIT,
                Scenario.LOST_ACK_CRASH: BarrierStage.LOST_ACK,
            }
            if request.scenario in barriers:
                barrier = await asyncio.to_thread(
                    children.launch_barrier, barriers[request.scenario]
                )
                code = await asyncio.to_thread(barrier.wait, timeout=12)
                if code != 17:
                    raise RuntimeError("Controlled crash barrier not reached")
                await observe(
                    journal,
                    run.run_id,
                    "worker_crashed",
                    {"stage": barriers[request.scenario].value, "exit_code": code},
                )
            delayed_claim = None
            delayed_observation = None
            if request.scenario == Scenario.LEASE_EXPIRY:
                old_worker = make_engine(settings.database, "worker")
                try:
                    delayed_claim = await claim_one(old_worker, uuid4(), lease_seconds=3)
                    if delayed_claim is None:
                        raise RuntimeError("Delayed claim unavailable")
                    async with delivery_client(1) as delivery:
                        delayed_observation = await dispatch(
                            old_worker, delivery, settings, delayed_claim
                        )
                    if delayed_observation.receipt is None:
                        raise RuntimeError("Delayed receipt unavailable")
                    await observe(
                        journal,
                        run.run_id,
                        "delayed_finalize",
                        {"generation": delayed_claim.generation},
                    )
                finally:
                    await old_worker.dispose()
            await asyncio.to_thread(children.launch, ChildRole.WORKER)
            deadline = time.monotonic() + request.timeout_seconds
            restarted = False
            replayed = False
            while time.monotonic() < deadline:
                facts = await evidence(evaluator, journal, run.run_id)
                jobs = facts["jobs"]
                attempts = facts["attempts"]
                if jobs and all(job["state"] == "delivered" for job in jobs):
                    break
                if jobs and any(job["state"] == "dead" for job in jobs):
                    if request.scenario != Scenario.REPLAY_RACE or replayed:
                        raise RuntimeError("Run reached dead letter")
                    credentials = json.loads(
                        settings.database.credential_path.with_suffix(".console.json").read_text()
                    )
                    origin = {"Origin": f"http://127.0.0.1:{settings.api_port}"}
                    login = await client.post(
                        f"http://127.0.0.1:{settings.api_port}/api/v1/auth/login",
                        headers=origin,
                        json={"login": "lab-a-operator", "password": credentials["lab-a-operator"]},
                    )
                    if login.status_code != 200:
                        raise RuntimeError("Lab operator login failed")
                    tenant = login.json()["memberships"][0]["tenant_id"]
                    replay_headers = {
                        **origin,
                        "X-RL-CSRF": client.cookies.get("rl_csrf") or "",
                        "Idempotency-Key": str(uuid4()),
                    }
                    replay_url = f"http://127.0.0.1:{settings.api_port}/api/v1/jobs/{jobs[0]['job_id']}/replay"
                    replay_body = {
                        "reason": "synthetic outage recovery",
                        "expected_version": jobs[0]["row_version"],
                    }
                    responses = await asyncio.gather(
                        *(
                            client.post(
                                replay_url,
                                params={"tenant_id": tenant},
                                headers=replay_headers,
                                json=replay_body,
                            )
                            for _ in range(2)
                        )
                    )
                    if (
                        any(item.status_code != 202 for item in responses)
                        or responses[0].json() != responses[1].json()
                    ):
                        raise RuntimeError("Replay race outcome mismatch")
                    await observe(
                        journal,
                        run.run_id,
                        "replay_committed",
                        {
                            "audit_id": responses[0].json()["audit_id"],
                            "cycle": responses[0].json()["cycle"],
                        },
                    )
                    replayed = True

                if (
                    request.scenario == Scenario.OUTAGE
                    and attempts
                    and attempts[0]["finished_at"]
                    and not restarted
                ):
                    receiver = await asyncio.to_thread(children.launch, ChildRole.RECEIVER)
                    await ready(client, settings.sink_port, receiver)
                    await observe(journal, run.run_id, "receiver_restarted", {"owned": True})
                    restarted = True
                if (
                    request.scenario == Scenario.RATE_LIMIT_RESTART
                    and attempts
                    and attempts[0]["retry_due"]
                    and not restarted
                ):
                    await asyncio.to_thread(children.stop, ChildRole.WORKER)
                    await asyncio.to_thread(children.stop, ChildRole.SENDER)
                    sender = await asyncio.to_thread(children.launch, ChildRole.SENDER)
                    await ready(client, settings.api_port, sender)
                    await asyncio.to_thread(children.launch, ChildRole.WORKER)
                    await observe(journal, run.run_id, "retry_restart", {"owned": True})
                    restarted = True
                await asyncio.sleep(0.15)
            else:
                raise TimeoutError("Controlled run delivery deadline")
            if delayed_claim is not None and delayed_observation is not None:
                old_worker = make_engine(settings.database, "worker")
                try:
                    if await finalize(
                        old_worker,
                        delayed_claim,
                        delayed_observation,
                        decide(delayed_observation, 1),
                    ):
                        raise RuntimeError("Expired worker incorrectly finalized")
                    await observe(
                        journal,
                        run.run_id,
                        "stale_ack_rejected",
                        {"generation": delayed_claim.generation},
                    )
                finally:
                    await old_worker.dispose()
            if (
                len(facts["receipts"]) != expected_count
                or len(facts["events"]) != expected_count
                or len(facts["jobs"]) != expected_count
            ):
                raise RuntimeError("Independent effect count mismatch")
            if request.scenario in (Scenario.LOST_ACK, Scenario.LOST_ACK_CRASH):
                kinds = [row["kind"] for row in facts["journal"]]
                if (
                    kinds.count("proxy_drop") != 1
                    or len(facts["attempts"]) != 2
                    or not facts["receiver_observations"][-1]["duplicate"]
                ):
                    raise RuntimeError("Lost ACK causal evidence mismatch")
            if request.scenario in (Scenario.RATE_LIMIT, Scenario.RATE_LIMIT_RESTART):
                if len(facts["attempts"]) < 2 or facts["attempts"][0]["http_status"] != 429:
                    raise RuntimeError("429 trigger absent")
                if facts["attempts"][1]["started_at"] < facts["attempts"][0]["retry_due"]:
                    raise RuntimeError("Retry before recorded deadline")
            if request.scenario == Scenario.TENANT_CONTENTION:
                quiet_ref = next(
                    row["event_ref"] for row in facts["events"] if row["event_id"].endswith("-b")
                )
                quiet_job = next(
                    row["job_id"] for row in facts["jobs"] if row["event_ref"] == quiet_ref
                )
                first_three = [row["job_id"] for row in facts["attempts"][:3]]
                if quiet_job not in first_three:
                    raise RuntimeError("Quiet tenant did not progress")
                await observe(
                    journal, run.run_id, "quiet_tenant_progress", {"among_first_three": True}
                )
            await observe(
                journal,
                run.run_id,
                "reconciled",
                {"reservations": len(facts["receipts"]), "attempts": len(facts["attempts"])},
            )
            facts = await evidence(evaluator, journal, run.run_id)
            report = {
                "schema_version": 1,
                "run_id": str(run.run_id),
                "scenario": request.scenario.value,
                "seed": request.seed,
                "status": "completed",
                "manifest_hash": run.manifest_hash,
                **facts,
            }
            write_report(run.run_id, report)
            complete = True
    except (
        RuntimeError,
        TimeoutError,
        WireError,
        SQLAlchemyError,
        httpx.HTTPError,
        OSError,
        asyncio.CancelledError,
    ) as error:
        if run is not None:
            try:
                partial = await evidence(evaluator, journal, run.run_id)
                write_report(
                    run.run_id,
                    {
                        "schema_version": 1,
                        "run_id": str(run.run_id),
                        "scenario": request.scenario.value,
                        "seed": request.seed,
                        "status": "failed",
                        "manifest_hash": run.manifest_hash,
                        "failure_code": type(error).__name__,
                        **partial,
                    },
                )
            except (SQLAlchemyError, OSError):
                # Durable run state still records failure if report storage is unavailable.
                pass
        raise
    finally:
        try:
            if children is not None:
                await asyncio.to_thread(children.close)
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            complete = False
            if run is not None and report:
                report["status"] = "failed"
                report["failure_code"] = "teardown_failed"
                write_report(run.run_id, report)
            raise
        finally:
            try:
                if run is not None:
                    await finish_run(journal, run.run_id, owner, complete)
            finally:
                await evaluator.dispose()
                await journal.dispose()
    return report
