"""Run a bounded local worker process. Ctrl+C drains claims."""

import argparse
import asyncio
import signal
from pathlib import Path

from relayledger.database import make_engine
from relayledger.profiles import PROFILES
from relayledger.settings import Settings
from relayledger.worker.runtime import Worker


async def run(settings: Settings, drain_file: Path | None = None) -> None:
    engine = make_engine(settings.database, "worker")
    worker = Worker(settings, engine)
    loop = asyncio.get_running_loop()

    def stop(signum: int, frame: object) -> None:
        loop.call_soon_threadsafe(worker.request_drain)

    async def watch_drain() -> None:
        while not worker.draining.is_set():
            if drain_file is not None and drain_file.is_file():
                worker.request_drain()
                return
            await asyncio.sleep(0.1)

    watcher = asyncio.create_task(watch_drain()) if drain_file is not None else None
    previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        print(f"Worker started (boot {worker.boot_id}); Ctrl+C to drain", flush=True)
        await worker.run()
    finally:
        if watcher:
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--sink-port", type=int, default=8001)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--proxy-port", type=int, default=8002)
    parser.add_argument("--lab", action="store_true")
    parser.add_argument("--drain-file", type=Path)
    args = parser.parse_args()
    settings = Settings(
        profile=args.profile,
        sink_port=args.sink_port,
        worker_concurrency=args.concurrency,
        proxy_port=args.proxy_port,
        lab_enabled=args.lab,
    )
    asyncio.run(run(settings, args.drain_file), loop_factory=asyncio.SelectorEventLoop)


if __name__ == "__main__":
    main()
