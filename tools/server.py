"""Run the sender API in the foreground, bound to loopback."""

from __future__ import annotations

import argparse

import uvicorn

from relayledger.app import create_app
from relayledger.profiles import PROFILES
from relayledger.settings import Settings


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--lab",
        action="store_true",
        help="Enable owned laboratory controls only on the lab profile",
    )
    args = parser.parse_args()
    settings = Settings(profile=args.profile, api_port=args.port, lab_enabled=args.lab)
    uvicorn.run(
        create_app(settings),
        host="127.0.0.1",
        port=settings.api_port,
        log_level=settings.log_level.lower(),
        access_log=False,
        loop="asyncio:SelectorEventLoop",
    )


if __name__ == "__main__":
    main()
