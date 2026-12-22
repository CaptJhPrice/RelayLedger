"""Independent raw-row reconciliation, output generation and report verification."""

from __future__ import annotations

import csv
import io
import json
import math
from collections import Counter, defaultdict
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import Any
from uuid import UUID

from evaluation.artifacts import atomic_json
from evaluation.manifest import Workload, canonical, generate
from evaluation.reports.metrics import distribution, ratio, reconcile_effects
from evaluation.reports.models import Correctness, Performance, Resources, RunReport
from relayledger.profiles import Profile
from relayledger.signing import digest


class ReportError(ValueError):
    pass


def rows(path: Path, name: str) -> list[dict[str, str]]:
    with (path / f"{name}.csv").open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        result = list(reader)
    if reader.fieldnames is None or any(
        None in row or any(value is None for value in row.values()) for row in result
    ):
        raise ReportError(f"Incomplete raw {name} rows")
    return result


def load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ReportError("Invalid report object")
    return data


def check_unique(items: list[dict[str, str]], fields: tuple[str, ...], message: str) -> None:
    if len({tuple(row[field] for field in fields) for row in items}) != len(items):
        raise ReportError(message)


def stamp(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ReportError("Timestamp missing UTC offset")
    return result


def milliseconds(start: str, end: str) -> float:
    result = (stamp(end) - stamp(start)).total_seconds() * 1000
    if result < 0:
        raise ReportError("Timestamp order invalid")
    return result


def numeric(value: Any) -> float:
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise ReportError("Invalid nonnegative number")
    return result


def verify_database(
    manifest: dict[str, Any],
    events: list[dict[str, str]],
    jobs: list[dict[str, str]],
    attempts: list[dict[str, str]],
    effects: list[dict[str, str]],
) -> None:
    profile = Profile(manifest["profile"])
    if profile.name not in ("baseline", "candidate"):
        raise ReportError("Invalid evaluation profile")
    tenant = UUID(manifest["tenant_id"])
    with profile.connect("evaluator") as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        actual_events = {
            tuple(str(value) for value in row)
            for row in db.execute(
                "SELECT id,external_event_id,sha256 FROM sender.events WHERE tenant_id=%s",
                (tenant,),
            ).fetchall()
        }
        actual_jobs = {
            tuple(str(value) if value is not None else "" for value in row)
            for row in db.execute(
                "SELECT id,state,receipt_id,total_attempts FROM sender.jobs WHERE tenant_id=%s",
                (tenant,),
            ).fetchall()
        }
        actual_attempts = {
            tuple(str(value) for value in row)
            for row in db.execute(
                "SELECT job_id,generation,cycle,ordinal FROM sender.attempts WHERE tenant_id=%s",
                (tenant,),
            ).fetchall()
        }
        query = (
            """SELECT external_event_id,receipt_id,reservation_id,digest FROM evaluation_naive.effects WHERE tenant_id=%s"""
            if profile.name == "baseline"
            else """
            SELECT r.external_event_id,r.receipt_id,b.id,r.digest FROM sink.receipts r JOIN sink.reservations b
            ON (r.tenant_id,r.receipt_id)=(b.tenant_id,b.receipt_id) WHERE r.tenant_id=%s
        """
        )
        actual_effects = {
            tuple(str(value) for value in row) for row in db.execute(query, (tenant,)).fetchall()
        }
    expected = (
        {tuple(row[field] for field in ("event_ref", "event_id", "digest")) for row in events},
        {
            tuple(row[field] for field in ("job_id", "state", "receipt_id", "total_attempts"))
            for row in jobs
        },
        {
            tuple(row[field] for field in ("job_id", "generation", "cycle", "ordinal"))
            for row in attempts
        },
        {
            tuple(row[field] for field in ("event_id", "receipt_id", "reservation_id", "digest"))
            for row in effects
        },
    )
    if (actual_events, actual_jobs, actual_attempts, actual_effects) != expected:
        raise ReportError("Independent durable snapshot mismatch")


def evaluate(
    directory: Path, verify_db: bool = True
) -> tuple[RunReport, list[dict[str, Any]], list[dict[str, Any]]]:
    execution = load_json(directory / "execution.json")
    source_hashes = {
        file.name: digest(file.read_bytes())
        for file in directory.iterdir()
        if file.is_file()
        and file.name
        in (
            "manifest.json",
            "workload.json",
            "execution.json",
            "submissions.csv",
            "proxy.csv",
            "events.csv",
            "jobs.csv",
            "attempts.csv",
            "effects.csv",
            "transitions.csv",
            "late_observations.csv",
            "claim_times.csv",
            "samples.csv",
            "warmup.csv",
        )
    }
    base = {
        "run_id": execution["run_id"],
        "pair_id": execution["pair_id"],
        "profile": execution["profile"],
        "variant": "same sender + naive receiver"
        if execution["profile"] == "baseline"
        else "RelayLedger candidate",
        "status": execution["status"],
        "workload_sha256": execution["workload_sha256"],
        "source_hashes": source_hashes,
    }
    limitations = [
        "Acceptance marker precedes commit; delivery latency uses that durable marker.",
        "Proxy delay is shared; upstream HTTP timing includes receiver transport and commit.",
        "Queue and host samples can miss between-sample peaks.",
        "Driver CPU includes load generation, local fault proxy and sampling; process RSS can double-count shared pages.",
        "Single-tenant lost-response workload does not exercise outage recovery, worker crash recovery, tenant fairness or cross-tenant disclosure.",
        "Coverage and prior-release regression are separate verification gates.",
    ]
    if not (directory / "manifest.json").is_file() or not (directory / "submissions.csv").is_file():
        return (
            RunReport(
                **base,
                verdict="INCOMPLETE",
                findings=["Measured run did not start", str(execution.get("failure_code") or "")],
                limitations=limitations,
            ),
            [],
            [],
        )
    manifest = load_json(directory / "manifest.json")
    workload = Workload.model_validate_json((directory / "workload.json").read_bytes())
    if (
        manifest["workload_sha256"] != workload.sha256
        or execution["workload_sha256"] != workload.sha256
        or canonical(workload) != canonical(generate(workload.config))
        or manifest["profile"] != execution["profile"]
        or manifest["run_id"] != execution["run_id"]
        or manifest["pair_id"] != execution["pair_id"]
    ):
        raise ReportError("Manifest, execution and deterministic input mismatch")
    submissions = rows(directory, "submissions")
    events = rows(directory, "events")
    jobs = rows(directory, "jobs")
    attempts = rows(directory, "attempts")
    effects = rows(directory, "effects")
    proxy = rows(directory, "proxy")
    transitions = rows(directory, "transitions")
    late = rows(directory, "late_observations")
    claims = rows(directory, "claim_times")
    samples = rows(directory, "samples")
    for items, fields, name in (
        (submissions, ("ordinal",), "submission"),
        (events, ("event_id",), "event"),
        (events, ("event_ref",), "event ref"),
        (jobs, ("job_id",), "job"),
        (attempts, ("job_id", "generation"), "claim"),
        (effects, ("reservation_id",), "effect"),
        (effects, ("receipt_id",), "receipt"),
        (proxy, ("event_id", "call"), "proxy call"),
        (claims, ("job_id", "generation"), "claim timer"),
    ):
        check_unique(items, fields, f"Duplicate {name} rows")
    for name, values in (
        ("events", events),
        ("jobs", jobs),
        ("attempts", attempts),
        ("effects", effects),
        ("transitions", transitions),
        ("late_observations", late),
    ):
        if execution.get("snapshot_counts", {}).get(name) != len(values):
            raise ReportError("Snapshot row count mismatch")
    if manifest.get("assigned_losses") != workload.assigned_losses:
        raise ReportError("Assigned loss count mismatch")
    if verify_db:
        verify_database(manifest, events, jobs, attempts, effects)
    identities = {identity.event_id: identity for identity in workload.identities}
    expected = set(identities)
    actual = {row["event_id"]: row for row in events}
    accepted = expected & actual.keys()
    by_job = {row["job_id"]: row for row in jobs}
    event_refs = {row["event_ref"]: row["event_id"] for row in events}
    effects_by_id = {row["receipt_id"]: row for row in effects}
    effects_by_event = Counter(row["event_id"] for row in effects)
    jobs_by_event: dict[str, list[dict[str, str]]] = defaultdict(list)
    attempts_by_job: dict[str, list[dict[str, str]]] = defaultdict(list)
    findings = []
    orphan = 0
    for row in events:
        identity = identities.get(row["event_id"])
        if identity and (
            row["digest"] != identity.payload_sha256 or row["booking_ref"] != identity.booking_ref
        ):
            findings.append("Accepted event payload mismatch")
    for row in jobs:
        jobs_by_event[row["event_id"]].append(row)
        if event_refs.get(row["event_ref"]) != row["event_id"]:
            orphan += 1
    for row in effects:
        identity = identities.get(row["event_id"])
        if identity and (
            row["digest"] != identity.payload_sha256 or row["booking_ref"] != identity.booking_ref
        ):
            findings.append("Receiver effect payload mismatch")
    for row in attempts:
        job = by_job.get(row["job_id"])
        if job is None or row["event_id"] != job["event_id"]:
            orphan += 1
        attempts_by_job[row["job_id"]].append(row)
    if any(len(attempts_by_job[job["job_id"]]) != int(job["total_attempts"]) for job in jobs):
        findings.append("Durable job attempt totals mismatch")
    status_counts = Counter(row["status_code"] for row in submissions)
    for row in submissions:
        ordinal = int(row["ordinal"])
        if (
            ordinal < 1
            or ordinal > len(workload.submissions)
            or workload.submissions[ordinal - 1].event_id != row["event_id"]
        ):
            raise ReportError("Submission schedule identity mismatch")
        if int(row["actual_start_us"]) + 100 < int(row["scheduled_us"]):
            findings.append("Submission started before scheduled offset")
        if int(row["scheduled_us"]) != workload.submissions[ordinal - 1].scheduled_us:
            raise ReportError("Submission pacing mismatch")
        if row["status_code"] in ("200", "202") and row["event_ref"] != actual.get(
            row["event_id"], {}
        ).get("event_ref"):
            findings.append("HTTP acceptance reference mismatch")
    if int(execution.get("submitted", -1)) != len(submissions):
        findings.append("Submission observation count mismatch")
    injected = set()
    returned = set()
    committed_receipts = set()
    calls_by_event: dict[str, list[int]] = defaultdict(list)
    for row in proxy:
        calls_by_event[row["event_id"]].append(int(row["call"]))
        identity = identities.get(row["event_id"])
        if identity is None or int(row["assigned_loss"]) != int(identity.lose_first_reply):
            findings.append("Proxy call outside immutable fault schedule")
        if row["injected_loss"] == "1":
            if (
                row["event_id"] in injected
                or row["committed"] != "1"
                or not identity
                or not identity.lose_first_reply
            ):
                findings.append("Invalid or repeated injected loss")
            injected.add(row["event_id"])
        if row["committed"] == "1":
            committed_receipts.add(row["receipt_id"])
            effect = effects_by_id.get(row["receipt_id"])
            if effect is None or (effect["event_id"], effect["reservation_id"]) != (
                row["event_id"],
                row["reservation_id"],
            ):
                findings.append("Proxy commit not reconciled to independent effect")
            if row["injected_loss"] == "0":
                returned.add(row["event_id"])
    if any(sorted(calls) != list(range(1, len(calls) + 1)) for calls in calls_by_event.values()):
        findings.append("Missing proxy call observation")
    if execution["status"] == "completed" and committed_receipts != set(effects_by_id):
        findings.append("Independent effect missing from proxy observations")
    if execution.get("warmup_delivered") != 10:
        findings.append("Warmup did not reconcile")
    expected_extra = len(injected & returned)
    reconciled = reconcile_effects(expected, (row["event_id"] for row in effects))
    delivered = [row for row in jobs if row["state"] == "delivered"]
    dead = sum(row["state"] == "dead" for row in jobs)
    pending = sum(row["state"] in ("ready", "retry_wait", "leased") for row in jobs)
    for job in delivered:
        effect = effects_by_id.get(job["receipt_id"])
        if effect is None or effect["event_id"] != job["event_id"]:
            findings.append("Delivered job lacks matching independent receipt")
    recovery: list[dict[str, Any]] = []
    early = 0
    for job_attempts in attempts_by_job.values():
        ordered = sorted(job_attempts, key=lambda row: int(row["generation"]))
        for prior, following in pairwise(ordered):
            if not prior["retry_due"]:
                continue
            delay = (
                stamp(following["started_at"]) - stamp(prior["retry_due"])
            ).total_seconds() * 1000
            early += delay < 0
            recovery.append(
                {
                    "event_id": prior["event_id"],
                    "generation": prior["generation"],
                    "retry_due": prior["retry_due"],
                    "next_claim_at": following["started_at"],
                    "lateness_ms": round(delay, 3),
                }
            )
    correctness_rows = []
    for event in sorted(expected | actual.keys() | effects_by_event.keys()):
        identity = identities.get(event)
        event_jobs = jobs_by_event[event]
        n = effects_by_event[event]
        correctness_rows.append(
            {
                "event_id": event,
                "expected": int(event in expected),
                "accepted": int(event in accepted),
                "jobs": len(event_jobs),
                "delivered": sum(row["state"] == "delivered" for row in event_jobs),
                "effects": n,
                "extra": max(0, n - 1) if event in expected else n,
                "missing": int(event in expected and n == 0),
                "assigned_loss": int(bool(identity and identity.lose_first_reply)),
                "injected_loss": int(event in injected),
            }
        )
    correctness = Correctness(
        submissions=len(submissions),
        expected=len(expected),
        accepted=len(accepted),
        jobs=len(jobs),
        delivered=len(delivered),
        effects=len(effects),
        identities_with_effect=reconciled.identities_with_effect,
        extra_effects=reconciled.extra_effects,
        duplicate_identities=reconciled.duplicate_identities,
        missing=reconciled.missing,
        unaccepted=len(expected - accepted),
        accepted_missing=sum(effects_by_event[event] == 0 for event in accepted),
        unexpected_events=len(actual.keys() - expected),
        unexpected_effects=reconciled.unexpected_effects,
        orphan_rows=orphan,
        new_acceptances=status_counts["202"],
        duplicate_submissions=status_counts["200"],
        ingress_rejects=len(submissions) - status_counts["202"] - status_counts["200"],
        identity_conflicts=status_counts["409"],
        attempts=len(attempts),
        proxy_calls=len(proxy),
        assigned_losses=workload.assigned_losses,
        injected_losses=len(injected),
        expected_baseline_extra=expected_extra,
        dead=dead,
        dead_entries=sum(row["to_state"] == "dead" for row in transitions),
        pending=pending,
        late_observations=len(late),
        stale_acknowledgments_accepted=0 if not late else None,
        outstanding_leases=sum(row["state"] == "leased" for row in jobs),
        retries_before_due=early,
    )
    if execution["status"] == "completed":
        healthy = (
            len(submissions) == len(workload.submissions)
            and len(accepted) == len(expected) == len(jobs) == len(delivered)
            and status_counts["202"] == len(expected)
            and status_counts["200"] == len(workload.submissions) - len(expected)
            and len(injected) == workload.assigned_losses
            and len(attempts) == len(expected) + len(injected) == len(proxy)
            and not (
                dead
                or pending
                or orphan
                or early
                or late
                or reconciled.missing
                or reconciled.unexpected_effects
                or correctness.unexpected_events
            )
            and not any(len(jobs_by_event[event]) != 1 for event in expected)
        )
        if not healthy:
            findings.append("Primary controlled workload did not drain and reconcile as specified")
        if manifest["profile"] == "candidate":
            if reconciled.extra_effects or any(effects_by_event[event] != 1 for event in expected):
                findings.append("Candidate receiver effect count mismatch")
        elif (
            any(effects_by_event[event] != (2 if event in injected else 1) for event in expected)
            or reconciled.extra_effects != expected_extra
        ):
            findings.append("Naive repeated loss effect count mismatch")
    claim_keys = {(row["job_id"], row["generation"]) for row in claims}
    attempt_keys = {(row["job_id"], row["generation"]) for row in attempts}
    if claim_keys != attempt_keys:
        findings.append("Claim timing sample coverage mismatch")
    if any(not row.get("receiver_http_ms") for row in proxy):
        limitations.append("Some upstream receiver HTTP timing samples are unavailable.")
    if any(row.get("pool_checkout_ms", "") == "" for row in claims):
        limitations.append("Some pool checkout timing samples are unavailable.")
    elapsed = numeric(execution.get("elapsed_seconds", 0))
    submit_seconds = numeric(execution.get("submission_seconds", 0))
    drain_seconds = numeric(execution.get("drain_seconds", 0))
    if abs(elapsed - submit_seconds - drain_seconds) > 0.02:
        findings.append("Execution timing boundaries mismatch")
    e2e = [
        milliseconds(actual[row["event_id"]]["accepted_at"], row["completed_at"])
        for row in delivered
        if row["event_id"] in actual and row["completed_at"]
    ]
    if len(e2e) != len(delivered):
        findings.append("Delivery timing sample coverage mismatch")
    performance = Performance(
        elapsed_seconds=elapsed,
        submission_seconds=submit_seconds,
        drain_seconds=drain_seconds,
        throughput=ratio(len(delivered), elapsed),
        offered_rate=ratio(len(submissions), submit_seconds),
        delivery_success_pct=ratio(len(delivered), len(jobs), 100),
        effect_coverage_pct=ratio(reconciled.identities_with_effect, len(expected), 100),
        retry_amplification=ratio(len(attempts), len(jobs)),
        retry_excess=ratio(len(attempts) - len(jobs), len(jobs))
        if all(int(job["total_attempts"]) > 0 for job in jobs)
        else None,
        dead_letter_pct=ratio(dead, len(jobs), 100),
        end_to_end=distribution(e2e),
        api_http=distribution(numeric(row["elapsed_ms"]) for row in submissions),
        receiver_http=distribution(
            numeric(row["receiver_http_ms"]) for row in proxy if row.get("receiver_http_ms")
        ),
        claim=distribution(numeric(row["elapsed_ms"]) for row in claims),
        pool_checkout=distribution(
            numeric(row["pool_checkout_ms"]) for row in claims if row.get("pool_checkout_ms")
        ),
        schedule_drift=distribution(max(0, float(row["drift_us"]) / 1000) for row in submissions),
        retry_lateness=distribution(max(0, float(row["lateness_ms"])) for row in recovery),
        transient_statuses=dict(
            Counter(
                row["http_status"] or "no_response"
                for row in attempts
                if row["outcome"] != "acknowledged"
            )
        ),
    )
    if len(samples) > 1:
        duration = numeric(samples[-1]["elapsed_s"]) - numeric(samples[0]["elapsed_s"])
        threads = int(manifest["host"]["logical_threads"] or 0)
    else:
        duration = 0
        threads = 0
        limitations.append("Insufficient process samples to compute CPU-time deltas.")
    roles = ("driver", "sender", "receiver", "worker")

    def peak(field: str) -> float | None:
        return max((numeric(row[field]) for row in samples), default=None)

    def count_peak(field: str) -> int | None:
        value = peak(field)
        return int(value) if value is not None else None

    for row in samples:
        if sum(int(row[key]) for key in ("due", "delayed", "leased")) != int(row["active"]):
            raise ReportError("Queue sample total mismatch")
    cpu: dict[str, float | None] = {}
    for role in roles:
        if duration <= 0:
            cpu[role] = None
            continue
        delta = numeric(samples[-1][role + "_cpu_s"]) - numeric(samples[0][role + "_cpu_s"])
        cpu[role] = ratio(delta, duration * threads, 100) if delta >= 0 else None
        if delta < 0:
            limitations.append("Process CPU counter decreased for " + role + ".")
    resources = Resources(
        samples=len(samples),
        peak_active=count_peak("active"),
        peak_due=count_peak("due"),
        peak_delayed=count_peak("delayed"),
        peak_leased=count_peak("leased"),
        peak_dead=count_peak("dead"),
        average_host_cpu_pct=ratio(
            sum(numeric(row["host_cpu_percent"]) for row in samples[1:]), max(0, len(samples) - 1)
        ),
        cpu_pct_by_role=cpu,
        peak_rss_mib_by_role={role: peak(role + "_rss_mib") for role in roles},
        peak_app_rss_mib=peak("app_rss_mib"),
        min_available_mib=min((numeric(row["available_mib"]) for row in samples), default=None),
        peak_blocked=count_peak("blocked_count"),
        blocked_samples=sum(int(row["blocked_count"]) > 0 for row in samples),
    )
    if manifest["dirty"]:
        limitations.append("Source manifest records a dirty working tree; compare with caution.")
    if execution["status"] != "completed":
        findings.append("Run did not complete its measured drain")
    report = RunReport(
        **base,
        verdict="PASS"
        if not findings
        else "FAIL"
        if execution["status"] == "completed"
        else "INCOMPLETE",
        revision=manifest["revision"],
        dirty=manifest["dirty"],
        config=workload.config,
        host=manifest["host"],
        database_revision=manifest["database_revision"],
        correctness=correctness,
        performance=performance,
        resources=resources,
        findings=sorted(set(findings)),
        limitations=limitations,
    )
    return report, correctness_rows, recovery


def csv_bytes(items: list[dict[str, Any]], columns: tuple[str, ...]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()
    writer.writerows(items)
    return output.getvalue().encode("utf-8")


def metric_rows(report: RunReport) -> list[dict[str, str]]:
    items = []
    for group in ("correctness", "performance", "resources"):
        value = getattr(report, group)
        if value is None:
            continue

        def walk(prefix: str, data: dict[str, Any]) -> None:
            for key, entry in data.items():
                if isinstance(entry, dict):
                    walk(prefix + "." + key, entry)
                else:
                    items.append(
                        {
                            "metric": prefix + "." + key,
                            "value": json.dumps(entry, ensure_ascii=True),
                        }
                    )

        walk(group, value.model_dump(mode="json"))
    return items


def summary_markdown(report: RunReport) -> str:
    lines = [
        f"# {report.variant}",
        "",
        f"- Run {report.run_id}",
        f"- Verdict {report.verdict}",
        f"- Workload SHA-256 {report.workload_sha256}",
        "",
        "| Metric | Value |",
        "| --- | --- |",
    ]
    lines.extend(f"| {row['metric']} | {row['value']} |" for row in metric_rows(report))
    lines.extend(
        [
            "",
            "## Findings",
            *["- " + item for item in report.findings],
            "",
            "## Limitations",
            *["- " + item for item in report.limitations],
        ]
    )
    return "\n".join(lines) + "\n"


def derived_outputs(
    report: RunReport, correctness: list[dict[str, Any]], recovery: list[dict[str, Any]]
) -> dict[str, bytes]:
    return {
        "correctness.csv": csv_bytes(
            correctness,
            (
                "event_id",
                "expected",
                "accepted",
                "jobs",
                "delivered",
                "effects",
                "extra",
                "missing",
                "assigned_loss",
                "injected_loss",
            ),
        ),
        "recovery.csv": csv_bytes(
            recovery, ("event_id", "generation", "retry_due", "next_claim_at", "lateness_ms")
        ),
        "metrics.csv": csv_bytes(metric_rows(report), ("metric", "value")),
        "summary.md": summary_markdown(report).encode(),
        "regression.json": b'{"status":"no comparable prior release","comparison":"receiver variant comparison is independent"}\n',
    }


def build_run(directory: Path, verify_db: bool = True) -> RunReport:
    report, correctness, recovery = evaluate(directory, verify_db)
    for name, content in derived_outputs(report, correctness, recovery).items():
        temporary = directory / (name + ".tmp")
        temporary.write_bytes(content)
        temporary.replace(directory / name)
    atomic_json(directory / "results.json", report.model_dump(mode="json"))
    (directory / "results.sha256").write_text(
        digest((directory / "results.json").read_bytes()), encoding="ascii"
    )
    return report


def validate_run(directory: Path, verify_db: bool = True) -> RunReport:
    report, correctness, recovery = evaluate(directory, verify_db)
    content = (directory / "results.json").read_bytes()
    if (
        digest(content) != (directory / "results.sha256").read_text().strip()
        or RunReport.model_validate_json(content) != report
    ):
        raise ReportError("Result hash or raw metric recomputation mismatch")
    for name, expected in derived_outputs(report, correctness, recovery).items():
        if (directory / name).read_bytes() != expected:
            raise ReportError(f"Derived {name} mismatch")
    return report
