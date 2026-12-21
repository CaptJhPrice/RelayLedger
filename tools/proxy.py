"""Run an explicitly scoped lab proxy process."""

import argparse
import asyncio
from uuid import UUID

from sqlalchemy import text

from lab.coordinator import Scenario
from lab.proxy import FaultProxy
from relayledger.database import make_engine
from relayledger.settings import Settings


async def run(settings: Settings, run_id: UUID) -> None:
    journal = make_engine(settings.database, "lab")
    evaluator = make_engine(settings.database, "evaluator")
    proxy = None
    try:
        async with journal.connect() as connection:
            row = (
                (
                    await connection.execute(
                        text("""
                SELECT scenario,seed FROM lab.control WHERE run_id=:run AND status IN ('running','paused')
            """),
                        {"run": run_id},
                    )
                )
                .mappings()
                .one()
            )
        proxy = FaultProxy(
            settings, run_id, Scenario(row["scenario"]), row["seed"], journal, evaluator
        )
        await proxy.start()
        assert proxy.server is not None
        await proxy.server.serve_forever()
    finally:
        if proxy is not None:
            await proxy.close()
        await evaluator.dispose()
        await journal.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("lab",), required=True)
    parser.add_argument("--run-id", type=UUID, required=True)
    parser.add_argument("--port", type=int, default=8002)
    parser.add_argument("--sink-port", type=int, default=8001)
    args = parser.parse_args()
    asyncio.run(
        run(
            Settings(
                profile="lab", lab_enabled=True, proxy_port=args.port, sink_port=args.sink_port
            ),
            args.run_id,
        ),
        loop_factory=asyncio.SelectorEventLoop,
    )


if __name__ == "__main__":
    main()
