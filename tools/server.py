"""Run the sender API in the foreground, bound to loopback."""

from __future__ import annotations

import argparse

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from relayledger.app import create_app
from relayledger.profiles import PROFILES, ROOT
from relayledger.settings import Settings


def mount_console(app: FastAPI) -> None:
    dist = ROOT / "web" / "dist"
    for name in ("index.html", "replay.html", "assets"):
        if not (dist / name).exists():
            raise ValueError("Build the versioned console before enabling static service")

    async def console() -> FileResponse:
        return FileResponse(dist / "index.html")

    async def replay() -> FileResponse:
        return FileResponse(dist / "replay.html")

    paths = (
        "/",
        "/login",
        "/api-docs",
        "/overview",
        "/events",
        "/events/{event_ref}",
        "/events/{event_ref}/attempts",
        "/workers",
        "/queues",
        "/dead-letters",
        "/tenants",
        "/audit",
        "/settings",
        "/lab",
        "/benchmarks",
        "/compare",
    )
    for path in paths:
        app.add_api_route(path, console, methods=["GET"], include_in_schema=False)
    app.add_api_route("/replay.html", replay, methods=["GET"], include_in_schema=False)
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="console-assets")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--lab",
        action="store_true",
        help="Enable owned laboratory controls only on the lab profile",
    )
    parser.add_argument("--static", action="store_true")
    args = parser.parse_args()
    settings = Settings(profile=args.profile, api_port=args.port, lab_enabled=args.lab)
    app = create_app(settings)
    if args.static:
        mount_console(app)
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=settings.api_port,
        log_level=settings.log_level.lower(),
        access_log=False,
        loop="asyncio:SelectorEventLoop",
    )


if __name__ == "__main__":
    main()
