"""Export and serve an immutable, loopback-only static replay distribution."""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import shutil
import zipfile
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath

from evaluation.artifacts import atomic_json
from relayledger.profiles import ROOT

BUNDLES = ROOT / "runs" / "replay-bundles"


def sha(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


class ReplayAssets(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.paths: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        target = (
            values.get("src") if tag == "script" else values.get("href") if tag == "link" else None
        )
        if target:
            path = PurePosixPath(target)
            if not target.startswith("/assets/") or len(path.parts) != 3 or ".." in path.parts:
                raise ValueError("Replay contains an unapproved resource reference")
            self.paths.add(target.removeprefix("/"))


def verify(bundle: Path) -> Path:
    site = bundle / "site"
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    actual = {
        file.relative_to(site).as_posix(): sha(file) for file in site.rglob("*") if file.is_file()
    }
    if actual != manifest["files"] or sha(bundle / "replay.zip") != manifest["archive_sha256"]:
        raise ValueError("Static replay export integrity mismatch")
    with zipfile.ZipFile(bundle / "replay.zip") as archive:
        if sorted(archive.namelist()) != sorted(actual):
            raise ValueError("Replay archive inventory differs")
        for name, expected in actual.items():
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                raise ValueError("Replay archive content differs")
    return site


def export() -> Path:
    dist = ROOT / "web" / "dist"
    page = dist / "replay.html"
    parser = ReplayAssets()
    parser.feed(page.read_text(encoding="utf-8"))
    files = {name: sha(dist / name) for name in sorted({"replay.html", *parser.paths})}
    identity = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()[:20]
    bundle = BUNDLES / identity
    if not bundle.exists():
        site = bundle / "site"
        site.mkdir(parents=True)
        for name in files:
            target = site / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dist / name, target)
        with zipfile.ZipFile(bundle / "replay.zip", "x", zipfile.ZIP_DEFLATED) as archive:
            for name in files:
                archive.write(site / name, name)
        atomic_json(
            bundle / "manifest.json",
            {"bundle": identity, "files": files, "archive_sha256": sha(bundle / "replay.zip")},
        )
    verify(bundle)
    atomic_json(BUNDLES / "latest.json", {"bundle": identity})
    return bundle


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("export", "verify", "serve"))
    args = parser.parse_args()
    if args.command == "export":
        bundle = export()
    else:
        name = json.loads((BUNDLES / "latest.json").read_text())["bundle"]
        if len(name) != 20 or any(c not in "0123456789abcdef" for c in name):
            raise ValueError("Invalid replay bundle identifier")
        bundle = BUNDLES / name
    site = verify(bundle)
    print(f"Replay bundle {bundle.name}: {sha(bundle / 'replay.zip')}", flush=True)
    if args.command == "serve":
        handler = functools.partial(SimpleHTTPRequestHandler, directory=site)
        with ThreadingHTTPServer(("127.0.0.1", 5174), handler) as server:
            server.serve_forever()


if __name__ == "__main__":
    main()
