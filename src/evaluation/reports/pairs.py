"""Pair reports reject mismatched workload, build and runtime provenance."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID

from evaluation.artifacts import atomic_json
from evaluation.reports.models import PairedCall, PairedDemo, PairedLane, PairReport, RunReport
from evaluation.reports.reconcile import ReportError, build_run, load_json, rows, validate_run
from relayledger.profiles import ROOT
from relayledger.signing import digest

RUNS = ROOT / "runs" / "evaluation"


def run_directory(value: str) -> Path:
    return RUNS / str(UUID(value))


def pair_directory(pair: UUID) -> Path:
    return RUNS / "pairs" / str(pair)


def alias(label: str, value: str) -> str:
    return label + "-" + digest(value.encode())[:12]


def demo_for(baseline: RunReport, candidate: RunReport) -> PairedDemo | None:
    paths = [run_directory(baseline.run_id), run_directory(candidate.run_id)]
    raw = [rows(path, "proxy") for path in paths]
    losses = [{row["event_id"] for row in lane if row["injected_loss"] == "1"} for lane in raw]
    common = sorted(losses[0] & losses[1])
    if not common:
        return None
    event = common[0]
    lanes = []
    for report, path, observations in zip((baseline, candidate), paths, raw, strict=True):
        observed = [row for row in observations if row["event_id"] == event]
        effects = [row for row in rows(path, "effects") if row["event_id"] == event]
        attempts = [row for row in rows(path, "attempts") if row["event_id"] == event]
        calls = [
            PairedCall(
                call=int(row["call"]),
                committed=row["committed"] == "1",
                dropped=row["injected_loss"] == "1",
                receipt_ref=alias("receipt", row["receipt_id"]) if row["receipt_id"] else None,
                reservation_ref=alias("effect", row["reservation_id"])
                if row["reservation_id"]
                else None,
                elapsed_ms=float(row["elapsed_ms"]),
            )
            for row in observed
        ]
        lanes.append(
            PairedLane(
                variant=report.variant, claim_count=len(attempts), effects=len(effects), calls=calls
            )
        )
    return PairedDemo(event_ref=alias("event", event), baseline=lanes[0], candidate=lanes[1])


def compatibility(baseline: RunReport, candidate: RunReport, workload_hash: str) -> list[str]:
    problems = []
    if (
        baseline.workload_sha256 != candidate.workload_sha256
        or baseline.workload_sha256 != workload_hash
    ):
        problems.append("Workload or fault schedule hash mismatch")
    if baseline.config != candidate.config:
        problems.append("Workload configuration mismatch")
    if baseline.revision != candidate.revision or baseline.dirty != candidate.dirty:
        problems.append("Source build mismatch")
    if baseline.database_revision != candidate.database_revision:
        problems.append("Database revision mismatch")
    if baseline.revision and candidate.revision:
        a, b = (
            load_json(run_directory(report.run_id) / "manifest.json")
            for report in (baseline, candidate)
        )
        for key in (
            "locks",
            "database_settings",
            "python",
            "libraries",
            "pool_size_per_engine",
            "pool_overflow",
            "delivery_timeout_seconds",
        ):
            if a.get(key) != b.get(key):
                problems.append("Runtime provenance mismatch: " + key)
        for key in (
            "os",
            "release",
            "build",
            "processor",
            "logical_threads",
            "ram_mib",
            "power_mode",
            "plugged_in",
        ):
            if a["host"].get(key) != b["host"].get(key):
                problems.append("Host condition mismatch: " + key)
    return problems


def difference(a: float | None, b: float | None) -> float | None:
    return b - a if a is not None and b is not None else None


def compare_record(record: dict[str, Any], reports: dict[str, RunReport]) -> PairReport:
    baseline = reports.get("baseline")
    candidate = reports.get("candidate")
    findings = []
    issues = []
    deltas: dict[str, float | None] = {}
    demo = None
    if baseline and candidate:
        if baseline.profile != "baseline" or candidate.profile != "candidate":
            issues.append("Receiver variants mismatch")
        if not baseline.correctness or not candidate.correctness:
            issues.append("Missing measured lane results")
        issues.extend(compatibility(baseline, candidate, record["workload_sha256"]))
        if (
            not issues
            and baseline.correctness
            and candidate.correctness
            and baseline.performance
            and candidate.performance
        ):
            b, c = baseline.correctness, candidate.correctness
            p, q = baseline.performance, candidate.performance
            deltas = {
                "extra_effects": c.extra_effects - b.extra_effects,
                "missing": c.missing - b.missing,
                "throughput": difference(p.throughput, q.throughput),
                "p95_ms": difference(p.end_to_end.p95_ms, q.end_to_end.p95_ms),
            }
            if p.throughput and q.throughput is not None:
                deltas["throughput_delta_pct"] = 100 * (q.throughput - p.throughput) / p.throughput
            if p.end_to_end.p95_ms and q.end_to_end.p95_ms is not None:
                deltas["p95_delta_pct"] = (
                    100 * (q.end_to_end.p95_ms - p.end_to_end.p95_ms) / p.end_to_end.p95_ms
                )
            demo = demo_for(baseline, candidate)
        if baseline.dirty or candidate.dirty:
            findings.append(
                "Dirty build recorded; results are tied to recorded revision and working-tree state."
            )
        if baseline.verdict != "PASS" or candidate.verdict != "PASS":
            findings.append("At least one lane failed correctness or completeness verification.")
    else:
        issues.append("Missing paired comparator")
    findings.extend(issues)
    compatible = not issues
    verified = bool(
        compatible
        and baseline
        and candidate
        and baseline.verdict == candidate.verdict == "PASS"
        and demo
    )
    if compatible and not demo:
        findings.append("No mutually observed lost-response demonstration identity.")
    return PairReport(
        pair_id=record["pair_id"],
        status=record["status"],
        preset=record["preset"],
        seed=record["seed"],
        workload_sha256=record["workload_sha256"],
        baseline=baseline,
        candidate=candidate,
        comparable=compatible,
        verified=verified,
        findings=findings,
        deltas=deltas,
        demo=demo,
    )


def comparison_markdown(pair: PairReport) -> str:
    lines = [
        "# Paired receiver comparison",
        "",
        f"- Pair {pair.pair_id}",
        f"- Preset {pair.preset}, seed {pair.seed}",
        f"- Workload SHA-256 {pair.workload_sha256}",
        f"- Verified {pair.verified}",
        "",
        "| Metric | Same sender + naive receiver | RelayLedger candidate |",
        "| --- | ---: | ---: |",
    ]
    for field in (
        "expected",
        "accepted",
        "delivered",
        "effects",
        "extra_effects",
        "missing",
        "attempts",
        "assigned_losses",
        "injected_losses",
        "dead",
        "pending",
    ):
        values = [
            getattr(report.correctness, field) if report and report.correctness else "unavailable"
            for report in (pair.baseline, pair.candidate)
        ]
        lines.append(f"| {field} | {values[0]} | {values[1]} |")
    for field in ("throughput", "retry_amplification", "delivery_success_pct", "elapsed_seconds"):
        values = [
            getattr(report.performance, field) if report and report.performance else "unavailable"
            for report in (pair.baseline, pair.candidate)
        ]
        lines.append(f"| {field} | {values[0]} | {values[1]} |")
    lines.extend(
        [
            "",
            "## Paired deltas",
            *["- " + key + " — " + str(value) for key, value in pair.deltas.items()],
            "",
            "## Findings",
            *["- " + finding for finding in pair.findings],
            "",
            "The sender, workload and response-loss plan are matched. Receiver-specific effects are independently counted. Prior-release regression is a separate comparison.",
        ]
    )
    return "\n".join(lines) + "\n"


def build_pair(pair_id: UUID) -> PairReport:
    directory = pair_directory(pair_id)
    record = load_json(directory / "pair.json")
    reports = {}
    for lane in record["lanes"]:
        reports[lane["profile"]] = build_run(run_directory(lane["run_id"]))
    pair = compare_record(record, reports)
    atomic_json(directory / "pair-report.json", pair.model_dump(mode="json"))
    report_hash = digest((directory / "pair-report.json").read_bytes())
    (directory / "pair-report.sha256").write_text(report_hash, encoding="ascii")
    content = comparison_markdown(pair)
    (directory / "comparison.md").write_text(content, encoding="utf-8")
    for report in reports.values():
        (run_directory(report.run_id) / "comparison.md").write_text(content, encoding="utf-8")
    if pair.demo:
        atomic_json(
            directory / "paired-demo.json",
            {
                "schema_version": 1,
                "label": "Recorded paired synthetic run",
                "workload_sha256": pair.workload_sha256,
                "source_pair_report_sha256": report_hash,
                "demo": pair.demo.model_dump(mode="json"),
            },
        )
    return pair


def validate_pair(pair_id: UUID) -> PairReport:
    directory = pair_directory(pair_id)
    record = load_json(directory / "pair.json")
    reports = {
        lane["profile"]: validate_run(run_directory(lane["run_id"])) for lane in record["lanes"]
    }
    expected = compare_record(record, reports)
    content = (directory / "pair-report.json").read_bytes()
    if (
        digest(content) != (directory / "pair-report.sha256").read_text().strip()
        or PairReport.model_validate_json(content) != expected
    ):
        raise ReportError("Paired report recomputation mismatch")
    if (directory / "comparison.md").read_text(encoding="utf-8") != comparison_markdown(expected):
        raise ReportError("Comparison Markdown mismatch")
    if expected.demo:
        recorded = load_json(directory / "paired-demo.json")
        if recorded["source_pair_report_sha256"] != digest(content) or recorded[
            "demo"
        ] != expected.demo.model_dump(mode="json"):
            raise ReportError("Paired recording mismatch")
    return expected
