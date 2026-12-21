"""Read-only, bounded local resource and dependency monitor."""

from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime
from typing import Any

import httpx
import psutil
import psycopg

from relayledger.profiles import PROFILES, Profile


def http_status(port: int, path: str) -> int | None:
    if not 1024 <= port <= 65535:
        raise ValueError("Invalid local port")
    try:
        return httpx.get(
            f"http://127.0.0.1:{port}{path}", timeout=1, trust_env=False, follow_redirects=False
        ).status_code
    except httpx.HTTPError:
        return None


def snapshot(profile: Profile, api_port: int = 8000, sink_port: int = 8001) -> dict[str, Any]:
    result: dict[str, Any] = {
        "observed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "profile": profile.name,
        "database_ready": False,
        "api_ready_status": http_status(api_port, "/health/ready"),
        "receiver_ready_status": http_status(sink_port, "/health/ready"),
        "host_available_bytes": psutil.virtual_memory().available,
        "host_cpu_percent": psutil.cpu_percent(interval=0.1),
        "workers": [],
        "queues": None,
        "active_worker_rss_bytes": None,
    }
    try:
        with profile.connect("evaluator") as db:
            result["database_ready"] = True
            rows = db.execute("""
                SELECT boot_id,heartbeat_at,draining,rss_bytes,cpu_ms,
                   heartbeat_at<=clock_timestamp()-interval '15 seconds' AS stale
                FROM sender.workers ORDER BY heartbeat_at DESC LIMIT 100
            """).fetchall()
            result["workers"] = [
                {
                    "boot_id": str(row[0]),
                    "heartbeat_at": row[1].isoformat(),
                    "draining": row[2],
                    "rss_bytes": row[3],
                    "cpu_ms": row[4],
                    "stale": row[5],
                }
                for row in rows
            ]
            result["active_worker_rss_bytes"] = sum(row[3] for row in rows if not row[5])
            queues = db.execute("SELECT state,count(*) FROM sender.jobs GROUP BY state").fetchall()
            result["queues"] = {row[0]: row[1] for row in queues}
    except (psycopg.Error, OSError, ValueError):
        result["database_ready"] = False
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--api-port", type=int, default=8000)
    parser.add_argument("--sink-port", type=int, default=8001)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--interval", type=float, default=2)
    args = parser.parse_args()
    if not 1 <= args.count <= 120 or not 0.5 <= args.interval <= 10:
        parser.error("Use 1–120 samples with interval 0.5–10 seconds")
    profile = Profile(args.profile)
    for index in range(args.count):
        print(json.dumps(snapshot(profile, args.api_port, args.sink_port)), flush=True)
        if index + 1 < args.count:
            time.sleep(args.interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
