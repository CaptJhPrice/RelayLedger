"""Project actual controlled-run observations into the demonstration timeline."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from lab.coordinator import RunState, Scenario


class DemoFact(BaseModel):
    key: str
    track: str
    title: str
    observed_at: datetime
    detail: str
    receipt_id: UUID | None = None
    generation: int | None = None
    attempt: int | None = None
    worker_id: UUID | None = None
    retry_due: datetime | None = None


class RunView(BaseModel):
    run: RunState
    facts: list[DemoFact]
    observed_at: datetime
    events: int
    attempts: int
    delivered: int
    reservations: int


def flagship(facts: dict[str, list[dict[str, Any]]]) -> list[DemoFact]:
    """Only append a fact when independent durable evidence supports it."""
    timeline: list[DemoFact] = []
    journal = facts["journal"]
    entries = {row["kind"]: row for row in journal}
    attempts, receipts = facts["attempts"], facts["receipts"]
    first = attempts[0] if attempts else None
    last = attempts[-1] if attempts else None
    submitted = entries.get("producer_submitted")
    accepted = entries.get("acceptance_committed")
    dropped = entries.get("proxy_drop")
    reconciled = entries.get("reconciled")
    duplicate = next((row for row in facts["receiver_observations"] if row["duplicate"]), None)
    receipt = receipts[0] if receipts else None
    if submitted:
        timeline.append(
            DemoFact(
                key="submission",
                track="sender",
                title="Producer submitted",
                observed_at=submitted["recorded_at"],
                detail=submitted["detail"]["event_id"],
            )
        )
    if accepted and facts["events"]:
        timeline.append(
            DemoFact(
                key="acceptance",
                track="sender",
                title="Acceptance committed",
                observed_at=facts["events"][0]["accepted_at"],
                detail=f"{accepted['detail']['jobs']} delivery job committed with the event",
            )
        )
    if first:
        timeline.append(
            DemoFact(
                key="claim",
                track="sender",
                title="Worker claimed",
                observed_at=first["started_at"],
                detail="Durable fenced claim",
                generation=first["generation"],
                attempt=first["ordinal"],
                worker_id=first["worker_id"],
            )
        )
    if receipt:
        timeline.append(
            DemoFact(
                key="booking",
                track="receiver",
                title="Booking committed",
                observed_at=receipt["created_at"],
                detail="Receipt and reservation committed together",
                receipt_id=receipt["receipt_id"],
            )
        )
    if dropped:
        timeline.append(
            DemoFact(
                key="drop",
                track="receiver",
                title="Committed reply dropped",
                observed_at=dropped["recorded_at"],
                detail="Proxy closed downstream without success bytes",
                receipt_id=dropped["detail"]["receipt_id"],
            )
        )
    if first and first["finished_at"] and first["outcome"] in ("uncertain", "unknown"):
        timeline.append(
            DemoFact(
                key="uncertainty",
                track="sender",
                title="Delivery uncertain",
                observed_at=first["finished_at"],
                detail=str(first["classification"]),
                generation=first["generation"],
                attempt=first["ordinal"],
                worker_id=first["worker_id"],
            )
        )
    if first and first["finished_at"] and first["retry_due"]:
        timeline.append(
            DemoFact(
                key="retry",
                track="sender",
                title="Retry durably scheduled",
                observed_at=first["finished_at"],
                detail="Retry uses the same event identity and fresh signature",
                generation=last["generation"] if last else None,
                attempt=last["ordinal"] if last else None,
                worker_id=last["worker_id"] if last else None,
                retry_due=first["retry_due"],
            )
        )
    if duplicate:
        timeline.append(
            DemoFact(
                key="duplicate",
                track="receiver",
                title="Duplicate recognized",
                observed_at=duplicate["recorded_at"],
                detail="Independent receiver journal identifies the repeated request",
                receipt_id=duplicate["receipt_id"],
            )
        )
    if duplicate and receipt:
        reply = next(
            (
                row
                for row in reversed(journal)
                if row["kind"] == "receiver_commit"
                and row["detail"]["call"] > 1
                and row["detail"]["receipt_id"] == str(receipt["receipt_id"])
            ),
            None,
        )
        if reply:
            timeline.append(
                DemoFact(
                    key="reply",
                    track="receiver",
                    title="Original receipt returned",
                    observed_at=reply["recorded_at"],
                    detail="Proxy observed a valid repeated upstream receipt",
                    receipt_id=receipt["receipt_id"],
                )
            )
    if (
        last
        and last["finished_at"]
        and last["outcome"] == "acknowledged"
        and any(
            job["state"] == "delivered" and job["job_id"] == last["job_id"] for job in facts["jobs"]
        )
    ):
        job = next(job for job in facts["jobs"] if job["job_id"] == last["job_id"])
        timeline.append(
            DemoFact(
                key="success",
                track="sender",
                title="Fenced success recorded",
                observed_at=last["finished_at"],
                detail="Sender committed successful receipt against current generation",
                receipt_id=job["receipt_id"],
                generation=last["generation"],
                attempt=last["ordinal"],
                worker_id=last["worker_id"],
            )
        )
    if reconciled:
        count = len(receipts)
        timeline.append(
            DemoFact(
                key="reconciliation",
                track="receiver",
                title="Independent reconciliation",
                observed_at=reconciled["recorded_at"],
                detail=f"{count} committed reservation{'s' if count != 1 else ''}; {len(attempts)} claims",
            )
        )
    return timeline


def observed_facts(facts: dict[str, list[dict[str, Any]]]) -> list[DemoFact]:
    timeline = [
        DemoFact(
            key=f"journal-{row['ordinal']}",
            track="receiver" if row["kind"].startswith(("proxy", "receiver")) else "sender",
            title=row["kind"].replace("_", " ").capitalize(),
            observed_at=row["recorded_at"],
            detail=", ".join(f"{key}: {value}" for key, value in row["detail"].items()),
            receipt_id=row["detail"].get("receipt_id"),
        )
        for row in facts["journal"]
    ]
    for row in facts["attempts"]:
        timeline.append(
            DemoFact(
                key=f"claim-{row['job_id']}-{row['generation']}",
                track="sender",
                title="Worker claimed",
                observed_at=row["started_at"],
                detail="Durable fenced claim",
                generation=row["generation"],
                attempt=row["ordinal"],
                worker_id=row["worker_id"],
            )
        )
        if row["finished_at"]:
            timeline.append(
                DemoFact(
                    key=f"result-{row['job_id']}-{row['generation']}",
                    track="sender",
                    title="Attempt outcome",
                    observed_at=row["finished_at"],
                    detail=str(row["classification"]),
                    generation=row["generation"],
                    attempt=row["ordinal"],
                    worker_id=row["worker_id"],
                    retry_due=row["retry_due"],
                )
            )
    return sorted(timeline, key=lambda item: item.observed_at)


def project(run: RunState, facts: dict[str, list[dict[str, Any]]]) -> RunView:
    return RunView(
        run=run,
        facts=flagship(facts) if run.scenario == Scenario.LOST_ACK else observed_facts(facts),
        observed_at=datetime.now(UTC),
        events=len(facts["events"]),
        attempts=len(facts["attempts"]),
        delivered=sum(job["state"] == "delivered" for job in facts["jobs"]),
        reservations=len(facts["receipts"]),
    )
