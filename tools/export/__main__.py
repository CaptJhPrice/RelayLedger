"""Export a verified completed local lab report as a static sanitized recording."""

from __future__ import annotations

import argparse
from pathlib import Path
from uuid import UUID

from lab.coordinator import RunState
from lab.recording import load_recording, markdown
from relayledger.profiles import Profile


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True, type=UUID)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    with Profile("lab").connect("lab") as connection:
        from psycopg.rows import dict_row

        with connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SELECT * FROM lab.control WHERE run_id=%s", (args.run_id,))
            row = cursor.fetchone()
    if row is None:
        raise ValueError("Run unavailable")
    envelope = load_recording(RunState.model_validate(row))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Use exclusive creation so an existing recording is never silently replaced.
    with args.output.open("x", encoding="utf-8") as file:
        file.write(envelope.model_dump_json(indent=2) + "\n")
    with args.output.with_suffix(".md").open("x", encoding="utf-8") as file:
        file.write(markdown(envelope))
    print(f"Recorded {len(envelope.recording.facts)} facts; SHA256 {envelope.sha256}")


if __name__ == "__main__":
    main()
