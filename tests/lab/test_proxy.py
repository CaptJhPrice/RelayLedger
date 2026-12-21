import asyncio
import socket
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text

from lab.coordinator import (
    Action,
    ChildRole,
    OwnedChildren,
    RunControl,
    RunRequest,
    Scenario,
    control_run,
    create_run,
)
from lab.proxy import FaultProxy
from relayledger.credentials import resolve_secret
from relayledger.database import make_engine
from relayledger.settings import Settings
from relayledger.signing import sign
from relayledger.worker.dispatch import DELIVERY_PATH
from tools.producer import booking_bytes


@dataclass
class ProxyFixture:
    proxy: FaultProxy
    event_id: str
    body: bytes
    url: str

    def headers(self) -> dict[str, str]:
        secret = resolve_secret(self.proxy.settings.database, "lab-a-deliver", direction="deliver")
        return {
            "Content-Type": "application/json",
            **sign(secret, "deliver", "POST", DELIVERY_PATH, "lab-a-deliver", self.body),
        }


@pytest.fixture
async def proxy_factory():
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def launch(scenario: Scenario, seed: int = 41) -> AsyncIterator[ProxyFixture]:
        with socket.socket() as receiver_probe, socket.socket() as proxy_probe:
            receiver_probe.bind(("127.0.0.1", 0))
            proxy_probe.bind(("127.0.0.1", 0))
            sink_port = receiver_probe.getsockname()[1]
            proxy_port = proxy_probe.getsockname()[1]
        settings = Settings(
            profile="lab", lab_enabled=True, sink_port=sink_port, proxy_port=proxy_port
        )
        journal = make_engine(settings.database, "lab")
        evaluator = make_engine(settings.database, "evaluator")
        owner = uuid4()
        run = None
        children = None
        proxy = None
        try:
            run = await create_run(
                settings, journal, owner, RunRequest(scenario=scenario, seed=seed)
            )
            run = await control_run(
                settings,
                journal,
                run.run_id,
                owner,
                RunControl(action=Action.START, expected_version=run.control_version),
            )
            children = OwnedChildren(settings, run.run_id)
            child = await asyncio.to_thread(children.launch, ChildRole.RECEIVER)
            deadline = time.monotonic() + 15
            async with httpx.AsyncClient(trust_env=False, timeout=1) as client:
                while time.monotonic() < deadline:
                    assert child.poll() is None
                    try:
                        if (
                            await client.get(f"http://127.0.0.1:{sink_port}/health/ready")
                        ).status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    await asyncio.sleep(0.1)
                else:
                    raise AssertionError("Receiver unavailable")
            proxy = FaultProxy(settings, run.run_id, scenario, seed, journal, evaluator)
            await proxy.start()
            event_id = f"lab-{run.run_id.hex}"
            yield ProxyFixture(
                proxy,
                event_id,
                booking_bytes(event_id),
                f"http://127.0.0.1:{proxy_port}{DELIVERY_PATH}",
            )
        finally:
            if proxy is not None:
                await proxy.close()
            if children is not None:
                await asyncio.to_thread(children.close)
            if run is not None and run.status in ("running", "created", "paused"):
                await control_run(
                    settings,
                    journal,
                    run.run_id,
                    owner,
                    RunControl(action=Action.CANCEL, expected_version=run.control_version),
                )
            await evaluator.dispose()
            await journal.dispose()

    return launch


@pytest.mark.asyncio
async def test_commit_aware_proxy_drops_once_and_preserves_receipt(proxy_factory) -> None:
    async with proxy_factory(Scenario.LOST_ACK) as f:
        async with httpx.AsyncClient(trust_env=False, timeout=5) as client:
            with pytest.raises(httpx.TransportError):
                await client.post(f.url, content=f.body, headers=f.headers())
            async with f.proxy.evaluator.connect() as db:
                proof = (
                    await db.execute(
                        text("""
                    SELECT r.receipt_id,r.response_bytes,b.id FROM sink.receipts r
                     JOIN sink.reservations b ON (r.tenant_id,r.receipt_id)=(b.tenant_id,b.receipt_id)
                     WHERE r.external_event_id=:event
                """),
                        {"event": f.event_id},
                    )
                ).one()
            second = await client.post(f.url, content=f.body, headers=f.headers())
            assert second.status_code == 200 and second.content == proof[1]
            assert second.json()["receipt_id"] == str(proof[0])
        async with f.proxy.journal.connect() as db:
            kinds = (
                (
                    await db.execute(
                        text(
                            "SELECT kind FROM lab.observations WHERE run_id=:run ORDER BY ordinal"
                        ),
                        {"run": f.proxy.run_id},
                    )
                )
                .scalars()
                .all()
            )
        assert kinds == [
            "proxy_received",
            "receiver_commit",
            "proxy_drop",
            "proxy_received",
            "receiver_commit",
        ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario,statuses",
    [(Scenario.RATE_LIMIT, [429, 200]), (Scenario.SERVER_ERROR, [500, 503, 200])],
)
async def test_deterministic_status_schedule_then_success(
    proxy_factory, scenario, statuses
) -> None:
    async with (
        proxy_factory(scenario) as f,
        httpx.AsyncClient(trust_env=False, timeout=5) as client,
    ):
        received = []
        for expected in statuses:
            response = await client.post(f.url, content=f.body, headers=f.headers())
            received.append(response.status_code)
            if expected == 429:
                assert response.headers["retry-after"] == "2"
        assert received == statuses
