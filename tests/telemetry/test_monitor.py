import socket
import subprocess
import sys
import time

from relayledger.processes import owned_descendants, stop_owned_process
from relayledger.profiles import Profile
from tools.monitor.__main__ import snapshot


def test_actual_worker_outage_becomes_stale():
    profile = Profile("queue")
    with socket.socket() as a, socket.socket() as b:
        a.bind(("127.0.0.1", 0))
        b.bind(("127.0.0.1", 0))
        api_port, sink_port = a.getsockname()[1], b.getsockname()[1]
    child = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "tools.worker",
            "--profile",
            "queue",
            "--concurrency",
            "1",
            "--sink-port",
            str(sink_port),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    boot = None
    try:
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            assert child.poll() is None
            owned_ids = [child.pid, *[descendant.pid for descendant in owned_descendants(child)]]
            with profile.connect("evaluator") as db:
                row = db.execute(
                    "SELECT boot_id FROM sender.workers WHERE process_id=ANY(%s) ORDER BY started_at DESC LIMIT 1",
                    (owned_ids,),
                ).fetchone()
            if row:
                boot = str(row[0])
                break
            time.sleep(0.2)
        assert boot
        before = snapshot(profile, api_port, sink_port)
        assert before["database_ready"] and before["api_ready_status"] is None
        assert any(row["boot_id"] == boot and not row["stale"] for row in before["workers"])
        stop_owned_process(child)
        start = time.monotonic()
        while time.monotonic() - start < 19:
            after = snapshot(profile, api_port, sink_port)
            row = next(item for item in after["workers"] if item["boot_id"] == boot)
            if row["stale"]:
                break
            time.sleep(0.5)
        else:
            raise AssertionError("Stopped worker was not marked stale")
        assert after["database_ready"] and row["stale"]
        print(
            f"Stopped owned worker was observed stale after {time.monotonic() - start:.2f} seconds; PostgreSQL remained ready."
        )
    finally:
        if child.poll() is None:
            stop_owned_process(child)
