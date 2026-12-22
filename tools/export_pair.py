"""Export a sanitized immutable demonstration from a verified completed pair."""

import argparse
import json
from pathlib import Path
from uuid import UUID

from evaluation.reports.pairs import pair_directory, validate_pair
from evaluation.reports.reconcile import load_json
from relayledger.signing import digest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair-id", required=True, type=UUID)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    pair = validate_pair(args.pair_id)
    if not pair.verified or not pair.demo:
        raise ValueError("Verified paired demonstration unavailable")
    recording = load_json(pair_directory(args.pair_id) / "paired-demo.json")
    recording.update(preset=pair.preset, seed=pair.seed)
    content = json.dumps(
        recording, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(
            {"recording": recording, "sha256": digest(content)}, file, indent=2, ensure_ascii=False
        )
        file.write("\n")
    print("Recorded paired demonstration SHA256", digest(content))


if __name__ == "__main__":
    main()
