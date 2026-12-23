"""Check reviewer-facing local links, capture provenance and summary evidence."""

import hashlib
import json
import re
from statistics import median

from relayledger.profiles import ROOT


def main() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8-sig")
    docs = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", ROOT / "SECURITY.md"]
    docs.extend(
        path for path in (ROOT / "docs").rglob("*.md") if "interview-preparation" not in path.parts
    )
    checked = 0
    for path in docs:
        for target in re.findall(r"\]\(([^)\n]+)\)", path.read_text(encoding="utf-8-sig")):
            if target.startswith(("https://", "http://", "mailto:", "#")):
                continue
            destination = (path.parent / target.split("#", 1)[0]).resolve()
            if not destination.exists():
                raise ValueError(f"Missing link in {path.relative_to(ROOT)}: {target}")
            checked += 1
    assets = ROOT / "docs/assets"
    provenance = (assets / "README.md").read_text(encoding="utf-8")
    for path in assets.glob("*.png"):
        if hashlib.sha256(path.read_bytes()).hexdigest() not in provenance:
            raise ValueError(f"Capture provenance mismatch: {path.name}")
    pairs = [
        json.loads((ROOT / "runs/evaluation/pairs" / identity / "pair-report.json").read_text())
        for identity in (
            "89c04e26-8e32-47eb-874d-42dd6957df25",
            "25e03d4d-29d1-4954-8a01-599d4a88a6af",
            "0ada7f45-e7ea-4201-a04d-536c86cb0f88",
        )
    ]
    if not all(pair["verified"] for pair in pairs):
        raise ValueError("Reference report is unverified")
    for lane in ("baseline", "candidate"):
        reports = [pair[lane] for pair in pairs]
        for field in ("accepted", "delivered", "injected_losses", "extra_effects"):
            total = sum(report["correctness"][field] for report in reports)
            if f"{total:,}" not in readme:
                raise ValueError(f"README is missing {lane} {field} total")
        for values in (
            [report["performance"]["throughput"] for report in reports],
            [report["performance"]["end_to_end"]["p95_ms"] for report in reports],
        ):
            if f"{median(values):.2f}" not in readme:
                raise ValueError(f"README is missing {lane} median")
    intro = "\n".join(readme.splitlines()[:34])
    for item in (
        "docs/assets/overview.png",
        "Try the demonstration",
        "Guarantee boundary",
        "Measured evidence",
    ):
        if item not in intro:
            raise ValueError("Reviewer introduction is incomplete")
    print(
        f"Reviewed {checked} local links, verified capture hashes and matched actual reference totals/medians"
    )


if __name__ == "__main__":
    main()
