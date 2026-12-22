"""Versioned distribution, authenticated local snapshots and release switching."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path
from uuid import uuid4

import psycopg

from evaluation.artifacts import atomic_json
from lab.runner import free_ports
from relayledger.profiles import DATA_ROOT, PORT, ROOT, Profile
from tools.release.stack import Stack, release_lock

RELEASES = DATA_ROOT / "runs" / "releases"
BACKUPS = DATA_ROOT / ".private" / "release-backups"
ACTIVE = RELEASES / "active.json"


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(directory: Path) -> dict[str, str]:
    return {
        path.relative_to(directory).as_posix(): sha(path)
        for path in sorted(directory.rglob("*"))
        if path.is_file() and path.name != "release-manifest.json"
    }


def release_source(release_id: str) -> Path:
    if not release_id or Path(release_id).name != release_id or release_id in (".", ".."):
        raise ValueError("Invalid release identifier")
    directory = RELEASES / release_id
    source = directory / "source"
    manifest = json.loads((source / "release-manifest.json").read_text(encoding="utf-8"))
    if manifest["release_id"] != release_id or manifest["files"] != inventory(source):
        raise ValueError("Release source integrity verification failed")
    if (
        sha(directory / "package.zip")
        != (directory / "package.sha256").read_text(encoding="ascii").strip()
    ):
        raise ValueError("Distribution archive integrity verification failed")
    for lock in ("requirements.lock", "web/package-lock.json"):
        if (source / lock).read_text(encoding="utf-8") != (ROOT / lock).read_text(encoding="utf-8"):
            raise ValueError("Selected release requires its matching locked runtime environment")
    return source


def build() -> str:
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT).strip():
        raise ValueError("Checkpoint code and tracking changes before building a release")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]
    release_id = f"{version}-{revision[:12]}"
    directory = RELEASES / release_id
    if directory.exists():
        release_source(release_id)
        return release_id
    npm = shutil.which("npm.cmd" if sys.platform == "win32" else "npm")
    if npm is None:
        raise RuntimeError("Locked Node toolchain unavailable")
    subprocess.run([npm, "--prefix", "web", "run", "build"], cwd=ROOT, check=True)
    directory.mkdir(parents=True)
    package = directory / "package.zip"
    subprocess.run(
        ["git", "archive", "--format=zip", f"--output={package}", revision], cwd=ROOT, check=True
    )
    source = directory / "source"
    with zipfile.ZipFile(package) as archive:
        archive.extractall(source)  # trusted, locally generated Git tree
    shutil.copytree(ROOT / "web" / "dist", source / "web" / "dist")
    manifest = {"release_id": release_id, "revision": revision, "files": inventory(source)}
    atomic_json(source / "release-manifest.json", manifest)
    with zipfile.ZipFile(package, "a", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in (source / "web" / "dist").rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(source).as_posix())
        archive.write(source / "release-manifest.json", "release-manifest.json")
    (directory / "package.sha256").write_text(sha(package) + "\n", encoding="ascii")
    release_source(release_id)
    print(f"Built {release_id}")
    return release_id


def snapshot(profile: Profile) -> dict[str, object]:
    with profile.connect("migrator") as db:
        active = db.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()"
        ).fetchone()
        if active != (0,):
            raise RuntimeError("Stop the selected profile's services before backup or restore")
        row = db.execute("SELECT version_num FROM rl_meta.alembic_version").fetchone()
        if row is None:
            raise RuntimeError("Schema revision unavailable")
        counts = {}
        digests = {}
        for table in (
            "sender.events",
            "sender.jobs",
            "sender.attempts",
            "sink.receipts",
            "sink.reservations",
        ):
            hasher = hashlib.sha256()
            count = 0
            for (row_json,) in db.execute(
                "SELECT row_to_json(t)::text FROM " + table + " t ORDER BY row_to_json(t)::text"
            ):
                hasher.update(str(row_json).encode("utf-8") + b"\n")
                count += 1
            counts[table] = count
            digests[table] = hasher.hexdigest()
        return {"revision": row[0], "counts": counts, "row_digests": digests}


def pg_command(profile: Profile, program: str, *args: str) -> None:
    executable = (
        DATA_ROOT
        / ".private"
        / "postgres"
        / "dist"
        / "pgsql"
        / "bin"
        / (program + (".exe" if sys.platform == "win32" else ""))
    )
    # Maintenance uses only the verified workspace bootstrap account so FORCE RLS
    # is preserved and snapshots include every tenant's rows.
    cluster = DATA_ROOT / ".private" / "postgres"
    password = (cluster / "bootstrap.pw").read_text(encoding="ascii").strip()
    with psycopg.connect(
        host="127.0.0.1",
        port=PORT,
        dbname=profile.database,
        user="rl_bootstrap",
        password=password,
        connect_timeout=3,
    ) as db:
        marker = db.execute("SELECT profile FROM rl_meta.profile").fetchone()
        location = db.execute("SHOW data_directory").fetchone()
        if (
            marker != (profile.name,)
            or location is None
            or Path(str(location[0])).resolve() != (cluster / "data").resolve()
        ):
            raise ValueError("Maintenance target is not the marked workspace-owned database")
    environment = dict(os.environ, PGPASSWORD=password)
    subprocess.run(
        [
            str(executable),
            "--host=127.0.0.1",
            f"--port={PORT}",
            "--username=rl_bootstrap",
            "--no-password",
            *args,
        ],
        env=environment,
        check=True,
    )


def backup(profile: Profile) -> Path:
    before = snapshot(profile)
    directory = BACKUPS / (profile.name + "-" + uuid4().hex)
    directory.mkdir(parents=True)
    dump = directory / "database.dump"
    pg_command(profile, "pg_dump", "--format=custom", f"--file={dump}", profile.database)
    if snapshot(profile) != before:
        raise RuntimeError("Snapshot changed during backup; stop writers and retry")
    credentials = directory / "credentials"
    credentials.mkdir()
    for path in profile.credential_path.parent.glob(profile.name + ".*.json"):
        shutil.copy2(path, credentials / path.name)
    shutil.copy2(profile.credential_path, credentials / profile.credential_path.name)
    secrets = profile.credential_path.parent / (profile.name + "-secrets")
    if secrets.exists():
        shutil.copytree(secrets, credentials / secrets.name)
    atomic_json(
        directory / "manifest.json",
        {
            "profile": profile.name,
            "database_sha256": sha(dump),
            "state": before,
            "credential_hashes": inventory(credentials),
        },
    )
    return directory


def restore(profile: Profile, directory: Path, confirmation: str) -> None:
    if confirmation != profile.name or profile.name not in ("demo", "release"):
        raise ValueError("Explicit matching profile confirmation is required to replace a snapshot")
    directory = directory.resolve()
    if not directory.is_relative_to(BACKUPS.resolve()):
        raise ValueError("Only workspace-owned backup artifacts are eligible for restore")
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    dump = directory / "database.dump"
    if manifest["profile"] != profile.name or manifest["database_sha256"] != sha(dump):
        raise ValueError("Backup profile or integrity mismatch")
    credentials = directory / "credentials"
    if manifest["credential_hashes"] != inventory(credentials):
        raise ValueError("Backup credential integrity mismatch")
    for relative, expected in manifest["credential_hashes"].items():
        target = profile.credential_path.parent / relative
        if target.exists() and sha(target) != expected:
            raise ValueError(
                "Local credential material differs; restore requires owner-reviewed matching credentials"
            )
    snapshot(profile)
    for relative in manifest["credential_hashes"]:
        target = profile.credential_path.parent / relative
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(credentials / relative, target)
    pg_command(
        profile,
        "pg_restore",
        "--clean",
        "--if-exists",
        "--exit-on-error",
        "--single-transaction",
        f"--dbname={profile.database}",
        str(dump),
    )
    if snapshot(profile) != manifest["state"]:
        raise RuntimeError("Restored revision or durable counts disagree with snapshot manifest")


def active_release() -> str | None:
    return (
        json.loads(ACTIVE.read_text(encoding="utf-8"))["release_id"] if ACTIVE.is_file() else None
    )


def activate(release_id: str, *, fail_smoke: bool = False) -> bool:
    profile = Profile("release")  # disposable acceptance namespace only
    source = release_source(release_id)
    previous = active_release()
    previous_source = release_source(previous) if previous else None
    saved = backup(profile)
    event_id = "release-" + uuid4().hex[:20]
    committed = False
    try:
        api_port, sink_port, _ = free_ports()
        with Stack(source, profile, api_port, sink_port) as stack:
            stack.smoke(event_id)
        if fail_smoke:
            print("Deliberately failed release acceptance smoke")
            return False
        atomic_json(
            ACTIVE,
            {"release_id": release_id, "pre_switch_backup": str(saved), "event_id": event_id},
        )
        committed = True
        print(f"Activated {release_id}; smoke independently reconciled")
        return True
    finally:
        if not committed:
            restore(profile, saved, profile.name)
            if previous_source is not None:
                api_port, sink_port, _ = free_ports()
                with Stack(previous_source, profile, api_port, sink_port) as stack:
                    stack.health()
            print(f"Candidate rejected; restored {saved.name}; prior release {previous} retained")


def rehearse(good: str, candidate: str) -> None:
    if good == candidate:
        raise ValueError("Rehearsal requires two independently versioned packages")
    if not activate(good):
        raise RuntimeError("Prior release failed smoke")
    profile = Profile("release")
    before = snapshot(profile)
    if activate(candidate, fail_smoke=True):
        raise RuntimeError("Injected failure incorrectly promoted candidate")
    if active_release() != good or snapshot(profile) != before:
        raise RuntimeError("Rollback did not restore the matching release and snapshot")
    atomic_json(
        RELEASES / "rehearsal.json", {"prior": good, "candidate": candidate, "restored": before}
    )
    print("Release rollback verified: prior revision and independent durable counts restored")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build")
    commands.add_parser("verify-rehearsal")
    promote = commands.add_parser("activate")
    promote.add_argument("release_id")
    check = commands.add_parser("rehearse")
    check.add_argument("good")
    check.add_argument("candidate")
    save = commands.add_parser("backup")
    save.add_argument("--profile", choices=("demo", "release"), required=True)
    recover = commands.add_parser("restore")
    recover.add_argument("--profile", choices=("demo", "release"), required=True)
    recover.add_argument("--backup", type=Path, required=True)
    recover.add_argument("--confirm-profile", required=True)
    args = parser.parse_args()
    with release_lock():
        if args.command == "build":
            print(build())
        elif args.command == "verify-rehearsal":
            report = json.loads((RELEASES / "rehearsal.json").read_text(encoding="utf-8"))
            release_source(report["prior"])
            release_source(report["candidate"])
            if (
                active_release() != report["prior"]
                or snapshot(Profile("release")) != report["restored"]
            ):
                raise RuntimeError("Rehearsal evidence no longer matches the disposable profile")
            print("Rehearsal package integrity and restored database verified")
        elif args.command == "activate":
            return 0 if activate(args.release_id) else 1
        elif args.command == "rehearse":
            rehearse(args.good, args.candidate)
        elif args.command == "backup":
            print(backup(Profile(args.profile)))
        elif args.command == "restore":
            restore(Profile(args.profile), args.backup, args.confirm_profile)
            print("Snapshot restored and verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
