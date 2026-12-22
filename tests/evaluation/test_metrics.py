import csv
import io

from evaluation.reports.metrics import distribution, jain_index, ratio, reconcile_effects
from evaluation.reports.models import Correctness, RunReport
from evaluation.reports.reconcile import derived_outputs


def test_hand_counted_equal_total_conceals_missing_and_extra():
    result = reconcile_effects({"a", "b", "c"}, ["a", "a", "b"])
    assert result.expected == 3 and result.identities_with_effect == 2
    assert result.extra_effects == 1 and result.missing == 1 and result.duplicate_identities == 1
    assert reconcile_effects({"a"}, ["a", "unexpected"]).unexpected_effects == 1


def test_zero_denominators_and_nearest_rank():
    assert ratio(0, 0) is None
    assert distribution([]).p95_ms is None
    result = distribution([100, 2, 1, 3])
    assert (result.samples, result.p50_ms, result.p95_ms, result.p99_ms) == (4, 2, 100, 100)
    assert jain_index([0, 0]) is None
    assert jain_index([5, 5]) == 1


def test_csv_json_markdown_same_hand_counted_values():
    counts = dict.fromkeys(Correctness.model_fields, 0)
    counts.update(expected=3, effects=3, extra_effects=1, missing=1, identities_with_effect=2)
    report = RunReport(
        run_id="test",
        pair_id="test",
        profile="baseline",
        variant="hand count",
        status="test",
        verdict="test",
        workload_sha256="0" * 64,
        correctness=Correctness.model_validate(counts),
        source_hashes={},
        findings=[],
        limitations=[],
    )
    files = derived_outputs(report, [], [])
    csv_values = {
        row["metric"]: row["value"]
        for row in csv.DictReader(io.StringIO(files["metrics.csv"].decode()))
    }
    assert csv_values["correctness.extra_effects"] == str(
        report.correctness.extra_effects if report.correctness else ""
    )
    assert csv_values["correctness.missing"] == "1"
    assert "| correctness.extra_effects | 1 |" in files["summary.md"].decode()
    assert "| correctness.missing | 1 |" in files["summary.md"].decode()


def test_mismatched_workload_is_refused():
    from evaluation.reports.pairs import compare_record

    common = {
        "run_id": "test",
        "pair_id": "test",
        "variant": "test",
        "status": "completed",
        "verdict": "PASS",
        "source_hashes": {},
        "findings": [],
        "limitations": [],
    }
    baseline = RunReport(**common, profile="baseline", workload_sha256="a" * 64)
    candidate = RunReport(**common, profile="candidate", workload_sha256="b" * 64)
    report = compare_record(
        {
            "pair_id": "test",
            "status": "completed",
            "preset": "smoke",
            "seed": 41,
            "workload_sha256": "a" * 64,
        },
        {"baseline": baseline, "candidate": candidate},
    )
    assert not report.comparable and not report.verified and not report.deltas
    assert "Workload or fault schedule hash mismatch" in report.findings


def test_duplicate_and_truncated_raw_observations_are_rejected(tmp_path):
    import pytest

    from evaluation.reports.reconcile import ReportError, check_unique, rows

    with pytest.raises(ReportError, match="duplicate"):
        check_unique([{"id": "a"}, {"id": "a"}], ("id",), "duplicate observation")
    (tmp_path / "raw.csv").write_text("id,value\na\n", encoding="utf-8")
    with pytest.raises(ReportError, match="Incomplete raw"):
        rows(tmp_path, "raw")
