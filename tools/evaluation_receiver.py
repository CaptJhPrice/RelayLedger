"""Launch the isolated baseline receiver on an owned loopback port."""

import argparse

import uvicorn

from evaluation.naive import create_naive_receiver
from relayledger.settings import Settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("baseline",), required=True)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    settings = Settings(profile=args.profile, lab_enabled=True, sink_port=args.port)
    uvicorn.run(
        create_naive_receiver(settings),
        host="127.0.0.1",
        port=args.port,
        log_level="warning",
        access_log=False,
        loop="asyncio:SelectorEventLoop",
    )


if __name__ == "__main__":
    main()
