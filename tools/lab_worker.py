"""Controlled crash-barrier child for one isolated lab run."""

import argparse
import asyncio
import os
from uuid import UUID, uuid4

from lab.coordinator import BarrierStage
from relayledger.database import make_engine
from relayledger.queue import claim_one
from relayledger.settings import Settings
from relayledger.worker.dispatch import delivery_client, dispatch


async def run(settings: Settings, run_id: UUID, stage: BarrierStage) -> None:
    engine = make_engine(settings.database, "worker")
    try:
        claim = await claim_one(engine, uuid4(), lease_seconds=3)
        if claim is None or not claim.external_event_id.startswith(f"lab-{run_id.hex}"):
            raise RuntimeError("Run claim scope mismatch")
        if stage != BarrierStage.CLAIM:
            async with delivery_client(1) as client:
                result = await dispatch(engine, client, settings, claim)
            if stage == BarrierStage.COMMIT and result.receipt is None:
                raise RuntimeError("Receiver receipt barrier absent")
            if stage == BarrierStage.LOST_ACK and (
                result.receipt is not None or result.error_code is None
            ):
                raise RuntimeError("Lost response barrier absent")
        os._exit(17)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("lab",), required=True)
    parser.add_argument("--run-id", type=UUID, required=True)
    parser.add_argument("--stage", type=BarrierStage, choices=list(BarrierStage), required=True)
    parser.add_argument("--sink-port", type=int, required=True)
    parser.add_argument("--proxy-port", type=int, required=True)
    args = parser.parse_args()
    settings = Settings(
        profile="lab", lab_enabled=True, sink_port=args.sink_port, proxy_port=args.proxy_port
    )
    asyncio.run(run(settings, args.run_id, args.stage), loop_factory=asyncio.SelectorEventLoop)


if __name__ == "__main__":
    main()
