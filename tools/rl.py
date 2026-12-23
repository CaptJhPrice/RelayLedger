"""Native project entry point. Unsupported checks fail closed."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Support the documented direct script entry point and workspace-local tooling.
if Path(sys.path[0]).resolve() == ROOT / "tools":
    sys.path[0] = str(ROOT)
PY = sys.executable
NPM = shutil.which("npm.cmd" if sys.platform == "win32" else "npm") or "npm"
CHECKS: dict[str, tuple[tuple[str, ...], ...]] = {
    "RL-15-03": ((PY, "-m", "tools.audit_history"),),
    "RL-15-02": (
        (NPM, "--prefix", "web", "run", "build"),
        (PY, "-m", "tools.export_replay", "export"),
        (
            NPM,
            "--prefix",
            "web",
            "run",
            "test:e2e",
            "--",
            "--config",
            "playwright.bundle.config.ts",
        ),
        (PY, "-m", "tools.export_replay", "verify"),
    ),
    "RL-15-01": ((PY, "-m", "tools.verify_docs"),),
    "RL-14-03": ((PY, "-m", "tools.verify_install"),),
    "RL-14-02": ((PY, "-m", "tools.release", "verify-rehearsal"),),
    "RL-14-01": (
        ("node", "tools/check_ci.cjs"),
        (PY, "tools/rl.py", "verify", "--suite", "full"),
    ),
    "RL-13-04": (
        (PY, "-m", "pip", "check"),
        (PY, "-m", "ruff", "format", "--check", "src", "tools", "tests", "migrations"),
        (PY, "-m", "ruff", "check", "src", "tools", "tests", "migrations"),
        (PY, "-m", "mypy", "src", "tools"),
        (PY, "-m", "pytest", "-q", "--tb=short"),
        (PY, "-m", "tools.export_openapi", "--check"),
        (NPM, "--prefix", "web", "run", "test"),
    ),
    "RL-13-03": (
        (PY, "-m", "pytest", "-q", "-s", "tests/tenancy/test_fairness.py"),
        (
            PY,
            "-m",
            "tools.evaluation_report",
            "verify",
            "--pair-id",
            "88308c78-6dc4-4723-b389-072c15c78524",
        ),
        (
            PY,
            "-m",
            "tools.evaluation_report",
            "verify",
            "--pair-id",
            "2661ab4f-75ec-40c0-ae30-b2e9fa1a432c",
        ),
    ),
    "RL-13-02": (
        (NPM, "--prefix", "web", "run", "lint"),
        (NPM, "--prefix", "web", "run", "format"),
        (NPM, "--prefix", "web", "run", "build"),
        (NPM, "--prefix", "web", "run", "test:e2e"),
        (NPM, "--prefix", "web", "run", "test:e2e", "--", "--config", "playwright.lab.config.ts"),
        (
            NPM,
            "--prefix",
            "web",
            "run",
            "test:e2e",
            "--",
            "--config",
            "playwright.replay.config.ts",
        ),
    ),
    "RL-13-01": (
        (PY, "-m", "pytest", "-q", "--tb=short"),
        (PY, "-m", "tools.lab_matrix", "verify"),
        (PY, "-m", "ruff", "check", "src", "tools", "tests", "migrations"),
        (PY, "-m", "mypy", "src", "tools"),
    ),
    "RL-12-04": (
        (
            PY,
            "-m",
            "tools.evaluation_report",
            "verify",
            "--pair-id",
            "89c04e26-8e32-47eb-874d-42dd6957df25",
        ),
        (
            PY,
            "-m",
            "tools.evaluation_report",
            "verify",
            "--pair-id",
            "25e03d4d-29d1-4954-8a01-599d4a88a6af",
        ),
        (
            PY,
            "-m",
            "tools.evaluation_report",
            "verify",
            "--pair-id",
            "0ada7f45-e7ea-4201-a04d-536c86cb0f88",
        ),
    ),
    "RL-12-03": (
        (
            PY,
            "-m",
            "pytest",
            "tests/evaluation/test_api.py",
            "tests/evaluation/test_coordination.py",
        ),
        (NPM, "--prefix", "web", "run", "build"),
        (NPM, "--prefix", "web", "run", "lint"),
        (NPM, "--prefix", "web", "run", "format"),
        (
            NPM,
            "--prefix",
            "web",
            "run",
            "test:e2e",
            "--",
            "--config",
            "playwright.lab.config.ts",
            "tests/lab/comparison.spec.ts",
        ),
        (
            NPM,
            "--prefix",
            "web",
            "run",
            "test:e2e",
            "--",
            "--config",
            "playwright.replay.config.ts",
        ),
    ),
    "RL-12-02": ((PY, "-m", "pytest", "tests/evaluation/test_metrics.py"),),
    "RL-12-01": (
        (PY, "-m", "pytest", "tests/evaluation/test_manifest.py", "tests/lab/test_proxy.py"),
        (
            PY,
            "-m",
            "ruff",
            "check",
            "src/evaluation",
            "tools/bench.py",
            "tools/evaluation_receiver.py",
        ),
    ),
    "RL-11-03": (
        (PY, "-m", "tools.lab_matrix", "verify"),
        (
            NPM,
            "--prefix",
            "web",
            "run",
            "test:e2e",
            "--",
            "--config",
            "playwright.replay.config.ts",
        ),
        (
            NPM,
            "--prefix",
            "web",
            "run",
            "test:e2e",
            "--",
            "--config",
            "playwright.lab.config.ts",
            "tests/lab/scenarios.spec.ts",
        ),
    ),
    "RL-11-02": (
        (PY, "-m", "pytest", "tests/lab/test_recording.py"),
        (NPM, "--prefix", "web", "run", "build"),
        (NPM, "--prefix", "web", "run", "lint"),
        (NPM, "--prefix", "web", "run", "format"),
        (
            NPM,
            "--prefix",
            "web",
            "run",
            "test:e2e",
            "--",
            "--config",
            "playwright.replay.config.ts",
        ),
        (
            NPM,
            "--prefix",
            "web",
            "run",
            "test:e2e",
            "--",
            "--config",
            "playwright.lab.config.ts",
            "tests/lab/replay.spec.ts",
        ),
    ),
    "RL-11-01": (
        (PY, "-m", "pytest", "tests/lab/test_scope.py"),
        (NPM, "--prefix", "web", "run", "build"),
        (NPM, "--prefix", "web", "run", "lint"),
        (NPM, "--prefix", "web", "run", "format"),
        (
            NPM,
            "--prefix",
            "web",
            "run",
            "test:e2e",
            "--",
            "tests/accessibility/lab-disabled.spec.ts",
        ),
        (
            NPM,
            "--prefix",
            "web",
            "run",
            "test:e2e",
            "--",
            "--config",
            "playwright.lab.config.ts",
            "tests/lab/demo.spec.ts",
        ),
    ),
    "RL-10-05": (
        (NPM, "--prefix", "web", "run", "build"),
        (NPM, "--prefix", "web", "run", "lint"),
        (NPM, "--prefix", "web", "run", "format"),
        (NPM, "--prefix", "web", "run", "test:e2e", "--", "tests/accessibility"),
    ),
    "RL-10-04": (
        (PY, "-m", "pytest", "tests/security/test_auth.py", "tests/security/test_isolation.py"),
        (NPM, "--prefix", "web", "run", "build"),
        (NPM, "--prefix", "web", "run", "lint"),
        (NPM, "--prefix", "web", "run", "format"),
        (
            NPM,
            "--prefix",
            "web",
            "run",
            "test:e2e",
            "--",
            "tests/admin/admin.spec.ts",
            "tests/shell.spec.ts",
        ),
    ),
    "RL-10-03": (
        (PY, "-m", "pytest", "tests/analytics/test_queries.py", "tests/worker/test_replay.py"),
        (NPM, "--prefix", "web", "run", "build"),
        (NPM, "--prefix", "web", "run", "lint"),
        (NPM, "--prefix", "web", "run", "format"),
        (NPM, "--prefix", "web", "run", "test:e2e", "--", "tests/operations/operations.spec.ts"),
    ),
    "RL-10-02": (
        (PY, "-m", "pytest", "tests/analytics/test_queries.py", "tests/security/test_isolation.py"),
        (NPM, "--prefix", "web", "run", "build"),
        (NPM, "--prefix", "web", "run", "lint"),
        (NPM, "--prefix", "web", "run", "format"),
        (NPM, "--prefix", "web", "run", "test:e2e", "--", "tests/events/explorer.spec.ts"),
    ),
    "RL-10-01": (
        (NPM, "--prefix", "web", "run", "build"),
        (NPM, "--prefix", "web", "run", "lint"),
        (NPM, "--prefix", "web", "run", "format"),
        (NPM, "--prefix", "web", "run", "test:e2e", "--", "tests/shell.spec.ts"),
    ),
    "RL-09-03": (
        (
            PY,
            "-m",
            "pytest",
            "-s",
            "tests/telemetry/test_monitor.py",
            "tests/integration/test_health.py",
            "tests/contract/test_events.py::test_ingestion_dependency_outage_no_false_acceptance_and_recovery",
        ),
    ),
    "RL-09-02": (
        (PY, "-m", "pytest", "tests/analytics/test_queries.py", "tests/security/test_isolation.py"),
    ),
    "RL-09-01": ((PY, "-m", "pytest", "tests/telemetry/test_trace.py"),),
    "RL-08-03": (
        (PY, "-m", "tools.lab_matrix", "verify"),
        (
            PY,
            "-m",
            "pytest",
            "tests/lab/test_scope.py",
            "tests/lab/test_proxy.py",
            "tests/contract/test_events.py::test_ingestion_dependency_outage_no_false_acceptance_and_recovery",
            "tests/security/test_isolation.py::test_revoked_membership_cannot_reuse_cached_event",
        ),
    ),
    "RL-08-02": ((PY, "-m", "pytest", "tests/lab/test_proxy.py"),),
    "RL-08-01": ((PY, "-m", "pytest", "tests/lab/test_scope.py"),),
    "RL-07-03": (
        (
            PY,
            "-m",
            "pytest",
            "tests/tenancy/test_fairness.py",
            "tests/queue/test_claim.py",
            "tests/worker/test_recovery.py",
        ),
    ),
    "RL-07-02": (
        (
            PY,
            "-m",
            "pytest",
            "tests/security/test_isolation.py",
            "tests/worker/test_target.py",
            "tests/worker/test_replay.py",
            "tests/migrations/test_foundation.py",
        ),
    ),
    "RL-07-01": ((PY, "-m", "pytest", "tests/security/test_auth.py"),),
    "RL-06-04": (
        (PY, "-m", "ruff", "format", "--check", "src", "tools", "tests", "migrations"),
        (PY, "-m", "ruff", "check", "src", "tools", "tests", "migrations"),
        (PY, "-m", "mypy", "src", "tools"),
        (PY, "-m", "pytest", "-q"),
    ),
    "RL-06-03": ((PY, "-m", "pytest", "tests/worker/test_replay.py"),),
    "RL-06-02": ((PY, "-m", "pytest", "tests/worker/test_recovery.py"),),
    "RL-06-01": (
        (
            PY,
            "-m",
            "pytest",
            "tests/unit/test_retry.py",
            "tests/worker/test_retry_schedule.py",
            "tests/integration/test_ingest.py",
        ),
    ),
    "RL-05-03": ((PY, "-m", "pytest", "tests/worker/test_fencing.py"),),
    "RL-05-02": ((PY, "-m", "pytest", "tests/worker/test_dispatch.py"),),
    "RL-05-01": ((PY, "-m", "pytest", "tests/queue/test_claim.py"),),
    "RL-04-03": ((PY, "-m", "pytest", "tests/receiver/test_lost_result.py"),),
    "RL-04-02": ((PY, "-m", "pytest", "tests/receiver/test_atomic.py"),),
    "RL-04-01": ((PY, "-m", "pytest", "tests/receiver/test_auth.py"),),
    "RL-03-03": ((PY, "-m", "pytest", "tests/contract/test_events.py"),),
    "RL-03-02": ((PY, "-m", "pytest", "tests/integration/test_ingest.py"),),
    "RL-03-01": ((PY, "-m", "pytest", "tests/unit/test_signing.py"),),
    "RL-02-03": ((PY, "-m", "pytest", "tests/integration/test_health.py"),),
    "RL-02-02": ((PY, "-m", "pytest", "tests/migrations/test_foundation.py"),),
    "RL-02-01": (
        (PY, "-m", "pip", "check"),
        (PY, "-m", "ruff", "format", "--check", "src", "tools", "tests"),
        (PY, "-m", "ruff", "check", "src", "tools", "tests"),
        (PY, "-m", "mypy", "src", "tools"),
        (PY, "-m", "pytest", "tests/unit/test_toolchain.py"),
        (NPM, "--prefix", "web", "run", "typecheck"),
        (NPM, "--prefix", "web", "run", "lint"),
        (NPM, "--prefix", "web", "run", "format"),
    ),
}


CHECKS["RL-16-01"] = (
    *CHECKS["RL-13-04"],
    *CHECKS["RL-13-02"],
    (PY, "-m", "tools.lab_matrix", "verify"),
    *CHECKS["RL-12-04"],
    *CHECKS["RL-13-03"][1:],  # fairness is already included in full pytest
    *CHECKS["RL-14-02"],
    *CHECKS["RL-14-03"],
    *CHECKS["RL-15-01"],
    (PY, "-m", "tools.export_replay", "verify"),
    *CHECKS["RL-15-03"],
)
CHECKS["RL-16-02"] = ((PY, "-m", "tools.verify_docs"),)


def execute(command: tuple[str, ...], timeout: int = 600) -> int:
    print(f"+ {subprocess.list2cmdline(command)}", flush=True)
    try:
        return subprocess.run(command, cwd=ROOT, timeout=timeout, check=False).returncode
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"Execution unavailable: {type(error).__name__}", file=sys.stderr)
        return 2


def check(task: str) -> int:
    checks = CHECKS.get(task)
    if checks is None:
        print(f"Unknown or unavailable check: {task}", file=sys.stderr)
        return 2
    for command in checks:
        result = execute(command)
        if result:
            return result
    return 0


def doctor() -> int:
    print(f"Python {sys.version.split()[0]}")
    if sys.version_info[:2] != (3, 13):
        print("Python 3.13 required", file=sys.stderr)
        return 2
    for executable in ("git", "node", NPM):
        if execute((executable, "--version"), timeout=10):
            return 2
    return execute((PY, "-m", "pip", "check"), timeout=30)


def main() -> int:
    if sys.argv[1:2] == ["release"]:
        return execute((PY, "-m", "tools.release", *sys.argv[2:]), timeout=7200)
    if sys.argv[1:2] == ["bench"]:
        return execute((PY, "-m", "tools.bench", *sys.argv[2:]), timeout=7200)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    commands.add_parser(
        "bench", help="Run paired isolated evaluation; bench --help for bounded options"
    )
    task_check = commands.add_parser("check")
    task_check.add_argument("task")
    from relayledger.profiles import PROFILES

    start = commands.add_parser("start", help="Run sender API in foreground; Ctrl+C stops it")
    start.add_argument("--profile", choices=PROFILES, required=True)
    start.add_argument("--port", type=int, default=8000)
    start.add_argument(
        "--stack", action="store_true", help="Launch the owned integrated console stack"
    )
    start.add_argument("--sink-port", type=int, default=8001)
    stop = commands.add_parser("stop", help="Drain and stop the owned integrated stack")
    stop.add_argument("--profile", choices=PROFILES, required=True)
    db = commands.add_parser("db")
    db.add_argument("operation", choices=("upgrade", "current"))
    db.add_argument("--profile", choices=PROFILES, required=True)
    status = commands.add_parser("status")
    status.add_argument("--profile", choices=PROFILES, required=True)
    status.add_argument("--port", type=int, default=8000)
    seed = commands.add_parser("seed")
    seed.add_argument("--profile", choices=PROFILES, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--suite", choices=("full",), required=True)
    demo = commands.add_parser("demo")
    demo.add_argument(
        "scenario",
        choices=(
            "lost-ack",
            "network-timeout",
            "outage",
            "slow-reply",
            "duplicates",
            "rate-limit",
            "server-error",
            "crash-after-claim",
            "crash-after-commit",
            "lease-expiry",
            "invalid-signature",
            "conflicting-id",
            "restart",
            "atomicity",
            "replay-race",
            "tenant-contention",
            "lost-ack-crash",
            "rate-limit-restart",
        ),
    )
    demo.add_argument("--seed", type=int, default=41)
    args = parser.parse_args()
    if args.command == "demo":
        return execute(
            (
                PY,
                "-m",
                "tools.lab_run",
                "--scenario",
                args.scenario.replace("-", "_"),
                "--seed",
                str(args.seed),
            ),
            timeout=180,
        )
    if args.command == "verify":
        result = check("RL-13-04")
        return result or check("RL-13-02")
    if args.command == "seed":
        return execute((PY, "-m", "tools.seed", "--profile", args.profile))
    if args.command == "stop":
        from relayledger.profiles import Profile
        from tools.release.stack import stop as stop_stack

        stop_stack(Profile(args.profile))
        return 0
    if args.command == "start":
        if args.stack:
            from relayledger.profiles import Profile
            from tools.release.__main__ import active_release, release_source
            from tools.release.stack import release_lock, serve

            with release_lock():
                active = active_release()
                serve(
                    Profile(args.profile),
                    release_source(active) if active else ROOT,
                    args.port,
                    args.sink_port,
                )
            return 0
        print("Sender API foreground; use a second terminal for health/status; Ctrl+C to stop.")
        return execute(
            (PY, "-m", "tools.server", "--profile", args.profile, "--port", str(args.port)),
            timeout=86400,
        )
    if args.command == "db":
        return execute((PY, "-m", "tools.db.migrate", args.operation, "--profile", args.profile))
    if args.command == "status":
        import httpx

        try:
            response = httpx.get(
                f"http://127.0.0.1:{args.port}/health/ready", timeout=5, trust_env=False
            )
            print(f"HTTP {response.status_code} /health/ready")
            return 0 if response.status_code == 200 else 1
        except httpx.HTTPError:
            print("Sender API unavailable", file=sys.stderr)
            return 1
    if args.command == "check":
        return check(args.task)
    return doctor()


if __name__ == "__main__":
    raise SystemExit(main())
