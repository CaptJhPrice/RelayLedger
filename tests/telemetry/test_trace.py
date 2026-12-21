import json
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from lab.coordinator import RunRequest, Scenario
from lab.runner import free_ports, run_scenario
from relayledger.database import make_engine
from relayledger.profiles import ROOT, Profile
from relayledger.settings import Settings
from relayledger.telemetry import EventLog, heartbeat


def test_structured_log_redaction(tmp_path) -> None:
    logger = EventLog("worker", tmp_path)
    tenant, trace, job = uuid4(), uuid4(), uuid4()
    secret = "deadbeef" * 8
    try:
        logger.emit(
            "transport_observed",
            tenant_id=tenant,
            trace_id=trace,
            job_id=job,
            code=secret,
            status=503,
            elapsed_ms=37,
            generation=1,
        )
    finally:
        logger.close()
    raw = logger.path.read_text()
    row = json.loads(raw)
    assert row["code"] == "redacted"
    assert row["trace_id"] == str(trace) and row["job_id"] == str(job)
    assert row["status"] == 503 and row["elapsed_ms"] == 37
    assert secret not in raw and str(tenant) not in raw


@pytest.mark.asyncio
async def test_real_heartbeat_identity_staleness_and_platform_scope() -> None:
    profile = Profile("queue")
    owner, worker, api = (
        make_engine(profile, "migrator"),
        make_engine(profile, "worker"),
        make_engine(profile, "api"),
    )
    boot = uuid4()
    try:
        await heartbeat(worker, boot, 2, False)
        await heartbeat(worker, boot, 2, True)
        async with owner.begin() as db:
            row = (
                await db.execute(
                    text(
                        "SELECT concurrency,draining,rss_bytes FROM sender.workers WHERE boot_id=:boot"
                    ),
                    {"boot": boot},
                )
            ).one()
            assert row[0:2] == (2, True) and row[2] > 0
            platform = (
                await db.execute(
                    text("SELECT id FROM sender.principals WHERE login='queue-platform'")
                )
            ).scalar_one()
            viewer = (
                await db.execute(
                    text("SELECT id FROM sender.principals WHERE login='queue-a-viewer'")
                )
            ).scalar_one()
            await db.execute(
                text(
                    "UPDATE sender.workers SET heartbeat_at=clock_timestamp()-interval '16 seconds' WHERE boot_id=:boot"
                ),
                {"boot": boot},
            )
        async with api.connect() as db:
            row = (
                await db.execute(
                    text(
                        "SELECT stale FROM sender.platform_workers(:principal) WHERE boot_id=:boot"
                    ),
                    {"principal": platform, "boot": boot},
                )
            ).scalar_one()
            assert row is True
            assert (
                await db.execute(
                    text("SELECT count(*) FROM sender.platform_workers(:principal)"),
                    {"principal": viewer},
                )
            ).scalar_one() == 0
            with pytest.raises(SQLAlchemyError):
                await db.execute(text("SELECT * FROM sender.workers"))
    finally:
        async with owner.begin() as db:
            await db.execute(text("DELETE FROM sender.workers WHERE boot_id=:boot"), {"boot": boot})
        await api.dispose()
        await worker.dispose()
        await owner.dispose()


@pytest.mark.asyncio
async def test_actual_retry_trace_across_sender_worker_receiver() -> None:
    api_port, sink_port, proxy_port = free_ports()
    settings = Settings(
        profile="lab",
        lab_enabled=True,
        api_port=api_port,
        sink_port=sink_port,
        proxy_port=proxy_port,
    )
    report = await run_scenario(settings, uuid4(), RunRequest(scenario=Scenario.LOST_ACK))
    traces = {str(row["trace_id"]) for row in report["attempts"]}
    receipt = str(report["receipts"][0]["receipt_id"])
    event_ref = str(report["events"][0]["event_ref"])
    rows = []
    for file in (ROOT / "runs" / "logs").glob("*.jsonl"):
        for line in file.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if (
                row.get("trace_id") in traces
                or row.get("event_ref") == event_ref
                or row.get("receipt_id") == receipt
            ):
                rows.append(row)
    assert any(row["component"] == "sender" and row["kind"] == "event_accepted" for row in rows)
    for trace in traces:
        worker_kinds = {
            row["kind"]
            for row in rows
            if row.get("trace_id") == trace and row["component"] == "worker"
        }
        assert {"claimed", "transport_observed", "finalized"} <= worker_kinds
        assert any(
            row["component"] == "receiver"
            and row.get("trace_id") == trace
            and row.get("receipt_id") == receipt
            for row in rows
        )
    assert not any("raw_body" in row or "secret" in row or "password" in row for row in rows)
