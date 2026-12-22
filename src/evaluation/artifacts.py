"""Bounded local artifact writing and independently scoped final database snapshots."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import platform
import subprocess
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any
from uuid import UUID

import psutil

from relayledger.profiles import ROOT, Profile


def atomic_json(path: Path, data: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(data, default=str, indent=2, ensure_ascii=True), encoding="utf-8"
    )
    os.replace(temporary, path)


class CsvLog:
    def __init__(self, path: Path, columns: tuple[str, ...]) -> None:
        self.file = path.open("x", encoding="utf-8", newline="")
        self.writer = csv.DictWriter(self.file, fieldnames=columns)
        self.writer.writeheader()
        self.file.flush()
        self.count = 0

    def write(self, values: dict[str, Any]) -> None:
        self.writer.writerow(values)
        self.file.flush()
        self.count += 1

    def close(self) -> None:
        self.file.close()


def provenance(profile: Profile) -> dict[str, object]:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True, timeout=10
        ).stdout.strip()

    with profile.connect("migrator") as db:
        settings = {}
        for name in (
            "server_version",
            "synchronous_commit",
            "fsync",
            "full_page_writes",
            "wal_level",
            "max_connections",
            "shared_buffers",
        ):
            row = db.execute("SELECT current_setting(%s)", (name,)).fetchone()
            if row is None:
                raise RuntimeError("Database setting unavailable")
            settings[name] = row[0]
        row = db.execute("SELECT version_num FROM rl_meta.alembic_version").fetchone()
        if row is None:
            raise RuntimeError("Database revision unavailable")
        revision = row[0]
    processor = platform.processor()
    power_mode = "unavailable"
    if platform.system() == "Windows":
        try:
            detected = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    "(Get-CimInstance Win32_Processor | Select-Object -First 1 -ExpandProperty Name).Trim()",
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=8,
            ).stdout.strip()
            if detected:
                processor = detected[:128]
            plan = subprocess.run(
                ["powercfg.exe", "/getactivescheme"],
                capture_output=True,
                text=True,
                check=True,
                timeout=5,
            ).stdout.lower()
            power_mode = next(
                (
                    mode
                    for mode in (
                        "balanced",
                        "high performance",
                        "power saver",
                        "ultimate performance",
                    )
                    if mode in plan
                ),
                "custom or localized",
            )
        except (OSError, subprocess.SubprocessError):
            pass
    battery = psutil.sensors_battery()
    return {
        "revision": git("rev-parse", "HEAD"),
        "dirty": bool(git("status", "--porcelain")),
        "locks": {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in ("requirements.lock", "web/package-lock.json")
        },
        "database_revision": revision,
        "database_settings": settings,
        "host": {
            "os": platform.system(),
            "release": platform.release(),
            "build": platform.version(),
            "processor": processor,
            "logical_threads": psutil.cpu_count(),
            "ram_mib": round(psutil.virtual_memory().total / 1048576),
            "plugged_in": battery.power_plugged if battery else None,
            "power_mode": power_mode,
            "thermal_state": "unavailable through local process sampler",
        },
        "python": platform.python_version(),
        "libraries": {
            name: version(name) for name in ("sqlalchemy", "psycopg", "httpx", "fastapi", "psutil")
        },
        "pool_size_per_engine": 3,
        "pool_overflow": 0,
        "delivery_timeout_seconds": 5,
    }


def snapshot(profile: Profile, tenant: UUID, directory: Path) -> dict[str, int]:
    queries = {
        "events": """SELECT id AS event_ref,external_event_id AS event_id,sha256 AS digest,accepted_at,
                       summary->>'booking_ref' AS booking_ref FROM sender.events WHERE tenant_id=%s ORDER BY external_event_id""",
        "jobs": """SELECT j.id AS job_id,e.external_event_id AS event_id,j.event_id AS event_ref,j.state,j.receipt_id,j.completed_at,
                      j.total_attempts,j.generation,j.cycle,j.last_error_code,j.available_at,j.lease_until
                 FROM sender.jobs j JOIN sender.events e ON (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
                 WHERE j.tenant_id=%s ORDER BY e.external_event_id,j.id""",
        "attempts": """SELECT a.job_id,e.external_event_id AS event_id,a.generation,a.cycle,a.ordinal,a.worker_id,a.trace_id,
                      a.started_at,a.dispatched_at,a.finished_at,a.classification,a.http_status,a.elapsed_ms,a.retry_due,a.outcome
                 FROM sender.attempts a JOIN sender.jobs j ON (a.tenant_id,a.job_id)=(j.tenant_id,j.id)
                 JOIN sender.events e ON (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
                 WHERE a.tenant_id=%s ORDER BY a.started_at,a.job_id,a.generation""",
        "transitions": """SELECT job_id,from_state,to_state,reason_code,recorded_at FROM sender.transitions
                        WHERE tenant_id=%s ORDER BY recorded_at,id""",
        "late_observations": """SELECT job_id,generation,recorded_at FROM sender.late_observations
                        WHERE tenant_id=%s ORDER BY recorded_at,id""",
        "effects": """SELECT external_event_id AS event_id,booking_ref,receipt_id,reservation_id,digest,committed_at
                    FROM evaluation_naive.effects WHERE tenant_id=%s ORDER BY external_event_id,committed_at,reservation_id"""
        if profile.name == "baseline"
        else """SELECT r.external_event_id AS event_id,r.booking_ref,r.receipt_id,b.id AS reservation_id,
                    r.digest,r.created_at AS committed_at FROM sink.receipts r JOIN sink.reservations b
                    ON (r.tenant_id,r.receipt_id)=(b.tenant_id,b.receipt_id)
                    WHERE r.tenant_id=%s ORDER BY r.external_event_id,r.created_at,b.id""",
    }
    counts = {}
    job_ids: set[str] = set()
    with profile.connect("evaluator") as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        for name, query in queries.items():
            cursor = db.execute(query, (tenant,))
            columns = tuple(column.name for column in cursor.description or ())
            rows = cursor.fetchall()
            counts[name] = len(rows)
            with (directory / f"{name}.csv").open("x", encoding="utf-8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(columns)
                writer.writerows(rows)
            if name == "jobs":
                job_ids = {str(row[0]) for row in rows}
    claim_times = CsvLog(
        directory / "claim_times.csv", ("job_id", "generation", "elapsed_ms", "pool_checkout_ms")
    )
    try:
        for log_path in (ROOT / "runs" / "logs").glob("worker-*.jsonl*"):
            with log_path.open(encoding="utf-8") as stream:
                for line in stream:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if (
                        row.get("kind") == "claimed"
                        and row.get("job_id") in job_ids
                        and isinstance(row.get("elapsed_ms"), int)
                    ):
                        claim_times.write(
                            {
                                **{key: row[key] for key in ("job_id", "generation", "elapsed_ms")},
                                "pool_checkout_ms": row.get("pool_checkout_ms", ""),
                            }
                        )
    finally:
        claim_times.close()
    return counts


def now() -> str:
    return datetime.now(UTC).isoformat()
