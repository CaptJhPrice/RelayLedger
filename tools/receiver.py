"""Run the isolated booking receiver on loopback in the foreground."""

import argparse

import uvicorn

from receiver.app import create_receiver
from relayledger.profiles import PROFILES
from relayledger.settings import Settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    settings = Settings(profile=args.profile, sink_port=args.port)
    uvicorn.run(
        create_receiver(settings),
        host="127.0.0.1",
        port=settings.sink_port,
        access_log=False,
        loop="asyncio:SelectorEventLoop",
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
