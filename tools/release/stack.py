"""Owned loopback API, receiver and worker stack with bounded drain."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Self
from uuid import uuid4

import httpx
import psutil

from relayledger.credentials import resolve_secret
from relayledger.processes import stop_owned_process
from relayledger.profiles import DATA_ROOT, ROOT, Profile
from relayledger.signing import sign
from tools.producer import booking_bytes


@contextmanager
def release_lock() -> Iterator[None]:
    path = DATA_ROOT / ".private" / "release-operation.lock"
    with path.open("a+b") as stream:
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError(
                "An owned stack or release maintenance operation is active"
            ) from error
        try:
            yield
        finally:
            stream.seek(0)
            if sys.platform == "win32":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def require_free(port: int) -> None:
    with socket.socket() as server:
        server.bind(("127.0.0.1", port))


class Stack:
    def __init__(self, source: Path, profile: Profile, api_port: int, sink_port: int) -> None:
        if profile.name not in ("demo", "release") or api_port == sink_port:
            raise ValueError("Choose a normal synthetic release profile and distinct ports")
        self.source = source.resolve()
        self.profile = profile
        self.api_port = api_port
        self.sink_port = sink_port
        self.directory = DATA_ROOT / "runs" / "release-stack" / uuid4().hex
        self.directory.mkdir(parents=True)
        self.drain = self.directory / "worker-drain"
        self.children: dict[str, subprocess.Popen[bytes]] = {}

    def spawn(self, role: str, module: str, *args: str) -> None:
        env = dict(
            os.environ,
            RL_DATA_ROOT=str(DATA_ROOT),
            PYTHONPATH=str(self.source / "src"),
            PYTHONDONTWRITEBYTECODE="1",
        )
        with (self.directory / (role + ".log")).open("wb") as output:
            self.children[role] = subprocess.Popen(
                [sys.executable, "-m", module, "--profile", self.profile.name, *args],
                cwd=self.source,
                env=env,
                stdout=output,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )

    def wait_ready(self, role: str, port: int) -> None:
        deadline = time.monotonic() + 30
        with httpx.Client(timeout=1, trust_env=False) as client:
            while time.monotonic() < deadline:
                if self.children[role].poll() is not None:
                    raise RuntimeError(
                        f"Owned {role} exited before readiness; inspect {self.directory}"
                    )
                try:
                    if client.get(f"http://127.0.0.1:{port}/health/ready").status_code == 200:
                        return
                except httpx.HTTPError:
                    pass
                time.sleep(0.2)
        raise RuntimeError(f"Owned {role} readiness timed out")

    def __enter__(self) -> Self:
        require_free(self.api_port)
        require_free(self.sink_port)
        with self.profile.connect("migrator") as db:
            db.execute("SELECT 1")
        try:
            self.spawn("receiver", "tools.receiver", "--port", str(self.sink_port))
            self.wait_ready("receiver", self.sink_port)
            self.spawn("api", "tools.server", "--port", str(self.api_port), "--static")
            self.wait_ready("api", self.api_port)
            self.spawn(
                "worker",
                "tools.worker",
                "--sink-port",
                str(self.sink_port),
                "--drain-file",
                str(self.drain),
            )
            return self
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        # Freeze ingress before requesting a bounded drain, then stop the receiver.
        try:
            if "api" in self.children:
                stop_owned_process(self.children.pop("api"))
        finally:
            try:
                worker = self.children.pop("worker", None)
                if worker is not None:
                    self.drain.touch(exist_ok=True)
                    try:
                        worker.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        stop_owned_process(worker)
            finally:
                if "receiver" in self.children:
                    stop_owned_process(self.children.pop("receiver"))

    def __exit__(self, *_: object) -> None:
        self.close()

    def health(self) -> None:
        with httpx.Client(timeout=5, trust_env=False) as client:
            base = f"http://127.0.0.1:{self.api_port}"
            for path in ("/", "/overview", "/replay.html"):
                response = client.get(base + path)
                response.raise_for_status()
                if "text/html" not in response.headers.get("content-type", ""):
                    raise RuntimeError("Static console is unavailable")
            if client.get(base + "/api/v1/not-a-route").status_code != 404:
                raise RuntimeError("Unknown API requests must remain 404")

    def smoke(self, event_id: str) -> None:
        self.health()
        body = booking_bytes(event_id)
        key = f"{self.profile.name}-a-ingest"
        path = "/api/v1/events"
        headers = sign(resolve_secret(self.profile, key), "ingest", "POST", path, key, body)
        headers["Content-Type"] = "application/json"
        with httpx.Client(timeout=5, trust_env=False) as client:
            event_ref = None
            for status in (202, 200):
                response = client.post(
                    f"http://127.0.0.1:{self.api_port}{path}", headers=headers, content=body
                )
                if response.status_code != status:
                    raise RuntimeError(f"Smoke submission returned HTTP {response.status_code}")
                received_ref = response.json()["event_ref"]
                if event_ref is not None and event_ref != received_ref:
                    raise RuntimeError("Duplicate smoke submission changed the event reference")
                event_ref = received_ref
                headers = sign(resolve_secret(self.profile, key), "ingest", "POST", path, key, body)
                headers["Content-Type"] = "application/json"
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            with self.profile.connect("migrator") as db:
                jobs = db.execute(
                    """
                    SELECT j.state FROM sender.jobs j JOIN sender.events e
                    ON (j.tenant_id,j.event_id)=(e.tenant_id,e.id) WHERE e.external_event_id=%s
                """,
                    (event_id,),
                ).fetchall()
                effects = db.execute(
                    """
                    SELECT count(*) FROM sink.receipts r JOIN sink.reservations b
                    ON (r.tenant_id,r.receipt_id)=(b.tenant_id,b.receipt_id)
                    WHERE r.external_event_id=%s
                """,
                    (event_id,),
                ).fetchone()
            if jobs == [("delivered",)] and effects == (1,):
                return
            time.sleep(0.2)
        raise RuntimeError("Smoke did not reconcile one delivered job and effect")


def control_file(profile: Profile) -> Path:
    return DATA_ROOT / ".private" / f"stack-{profile.name}.json"


def owns_controller(record: dict[str, object]) -> bool:
    try:
        pid = int(str(record["pid"]))
        return psutil.Process(pid).create_time() == float(str(record["created"]))
    except (psutil.Error, KeyError, ValueError):
        return False


def serve(profile: Profile, source: Path = ROOT, port: int = 8000, sink_port: int = 8001) -> None:
    control = control_file(profile)
    if control.is_file():
        existing = json.loads(control.read_text(encoding="utf-8"))
        if owns_controller(existing):
            raise RuntimeError("An owned supervisor is already running")
        control.rename(control.with_name(control.stem + "-stale-" + uuid4().hex + ".json"))
    stack = Stack(source, profile, port, sink_port)
    stop = stack.directory / "stop-request"
    record = {"pid": os.getpid(), "created": psutil.Process().create_time(), "stop": str(stop)}
    with control.open("x", encoding="utf-8") as stream:
        json.dump(record, stream)
    try:
        with stack:
            stack.health()
            print(
                f"Console http://127.0.0.1:{port}; stop with rl stop --profile {profile.name}",
                flush=True,
            )
            while not stop.is_file():
                if any(child.poll() is not None for child in stack.children.values()):
                    raise RuntimeError("A managed service exited; inspect owned logs")
                time.sleep(0.2)
    except KeyboardInterrupt:
        pass
    finally:
        control.unlink(missing_ok=True)


def stop(profile: Profile) -> None:
    control = control_file(profile)
    if not control.is_file():
        print("No owned stack is running")
        return
    record = json.loads(control.read_text(encoding="utf-8"))
    if not owns_controller(record):
        raise RuntimeError("Stale stack record; no process was signaled")
    target = Path(str(record["stop"])).resolve()
    if target.name != "stop-request" or not target.is_relative_to(
        DATA_ROOT / "runs" / "release-stack"
    ):
        raise RuntimeError("Untrusted stop target")
    target.touch(exist_ok=True)
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if not control.exists():
            print("Owned stack stopped")
            return
        time.sleep(0.2)
    raise RuntimeError("Owned stack stop timed out; inspect its logs")
