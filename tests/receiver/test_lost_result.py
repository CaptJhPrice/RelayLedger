"""Discard a real HTTP response after observing the independent receiver commit."""

import socket
import subprocess
import sys
import time
from uuid import uuid4

import httpx

from receiver.auth import DELIVERY_PATH
from relayledger.credentials import resolve_secret
from relayledger.profiles import Profile
from relayledger.signing import sign
from tools.producer import booking_bytes


def test_manual_lost_result_and_fresh_signed_resend() -> None:
    profile = Profile("test")
    key = "test-a-deliver"
    secret = resolve_secret(profile, key, direction="deliver")
    event_id = f"lost-{uuid4().hex}"
    body = booking_bytes(event_id)

    def signed() -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            **sign(secret, "deliver", "POST", DELIVERY_PATH, key, body),
        }

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    command = [sys.executable, "-m", "tools.receiver", "--profile", "test", "--port", str(port)]
    with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as child:
        try:
            base = f"http://127.0.0.1:{port}"
            with httpx.Client(trust_env=False, timeout=2) as client:
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    assert child.poll() is None
                    try:
                        if client.get(base + "/health/ready").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.1)
                else:
                    raise AssertionError("Receiver unavailable")

                # Send via a real socket. Do not receive any response bytes.
                with socket.create_connection(("127.0.0.1", port), timeout=3) as wire:
                    lines = [
                        f"POST {DELIVERY_PATH} HTTP/1.1",
                        f"Host: 127.0.0.1:{port}",
                        f"Content-Length: {len(body)}",
                        "Connection: close",
                    ]
                    lines += [f"{key}: {value}" for key, value in signed().items()]
                    wire.sendall(("\r\n".join(lines) + "\r\n\r\n").encode() + body)
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        with profile.connect("evaluator") as evaluator:
                            stored = evaluator.execute(
                                """
                                SELECT r.receipt_id,r.response_bytes,b.id
                                FROM sink.receipts r JOIN sink.reservations b
                                  ON (r.tenant_id,r.receipt_id)=(b.tenant_id,b.receipt_id)
                                WHERE r.external_event_id=%s
                            """,
                                (event_id,),
                            ).fetchone()
                        if stored is not None:
                            break
                        time.sleep(0.05)
                    else:
                        raise AssertionError("Independent commit was not observed")
                # First response discarded by closing the socket, then re-sign.
                response = client.post(base + DELIVERY_PATH, headers=signed(), content=body)
                assert response.status_code == 200
                assert response.content == stored[1]
                assert response.json()["receipt_id"] == str(stored[0])
                assert response.json()["reservation_id"] == str(stored[2])
            with profile.connect("evaluator") as evaluator:
                result = evaluator.execute(
                    """
                    SELECT count(*) FROM sink.reservations b JOIN sink.receipts r
                      ON (r.tenant_id,r.receipt_id)=(b.tenant_id,b.receipt_id)
                    WHERE r.external_event_id=%s
                """,
                    (event_id,),
                ).fetchone()
                observations = evaluator.execute(
                    """
                    SELECT duplicate FROM sink.observations WHERE receipt_id=%s ORDER BY id
                """,
                    (stored[0],),
                ).fetchall()
            assert result == (1,)
            assert observations == [(False,), (True,)]
        finally:
            child.terminate()
            child.wait(timeout=5)
            with profile.connect("migrator") as db:
                for table in ("observations", "reservations"):
                    db.execute(
                        f"""
                        DELETE FROM sink.{table} c USING sink.receipts r
                        WHERE (c.tenant_id,c.receipt_id)=(r.tenant_id,r.receipt_id)
                            AND r.external_event_id=%s
                    """,
                        (event_id,),
                    )
                db.execute("DELETE FROM sink.receipts WHERE external_event_id=%s", (event_id,))
