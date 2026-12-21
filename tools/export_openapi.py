"""Export actual sender OpenAPI without starting a listener."""

import json

from relayledger.app import create_app
from relayledger.profiles import ROOT
from relayledger.settings import Settings


def main() -> None:
    path = ROOT / "runs" / "openapi.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(create_app(Settings(profile="test")).openapi(), indent=2), encoding="utf-8"
    )
    print("OpenAPI schema exported to runs/openapi.json")


if __name__ == "__main__":
    main()
