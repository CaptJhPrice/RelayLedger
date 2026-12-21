"""Collect and independently verify the recorded controlled-scenario matrix."""

import argparse
import json

from lab.reports import collect, verify_matrix


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("collect", "verify"))
    args = parser.parse_args()
    entries = collect() if args.action == "collect" else verify_matrix()
    print(json.dumps({"verified_runs": len(entries), "entries": entries}, indent=2))


if __name__ == "__main__":
    main()
