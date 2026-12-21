"""Run a bounded local worker process. Ctrl+C drains claims."""

import argparse
import asyncio
import signal

from relayledger.database import make_engine
from relayledger.profiles import PROFILES
from relayledger.settings import Settings
from relayledger.worker.runtime import Worker


async def run(settings: Settings) -> None:
    engine = make_engine(settings.database, "worker")
    worker = Worker(settings, engine)
    loop = asyncio.get_running_loop()

    def stop(signum: int, frame: object) -> None:
        loop.call_soon_threadsafe(worker.request_drain)

    previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        print(f"Worker started (boot {worker.boot_id}); Ctrl+C to drain", flush=True)
        await worker.run()
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--sink-port", type=int, default=8001)
    parser.add_argument("--concurrency", type=int, default=2)
    args = parser.parse_args()
    settings = Settings(
        profile=args.profile, sink_port=args.sink_port, worker_concurrency=args.concurrency
    )
    asyncio.run(run(settings), loop_factory=asyncio.SelectorEventLoop)


if __name__ == "__main__":
    main()
