"""Native project entry point. Unsupported checks fail closed."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
NPM = shutil.which("npm.cmd" if sys.platform == "win32" else "npm") or "npm"
CHECKS: dict[str, tuple[tuple[str, ...], ...]] = {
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
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    task_check = commands.add_parser("check")
    task_check.add_argument("task")
    args = parser.parse_args()
    if args.command == "check":
        return check(args.task)
    return doctor()


if __name__ == "__main__":
    raise SystemExit(main())
