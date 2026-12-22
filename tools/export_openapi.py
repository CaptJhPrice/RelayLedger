"""Export actual sender OpenAPI without starting a listener."""

import argparse
import json
import subprocess
import sys
import tempfile

from relayledger.app import create_app
from relayledger.profiles import ROOT
from relayledger.settings import Settings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "runs" / "openapi.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(create_app(Settings(profile="test")).openapi(), indent=2), encoding="utf-8"
    )
    print("OpenAPI schema exported to runs/openapi.json")
    if not args.check:
        return 0
    suffix = ".cmd" if sys.platform == "win32" else ""
    binaries = ROOT / "web" / "node_modules" / ".bin"
    with tempfile.TemporaryDirectory(dir=path.parent) as temporary:
        generated = path.parent / temporary / "schema.ts"
        subprocess.run(
            (
                str(binaries / ("openapi-typescript" + suffix)),
                str(path),
                "--output",
                str(generated),
            ),
            cwd=ROOT,
            check=True,
        )
        subprocess.run(
            (str(binaries / ("prettier" + suffix)), "--write", str(generated)),
            cwd=ROOT / "web",
            check=True,
        )
        tracked = ROOT / "web" / "src" / "api" / "schema.ts"
        if generated.read_text(encoding="utf-8") != tracked.read_text(encoding="utf-8"):
            print("Generated OpenAPI contract drift", file=sys.stderr)
            return 1
    print("Generated OpenAPI contract matches")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
