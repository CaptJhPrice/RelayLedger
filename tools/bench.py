"""Run deterministic paired local evaluation, preserving every partial run."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from uuid import UUID, uuid4

from evaluation.artifacts import atomic_json, now
from evaluation.coordination import EvaluationBusy, cancel_path, evaluation_lock
from evaluation.driver import run_lane
from evaluation.manifest import WorkloadConfig, canonical, generate
from evaluation.reports.pairs import build_pair
from evaluation.reports.reconcile import ReportError
from relayledger.profiles import ROOT, Profile


async def main_async(args: argparse.Namespace) -> int:
    seeds = args.seeds or ([41] if args.preset == "smoke" else [41, 42, 43])
    failed = False
    if args.pair_id and len(seeds) != 1:
        raise ValueError("Explicit pair identity requires a single seed")
    lab = Profile("lab")
    if lab.credential_path.is_file():
        with lab.connect("lab") as db:
            if db.execute(
                "SELECT 1 FROM lab.control WHERE status IN ('created','running','paused') LIMIT 1"
            ).fetchone():
                raise EvaluationBusy("Controlled lab run is active")
    for index, seed in enumerate(seeds):
        config = WorkloadConfig(
            preset=args.preset,
            seed=seed,
            rate=args.rate,
            workers=args.workers,
            slots=args.slots,
            concurrency=args.concurrency,
            delay_ms=args.delay_ms,
            jitter_ms=args.jitter_ms,
            loss_rate=args.loss_rate,
            drain_seconds=args.drain_seconds,
        )
        workload = generate(config)
        pair_id = args.pair_id or uuid4()
        directory = ROOT / "runs" / "evaluation" / "pairs" / str(pair_id)
        directory.mkdir(parents=True, exist_ok=False)
        (directory / "workload.json").write_bytes(canonical(workload))
        order = ["baseline", "candidate"] if index % 2 == 0 else ["candidate", "baseline"]
        record = {
            "schema_version": 1,
            "pair_id": str(pair_id),
            "workload_sha256": workload.sha256,
            "seed": seed,
            "preset": args.preset,
            "order": order,
            "assigned_losses": workload.assigned_losses,
            "created_at": now(),
            "status": "running",
            "lanes": [],
        }
        atomic_json(directory / "pair.json", record)
        print(
            f"Pair {pair_id} seed {seed}, inputs {len(workload.submissions)}, assigned losses {workload.assigned_losses}",
            flush=True,
        )
        for lane in order:
            if cancel_path(pair_id).is_file():
                break
            lane_id = uuid4()
            lane_record = {"profile": lane, "run_id": str(lane_id), "status": "preparing"}
            record["lanes"].append(lane_record)
            atomic_json(directory / "pair.json", record)
            run = await run_lane(lane, workload, pair_id, lane_id)
            execution = json.loads((run / "execution.json").read_text())
            lane_record["status"] = execution["status"]
            atomic_json(directory / "pair.json", record)
            print(f"{lane}: {run.name} {execution['status']}", flush=True)
        record["status"] = (
            "completed"
            if len(record["lanes"]) == 2
            and all(row["status"] == "completed" for row in record["lanes"])
            else "incomplete"
        )
        record["finished_at"] = now()
        atomic_json(directory / "pair.json", record)
        try:
            comparison = await asyncio.to_thread(build_pair, pair_id)
            record["verification"] = "passed" if comparison.verified else "failed"
            print(f"Pair {pair_id} verified={comparison.verified}", flush=True)
            failed = failed or not comparison.verified
        except (ReportError, ValueError, OSError, KeyError) as error:
            record["verification"] = "failed"
            record["validation_error"] = type(error).__name__
            print(f"Pair {pair_id} report invalid ({type(error).__name__})", flush=True)
            failed = True
        atomic_json(directory / "pair.json", record)
        failed = failed or record["status"] != "completed"
    return int(failed)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preset", choices=("smoke", "reference"), required=True)
    parser.add_argument("--paired", action="store_true", required=True)
    parser.add_argument("--seeds", type=int, nargs="+")
    parser.add_argument("--pair-id", type=UUID)
    parser.add_argument("--rate", type=int, default=20)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--slots", type=int, default=2)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--delay-ms", type=int, default=20)
    parser.add_argument("--jitter-ms", type=int, default=0)
    parser.add_argument("--loss-rate", type=float, default=0.05)
    parser.add_argument("--drain-seconds", type=int, default=180)
    args = parser.parse_args()
    try:
        with evaluation_lock():
            return asyncio.run(main_async(args), loop_factory=asyncio.SelectorEventLoop)
    except EvaluationBusy as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
