"""Sanitized immutable replay artifacts from persisted, verified observations."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from lab.coordinator import Manifest, RunState, manifest_path
from lab.presentation import project
from lab.reports import validate_report, verify_durable
from relayledger.signing import WireError, digest


class RecordedFact(BaseModel):
    key: str
    track: str
    title: str
    detail: str
    relative_ms: int
    receipt_ref: str | None = None
    worker_ref: str | None = None
    generation: int | None = None
    attempt: int | None = None
    retry_due_ms: int | None = None


class Recording(BaseModel):
    schema_version: Literal[1] = 1
    label: Literal["Recorded synthetic run"] = "Recorded synthetic run"
    run_ref: str
    scenario: str
    seed: int
    status: str
    revision: str
    dirty: bool
    source_report_sha256: str
    source_manifest_sha256: str
    events: int
    attempts: int
    delivered: int
    reservations: int
    facts: list[RecordedFact] = Field(max_length=768)


class RecordingEnvelope(BaseModel):
    recording: Recording
    sha256: str


def canonical(recording: Recording) -> bytes:
    return json.dumps(
        recording.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def alias(kind: str, value: object) -> str:
    return f"{kind}-{digest(str(value).encode())[:12]}"


def sanitize(text: str) -> str:
    text = re.sub(r"lab-[0-9a-f]{32}", lambda match: alias("event", match.group()), text)
    return re.sub(
        r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
        lambda match: alias("ref", match.group()),
        text,
    )


def milliseconds(stamp: datetime, start: datetime) -> int:
    return max(0, round((stamp - start).total_seconds() * 1000))


def load_recording(run: RunState) -> RecordingEnvelope:
    if run.status not in ("completed", "failed"):
        raise WireError("recording_pending", 409, "Recording is available when the run finishes")
    path = manifest_path(run.run_id)
    try:
        manifest_bytes = path.read_bytes()
        manifest = Manifest.model_validate_json(manifest_bytes)
        report_path = path.parent / "report.json"
        report_bytes = report_path.read_bytes()
        report = json.loads(report_bytes)
        report_hash = digest(report_bytes)
        if (
            manifest.run_id != run.run_id
            or manifest.owner_id != run.owner_id
            or manifest.scenario != run.scenario
            or manifest.seed != run.seed
            or report["run_id"] != str(run.run_id)
            or report["scenario"] != run.scenario
            or manifest.profile != "lab"
            or report["status"] != run.status
            or report["manifest_hash"] != run.manifest_hash
            or digest(manifest_bytes) != run.manifest_hash
            or report_path.with_suffix(".sha256").read_text().strip() != report_hash
        ):
            raise ValueError("Recording provenance mismatch")
        if run.status == "completed":
            verify_durable([validate_report(run.run_id)])
        view = project(run, report)
    except (FileNotFoundError, OSError, ValueError, KeyError, TypeError) as error:
        raise WireError("recording_unavailable", 409, "Verified recording unavailable") from error
    facts = []
    start = view.facts[0].observed_at if view.facts else view.observed_at
    for index, fact in enumerate(view.facts):
        facts.append(
            RecordedFact(
                key=fact.key if run.scenario == "lost_ack" else f"fact-{index + 1}",
                track=fact.track,
                title=fact.title,
                detail=sanitize(fact.detail),
                relative_ms=milliseconds(fact.observed_at, start),
                receipt_ref=alias("receipt", fact.receipt_id) if fact.receipt_id else None,
                worker_ref=alias("worker", fact.worker_id) if fact.worker_id else None,
                generation=fact.generation,
                attempt=fact.attempt,
                retry_due_ms=milliseconds(fact.retry_due, start) if fact.retry_due else None,
            )
        )
    recording = Recording(
        run_ref=alias("run", run.run_id),
        scenario=run.scenario,
        seed=run.seed,
        status=run.status,
        revision=manifest.revision,
        dirty=manifest.dirty,
        source_report_sha256=report_hash,
        source_manifest_sha256=run.manifest_hash,
        events=view.events,
        attempts=view.attempts,
        delivered=view.delivered,
        reservations=view.reservations,
        facts=facts,
    )
    return RecordingEnvelope(recording=recording, sha256=digest(canonical(recording)))


def markdown(envelope: RecordingEnvelope) -> str:
    r = envelope.recording
    lines = [
        "# Recorded synthetic run",
        "",
        f"- Run reference — {r.run_ref}",
        f"- Scenario — {r.scenario}",
        f"- Seed — {r.seed}",
        f"- Status — {r.status}",
        f"- Source revision — {r.revision} (dirty: {r.dirty})",
        f"- Source manifest SHA-256 — {r.source_manifest_sha256}",
        f"- Source report SHA-256 — {r.source_report_sha256}",
        f"- Recording SHA-256 — {envelope.sha256}",
        f"- Observed final totals — {r.events} events, {r.attempts} claims, {r.delivered} delivered, {r.reservations} reservations",
        "",
        "## Recorded observations",
        "",
    ]
    for index, fact in enumerate(r.facts, 1):
        lines.append(
            f"{index}. +{fact.relative_ms} ms • {fact.track} • **{fact.title}** — {fact.detail}"
        )
        if fact.receipt_ref:
            lines.append(f"   - Receipt reference — {fact.receipt_ref}")
        if fact.generation is not None:
            lines.append(f"   - Generation {fact.generation}, attempt {fact.attempt}")
        if fact.retry_due_ms is not None:
            lines.append(f"   - Retry due at +{fact.retry_due_ms} ms")
    return "\n".join(lines) + "\n"
