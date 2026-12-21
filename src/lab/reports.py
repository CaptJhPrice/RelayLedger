"""Reconcile actual completed lab reports and verify matrix provenance."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from lab.coordinator import Scenario, manifest_path
from relayledger.profiles import ROOT, Profile
from relayledger.signing import digest

ROOT_RUNS = ROOT / "runs" / "lab"
INDEX = ROOT_RUNS / "matrix.json"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def scenario_key(scenario: Scenario, seed: int) -> str:
    return (
        f"{scenario.value}_{'even' if seed % 2 == 0 else 'odd'}"
        if scenario == Scenario.SLOW_REPLY
        else scenario.value
    )


def expected_keys() -> set[str]:
    return {scenario.value for scenario in Scenario if scenario != Scenario.SLOW_REPLY} | {
        "slow_reply_even",
        "slow_reply_odd",
    }


def validate_report(run_id: UUID) -> dict[str, Any]:
    manifest_file = manifest_path(run_id)
    report_file = manifest_file.parent / "report.json"
    content = report_file.read_bytes()
    report = json.loads(content)
    manifest_content = manifest_file.read_bytes()
    manifest = json.loads(manifest_content)
    require(
        report["run_id"] == str(run_id) and manifest["run_id"] == str(run_id),
        "Run identity mismatch",
    )
    require(report["manifest_hash"] == digest(manifest_content), "Manifest checksum mismatch")
    require(
        report_file.with_suffix(".sha256").read_text().strip() == digest(content),
        "Report checksum mismatch",
    )
    scenario = Scenario(report["scenario"])
    require(
        report["status"] == "completed"
        and manifest["scenario"] == scenario.value
        and manifest["seed"] == report["seed"],
        "Manifest/report state mismatch",
    )
    events, jobs, attempts, receipts = (
        report["events"],
        report["jobs"],
        report["attempts"],
        report["receipts"],
    )
    expected = 6 if scenario == Scenario.TENANT_CONTENTION else 1
    require(
        len(events) == len(jobs) == len(receipts) == expected, "Independent effect count mismatch"
    )
    require(
        all(job["state"] == "delivered" and job["receipt_id"] for job in jobs), "Unfinished job"
    )
    require(
        len({row["reservation_id"] for row in receipts}) == expected, "Repeated reservation IDs"
    )
    require(
        {row["event_id"] for row in events} == {row["event_id"] for row in receipts},
        "Business identities mismatch",
    )
    require(sum(job["total_attempts"] for job in jobs) == len(attempts), "Attempt total mismatch")
    require(
        len({(row["job_id"], row["generation"]) for row in attempts}) == len(attempts),
        "Repeated attempt generation",
    )
    receipt_by_event = {row["event_id"]: row["receipt_id"] for row in receipts}
    event_by_ref = {row["event_ref"]: row["event_id"] for row in events}
    require(
        all(job["receipt_id"] == receipt_by_event[event_by_ref[job["event_ref"]]] for job in jobs),
        "Sender receipt reference mismatch",
    )
    kinds = [row["kind"] for row in report["journal"]]
    outcomes = [row["outcome"] for row in attempts]
    statuses = [row["http_status"] for row in attempts]
    required = {
        Scenario.NETWORK_TIMEOUT: "timeout_before_forward",
        Scenario.CRASH_AFTER_CLAIM: "worker_crashed",
        Scenario.CRASH_AFTER_COMMIT: "worker_crashed",
        Scenario.OUTAGE: "receiver_restarted",
        Scenario.SLOW_REPLY: "slow_reply",
        Scenario.DUPLICATES: "producer_duplicate",
        Scenario.RATE_LIMIT: "proxy_429",
        Scenario.SERVER_ERROR: "proxy_status",
        Scenario.LEASE_EXPIRY: "stale_ack_rejected",
        Scenario.INVALID_SIGNATURE: "invalid_signature_rejected",
        Scenario.CONFLICTING_ID: "conflict_rejected",
        Scenario.RESTART: "sender_restarted",
        Scenario.ATOMICITY: "atomic_rollback",
        Scenario.REPLAY_RACE: "replay_committed",
        Scenario.TENANT_CONTENTION: "quiet_tenant_progress",
        Scenario.RATE_LIMIT_RESTART: "retry_restart",
    }
    if scenario in required:
        require(required[scenario] in kinds, f"Fault trigger absent: {scenario.value}")
    if scenario in (Scenario.LOST_ACK, Scenario.LOST_ACK_CRASH):
        require(kinds.count("proxy_drop") == 1 and len(attempts) == 2, "Lost ACK schedule mismatch")
        require(
            kinds.index("receiver_commit") < kinds.index("proxy_drop"),
            "Receiver proof after response drop",
        )
        require(
            report["receiver_observations"][-1]["duplicate"], "Duplicate receipt observation absent"
        )
    if scenario in (
        Scenario.CRASH_AFTER_CLAIM,
        Scenario.CRASH_AFTER_COMMIT,
        Scenario.LOST_ACK_CRASH,
    ):
        require(
            "unknown" in outcomes and "worker_crashed" in kinds, "Crash recovery evidence absent"
        )
    if scenario in (Scenario.RATE_LIMIT, Scenario.RATE_LIMIT_RESTART):
        require(statuses[0] == 429 and len(attempts) >= 2, "429 response absent")
        require(
            datetime.fromisoformat(attempts[1]["started_at"])
            >= datetime.fromisoformat(attempts[0]["retry_due"]),
            "Retry early",
        )
    if scenario == Scenario.SERVER_ERROR:
        require(statuses[:2] == [500, 503], "Seeded server-error statuses mismatch")
    if scenario == Scenario.REPLAY_RACE:
        require(len(attempts) == 6 and jobs[0]["cycle"] == 2, "Dead-letter budget/replay mismatch")
    if scenario == Scenario.SLOW_REPLY:
        require(
            len(attempts) == 1 if report["seed"] % 2 == 0 else len(attempts) >= 2,
            "Slow reply threshold mismatch",
        )
    require(
        "producer_submitted" in kinds and "acceptance_committed" in kinds and "reconciled" in kinds,
        "Run lifecycle incomplete",
    )
    return {
        "run_id": str(run_id),
        "scenario": scenario.value,
        "seed": report["seed"],
        "key": scenario_key(scenario, report["seed"]),
        "claims": len(attempts),
        "reservations": len(receipts),
        "report_sha256": digest(content),
        "manifest_sha256": digest(manifest_content),
        "revision": manifest["revision"],
        "dirty": manifest["dirty"],
    }


def verify_durable(entries: list[dict[str, Any]]) -> None:
    profile = Profile("lab")
    with profile.connect("lab") as lab_db, profile.connect("evaluator") as evaluator:
        for entry in entries:
            run = UUID(entry["run_id"])
            row = lab_db.execute(
                "SELECT status,manifest_hash FROM lab.control WHERE run_id=%s", (run,)
            ).fetchone()
            require(row == ("completed", entry["manifest_sha256"]), "Durable run state mismatch")
            prefix = f"lab-{run.hex}%"
            result = evaluator.execute(
                """
                SELECT
                  (SELECT count(*) FROM sink.reservations b JOIN sink.receipts r
                    ON (b.tenant_id,b.receipt_id)=(r.tenant_id,r.receipt_id) WHERE r.external_event_id LIKE %s),
                  (SELECT count(*) FROM sender.attempts a JOIN sender.jobs j ON (a.tenant_id,a.job_id)=(j.tenant_id,j.id)
                    JOIN sender.events e ON (j.tenant_id,j.event_id)=(e.tenant_id,e.id) WHERE e.external_event_id LIKE %s)
            """,
                (prefix, prefix),
            ).fetchone()
            require(
                result == (entry["reservations"], entry["claims"]),
                "Independent database no longer matches report",
            )


def collect() -> list[dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for file in sorted(ROOT_RUNS.glob("*/report.json"), key=lambda path: path.stat().st_mtime):
        run = UUID(file.parent.name)
        if json.loads(file.read_text())["status"] != "completed":
            continue
        entry = validate_report(run)
        latest[entry["key"]] = entry
    missing = expected_keys() - latest.keys()
    require(not missing, "Missing completed scenarios: " + ", ".join(sorted(missing)))
    entries = [latest[key] for key in sorted(latest)]
    verify_durable(entries)
    temp = INDEX.with_suffix(".tmp")
    temp.write_text(
        json.dumps(
            {"schema_version": 1, "created_utc": datetime.now(UTC).isoformat(), "entries": entries},
            indent=2,
        )
    )
    temp.replace(INDEX)
    return entries


def verify_matrix() -> list[dict[str, Any]]:
    record = json.loads(INDEX.read_text())
    require(record["schema_version"] == 1, "Matrix schema mismatch")
    entries = [validate_report(UUID(row["run_id"])) for row in record["entries"]]
    require(entries == record["entries"], "Recorded evidence metadata mismatch")
    require(
        {entry["key"] for entry in entries} == expected_keys(),
        "Matrix scenario coverage incomplete",
    )
    verify_durable(entries)
    return entries
