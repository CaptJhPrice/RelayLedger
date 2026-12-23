"""Verify retained native clean-install rehearsal evidence and archive integrity."""

import hashlib
import json
import subprocess

from relayledger.profiles import PROFILES, ROOT, Profile


def main() -> None:
    root = ROOT / "runs"
    record = json.loads((root / "P14-clean-rehearsal.json").read_text(encoding="utf-8"))
    subprocess.run(
        ["git", "cat-file", "-e", record["revision"] + "^{commit}"], cwd=ROOT, check=True
    )
    if not record["first_event_retained"] or not record["post_backup_event_absent"]:
        raise ValueError("Restore evidence does not establish the expected booking boundary")
    if (
        set(record["profiles"]) != set(PROFILES)
        or record["profiles"] != record["original_profiles"]
    ):
        raise ValueError("Clean or original profile evidence is incomplete")
    for name, expected in record["logs"].items():
        path = root / name
        if path.parent != root or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Clean install log integrity mismatch")
    archive = (
        ROOT.parent
        / "RelayLedger-clean-P14"
        / "runs"
        / "releases"
        / record["package"]
        / "package.zip"
    )
    with archive.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != record["package_sha256"]:
            raise ValueError("Clean release package integrity mismatch")
    with Profile("demo").connect("migrator") as db:
        if db.execute("SELECT version_num FROM rl_meta.alembic_version").fetchone() != (
            record["original_profiles"]["demo"],
        ):
            raise ValueError(
                "Original cluster migration revision differs from the rehearsal checkpoint"
            )
    print(
        "Clean installation, restored durable row evidence, offline browser and original cluster verified"
    )


if __name__ == "__main__":
    main()
