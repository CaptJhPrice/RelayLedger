"""Audit reachable Git history without printing credential material or match text."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from relayledger.profiles import ROOT

RULES = {
    "private-key": re.compile(rb"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "github-token": re.compile(
        rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,255}|github_pat_[A-Za-z0-9_]{40,255})\b"
    ),
    "cloud-access-key": re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "api-token": re.compile(rb"\bsk-(?:proj-|live-|test-)?[A-Za-z0-9_-]{32,255}\b"),
}


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def forbidden(path: str) -> bool:
    parts = path.replace("\\", "/").split("/")
    return (
        any(
            part
            in {
                ".private",
                "node_modules",
                ".venv",
                "interview-preparation",
                "runs",
                "captures",
                "secrets",
            }
            for part in parts
        )
        or path.startswith(".project/private/")
        or any(part.startswith(".env") and part != ".env.example" for part in parts)
        or Path(path).suffix.lower() in {".pem", ".key", ".pfx", ".p12", ".db", ".sqlite", ".log"}
    )


def credential_values(root: Path) -> set[bytes]:
    values: set[bytes] = set()
    profiles = root / ".private" / "profiles"
    for path in profiles.rglob("*"):
        if path.suffix == ".json" and path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                values.update(
                    value.encode()
                    for value in data.values()
                    if isinstance(value, str) and len(value) >= 24
                )
        elif path.suffix == ".key" and path.is_file():
            values.add(path.read_bytes().strip())
    password = root / ".private" / "postgres" / "bootstrap.pw"
    if password.is_file():
        values.add(password.read_bytes().strip())
    return {value for value in values if len(value) >= 24}


def main() -> None:
    paths = set(
        git("-c", "core.quotepath=false", "log", "--all", "--format=", "--name-only")
        .decode()
        .splitlines()
    ) - {""}
    failures = [("forbidden-history-path", path) for path in sorted(paths) if forbidden(path)]
    secrets = credential_values(ROOT)
    clean = ROOT.parent / "RelayLedger-clean-P14"
    if clean.is_dir():
        secrets.update(credential_values(clean))
    objects = {
        oid: path
        for oid, _, path in (
            line.partition(" ")
            for line in git("rev-list", "--objects", "--all").decode().splitlines()
        )
    }
    blobs = 0
    with subprocess.Popen(
        ["git", "cat-file", "--batch"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as process:
        assert process.stdin is not None and process.stdout is not None
        for oid, path in objects.items():
            process.stdin.write(oid.encode("ascii") + b"\n")
            process.stdin.flush()
            header = process.stdout.readline().split()
            if len(header) != 3:
                raise ValueError("Git object unavailable")
            data = process.stdout.read(int(header[2]))
            if process.stdout.read(1) != b"\n":
                raise ValueError("Git object read failed")
            if header[1] != b"blob":
                continue
            blobs += 1
            for rule, pattern in RULES.items():
                if pattern.search(data):
                    failures.append((rule, path or oid))
            if any(value in data for value in secrets):
                failures.append(("local-credential-match", path or oid))
        process.stdin.close()
        if process.wait():
            raise RuntimeError("Git object scan failed")
    authors = {line for line in git("log", "--all", "--format=%ae").decode().splitlines() if line}
    print(
        f"Scanned {len(paths)} historical paths, {blobs} unique reachable blobs, {len(secrets)} local credential values"
    )
    print(
        f"Commit author addresses: {len(authors)} distinct, {sum('noreply' not in address.lower() for address in authors)} non-noreply"
    )
    for rule, location in failures:
        print(f"Finding {rule}: {location}")
    if failures:
        raise SystemExit(1)
    print("No forbidden paths or credential-pattern matches in reachable history")


if __name__ == "__main__":
    main()
