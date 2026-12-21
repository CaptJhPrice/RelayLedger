"""Create and clean uniquely named disposable UI test data via the actual API."""

from __future__ import annotations

import argparse
import json
import re
import socket
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import UUID

import httpx

from relayledger.credentials import resolve_secret
from relayledger.processes import stop_owned_process
from relayledger.profiles import Profile
from relayledger.signing import sign
from tools.producer import booking_bytes


def scope(event_id: str) -> None:
    if not event_id.startswith("ui-") or len(event_id) > 64:
        raise ValueError("UI fixture requires uniquely named ui- event")


def submit(event_id: str, deliver: bool, outcome: str | None = None) -> dict[str, object]:
    scope(event_id)
    profile = Profile("test")
    key = "test-a-ingest"
    body = booking_bytes(event_id)
    path = "/api/v1/events"
    headers = {
        "Content-Type": "application/json",
        **sign(resolve_secret(profile, key), "ingest", "POST", path, key, body),
    }
    response = httpx.post(
        "http://127.0.0.1:8000" + path, headers=headers, content=body, trust_env=False, timeout=5
    )
    if response.status_code != 202:
        raise RuntimeError("UI test fixture was not newly accepted")
    event_ref = response.json()["event_ref"]
    result: dict[str, object] = {"event_id": event_id, "event_ref": event_ref}
    if not deliver and outcome is None:
        return result
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    children = []
    server = None
    thread = None
    try:
        if outcome:
            status = 409 if outcome == "dead" else 429

            class Peer(BaseHTTPRequestHandler):
                def do_POST(self) -> None:
                    self.rfile.read(int(self.headers.get("Content-Length", "0")))
                    self.send_response(status)
                    if status == 429:
                        self.send_header("Retry-After", "90")
                    self.send_header("Content-Length", "0")
                    self.end_headers()

                def log_message(self, format: str, *args: object) -> None:
                    pass

            server = ThreadingHTTPServer(("127.0.0.1", port), Peer)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
        else:
            receiver = subprocess.Popen(
                [sys.executable, "-m", "tools.receiver", "--profile", "test", "--port", str(port)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            children.append(receiver)
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if receiver.poll() is not None:
                    raise RuntimeError("Fixture receiver exited")
                try:
                    if (
                        httpx.get(
                            f"http://127.0.0.1:{port}/health/ready", timeout=1, trust_env=False
                        ).status_code
                        == 200
                    ):
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.1)
            else:
                raise TimeoutError("Fixture receiver readiness timed out")
        worker = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "tools.worker",
                "--profile",
                "test",
                "--sink-port",
                str(port),
                "--concurrency",
                "1",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        children.append(worker)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if worker.poll() is not None:
                raise RuntimeError("Fixture worker exited")
            with profile.connect("evaluator") as db:
                delivered = db.execute(
                    """
                    SELECT j.id,j.state,j.receipt_id,j.generation,a.worker_id FROM sender.jobs j
                    JOIN sender.attempts a ON (a.tenant_id,a.job_id,a.generation)=(j.tenant_id,j.id,j.generation)
                    WHERE j.event_id=%s
                """,
                    (UUID(event_ref),),
                ).fetchone()
            if delivered and delivered[1] == (outcome or "delivered"):
                result.update(
                    job_id=str(delivered[0]),
                    receipt_id=str(delivered[2]) if delivered[2] else None,
                    generation=delivered[3],
                    worker_id=str(delivered[4]),
                )
                return result
            time.sleep(0.2)
        raise TimeoutError("Fixture delivery timed out")
    finally:
        for child in reversed(children):
            stop_owned_process(child)
        if server and thread:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


def cleanup(event_id: str) -> None:
    scope(event_id)
    profile = Profile("test")
    with profile.connect("migrator") as db:
        tenant = db.execute("SELECT id FROM sender.tenants WHERE slug='synthetic-a'").fetchone()
        if tenant is None:
            raise RuntimeError("Test tenant absent")
        params = (tenant[0], event_id)
        for table in ("replay_commands", "late_observations", "attempts", "transitions"):
            db.execute(
                f"""
                DELETE FROM sender.{table} c USING sender.jobs j,sender.events e
                WHERE (c.tenant_id,c.job_id)=(j.tenant_id,j.id) AND (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
                  AND e.tenant_id=%s AND e.external_event_id=%s
            """,
                params,
            )
        db.execute(
            """
            DELETE FROM sender.audit c USING sender.jobs j,sender.events e
            WHERE (c.tenant_id,c.target_id)=(j.tenant_id,j.id) AND (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
              AND e.tenant_id=%s AND e.external_event_id=%s
        """,
            params,
        )
        db.execute(
            """
            DELETE FROM sender.jobs j USING sender.events e WHERE (j.tenant_id,j.event_id)=(e.tenant_id,e.id)
              AND e.tenant_id=%s AND e.external_event_id=%s
        """,
            params,
        )
        db.execute("DELETE FROM sender.events WHERE tenant_id=%s AND external_event_id=%s", params)
        for table in ("observations", "reservations"):
            db.execute(
                f"""
                DELETE FROM sink.{table} c USING sink.receipts r WHERE (c.tenant_id,c.receipt_id)=(r.tenant_id,r.receipt_id)
                  AND r.tenant_id=%s AND r.external_event_id=%s
            """,
                params,
            )
        db.execute("DELETE FROM sink.receipts WHERE tenant_id=%s AND external_event_id=%s", params)


def cleanup_tenant(slug: str) -> None:
    if not slug.startswith("ui-tenant-") or len(slug) != 28:
        raise ValueError("Expected an owned UI tenant slug")
    profile = Profile("test")
    with profile.connect("migrator") as db:
        tenant = db.execute("SELECT id FROM sender.tenants WHERE slug=%s", (slug,)).fetchone()
        if tenant is None:
            return
        params = (tenant[0],)
        secrets = db.execute(
            "SELECT secret_ref FROM sender.credentials WHERE tenant_id=%s", params
        ).fetchall()
        count = db.execute(
            "SELECT count(*) FROM sender.events WHERE tenant_id=%s", params
        ).fetchone()
        if count is None or count[0]:
            raise RuntimeError("UI tenant contains events; manual investigation required")
        if any(re.fullmatch(r"k-[0-9a-f]{32}", reference) is None for (reference,) in secrets):
            raise ValueError("Unexpected credential reference")
        for table in (
            "signed_requests",
            "credentials",
            "audit",
            "memberships",
            "scheduler",
            "limits",
        ):
            db.execute(f"DELETE FROM sender.{table} WHERE tenant_id=%s", params)
        db.execute("DELETE FROM sender.tenants WHERE id=%s", params)
    for (reference,) in secrets:
        (profile.credential_path.parent / "test-secrets" / "ingest" / f"{reference}.key").unlink(
            missing_ok=True
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("submit", "cleanup", "cleanup-tenant"))
    parser.add_argument("--event-id")
    parser.add_argument("--slug")
    parser.add_argument("--deliver", action="store_true")
    parser.add_argument("--outcome", choices=("dead", "retry_wait"))
    args = parser.parse_args()
    if args.action == "cleanup-tenant":
        if args.slug is None:
            parser.error("--slug required")
        cleanup_tenant(args.slug)
        return
    if args.event_id is None:
        parser.error("--event-id required")
    if args.action == "submit":
        print(json.dumps(submit(args.event_id, args.deliver, args.outcome)))
    else:
        cleanup(args.event_id)


if __name__ == "__main__":
    main()
