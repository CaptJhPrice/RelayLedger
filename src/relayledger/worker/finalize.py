"""Only an unexpired matching generation can change authoritative job state."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from relayledger.queue import Claim
from relayledger.retry import Decision
from relayledger.worker.dispatch import Observation


async def finalize(
    engine: AsyncEngine, claim: Claim, observation: Observation, decision: Decision
) -> bool:
    receipt_id = None
    if decision.state == "delivered":
        receipt = observation.receipt
        if (
            receipt is None
            or receipt.payload_sha256 != claim.sha256
            or receipt.event_id != claim.external_event_id
        ):
            raise ValueError("Delivered requires verified receipt")
        receipt_id = receipt.receipt_id
    params = {
        "tenant": claim.tenant_id,
        "job": claim.job_id,
        "worker": claim.worker_id,
        "generation": claim.generation,
        "state": decision.state,
        "delay": decision.delay_seconds,
        "error": None if decision.state == "delivered" else decision.reason,
        "receipt": receipt_id,
    }
    async with engine.begin() as connection:
        # Lock first; the following statement evaluates actual DB time after waits.
        await connection.execute(
            text("""
            SELECT id FROM sender.jobs WHERE tenant_id=:tenant AND id=:job FOR UPDATE
        """),
            params,
        )
        result = await connection.execute(
            text("""
            UPDATE sender.jobs SET state=:state,lease_owner=NULL,lease_until=NULL,
                available_at=CASE WHEN :state='retry_wait'
                    THEN clock_timestamp()+(:delay*interval '1 second') ELSE available_at END,
                completed_at=CASE WHEN :state IN ('delivered','dead') THEN clock_timestamp() ELSE NULL END,
                last_error_code=:error,receipt_id=:receipt,row_version=row_version+1
            WHERE tenant_id=:tenant AND id=:job AND state='leased'
                AND lease_owner=:worker AND generation=:generation AND lease_until>clock_timestamp()
            RETURNING event_id,available_at
        """),
            params,
        )
        updated = result.mappings().one_or_none()
        if updated is not None:
            attempt = await connection.execute(
                text("""
                UPDATE sender.attempts SET finished_at=clock_timestamp(),
                    classification=:classification,http_status=:status,elapsed_ms=:elapsed,
                    retry_due=:retry_due,outcome=:outcome
                WHERE tenant_id=:tenant AND job_id=:job AND generation=:generation
                    AND worker_id=:worker AND finished_at IS NULL RETURNING id
            """),
                {
                    **params,
                    "classification": decision.classification,
                    "status": observation.status_code,
                    "elapsed": observation.elapsed_ms,
                    "retry_due": updated["available_at"]
                    if decision.state == "retry_wait"
                    else None,
                    "outcome": decision.outcome,
                },
            )
            if attempt.scalar_one_or_none() is None:
                raise RuntimeError("Missing matching active attempt")
            await connection.execute(
                text("""
                INSERT INTO sender.transitions
                    (tenant_id,event_id,job_id,actor,from_state,to_state,reason_code,request_id)
                VALUES (:tenant,:event,:job,:actor,'leased',:state,:reason,:trace)
            """),
                {
                    **params,
                    "event": updated["event_id"],
                    "actor": str(claim.worker_id),
                    "reason": decision.reason,
                    "trace": claim.trace_id,
                },
            )
    if updated is not None:
        return True
    # Preserve stale transport evidence separately, never mutate authoritative job/attempt.
    async with engine.begin() as connection:
        await connection.execute(
            text("""
            INSERT INTO sender.late_observations
                (tenant_id,job_id,generation,worker_id,trace_id,http_status,receipt_id,error_code)
            VALUES (:tenant,:job,:generation,:worker,:trace,:status,:late_receipt,:observation)
            ON CONFLICT (tenant_id,job_id,generation,trace_id) DO NOTHING
        """),
            {
                **params,
                "trace": claim.trace_id,
                "status": observation.status_code,
                "late_receipt": observation.receipt.receipt_id if observation.receipt else None,
                "observation": observation.error_code,
            },
        )
    return False
