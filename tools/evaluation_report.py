"""Generate and validate reports against retained raw rows and the isolated databases."""

import argparse
from uuid import UUID

import psycopg

from evaluation.reports.pairs import build_pair, validate_pair
from evaluation.reports.reconcile import ReportError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    parser.add_argument("--pair-id", type=UUID, required=True)
    args = parser.parse_args()
    try:
        pair = build_pair(args.pair_id) if args.action == "build" else validate_pair(args.pair_id)
    except (ReportError, OSError, ValueError, KeyError, psycopg.Error) as error:
        print(
            "Report validation unavailable:",
            type(error).__name__,
            str(error) if isinstance(error, ReportError) else "",
        )
        return 2
    print(f"Pair {pair.pair_id}: comparable={pair.comparable}, verified={pair.verified}")
    for report in (pair.baseline, pair.candidate):
        if report and report.correctness:
            print(
                f"{report.profile}: {report.verdict}, accepted={report.correctness.accepted}, extra={report.correctness.extra_effects}, missing={report.correctness.missing}, claims={report.correctness.attempts}"
            )
    return 0 if pair.verified else 1


if __name__ == "__main__":
    raise SystemExit(main())
