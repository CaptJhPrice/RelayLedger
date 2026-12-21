"""Attempt ledger and restricted worker privileges for durable claims."""

from alembic import op
from sqlalchemy import text

revision = "0007_attempts"
down_revision = "0006_receipt_journal"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    worker = f'"rl_{profile}_worker"'
    api = f'"rl_{profile}_api"'
    owner = f'"rl_{profile}_migrator"'
    evaluator = f'"rl_{profile}_evaluator"'
    op.execute("""
        CREATE TABLE sender.attempts (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL,
            job_id uuid NOT NULL,
            generation bigint NOT NULL CHECK (generation>0),
            cycle integer NOT NULL CHECK (cycle>0),
            ordinal integer NOT NULL CHECK (ordinal>0),
            worker_id uuid NOT NULL,
            started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            dispatched_at timestamptz,
            finished_at timestamptz,
            classification varchar(64),
            http_status integer CHECK (http_status BETWEEN 100 AND 599),
            elapsed_ms integer CHECK (elapsed_ms>=0),
            trace_id uuid NOT NULL,
            retry_due timestamptz,
            outcome varchar(32),
            UNIQUE (tenant_id,id),
            UNIQUE (tenant_id,job_id,generation),
            FOREIGN KEY (tenant_id,job_id) REFERENCES sender.jobs(tenant_id,id)
        )
    """)
    op.execute("CREATE INDEX attempts_history ON sender.attempts(tenant_id,job_id,generation DESC)")
    op.execute("ALTER TABLE sender.attempts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sender.attempts FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY attempts_worker ON sender.attempts TO {worker} USING (true) WITH CHECK (true)"
    )
    op.execute(
        f"CREATE POLICY attempts_owner ON sender.attempts TO {owner} USING (true) WITH CHECK (true)"
    )
    op.execute(
        f"CREATE POLICY attempts_evaluator ON sender.attempts FOR SELECT TO {evaluator} USING (true)"
    )
    op.execute(
        f"CREATE POLICY attempts_api ON sender.attempts FOR SELECT TO {api} USING (tenant_id::text=NULLIF(current_setting('rl.tenant_id',true),''))"
    )
    op.execute(f"GRANT SELECT,INSERT ON sender.attempts TO {worker}")
    op.execute(f"GRANT SELECT ON sender.attempts TO {api},{evaluator}")
    for table in ("events", "destinations", "jobs", "transitions"):
        relation = f"sender.{table}"
        op.execute(
            f"CREATE POLICY worker_queue ON {relation} TO {worker} USING (true) WITH CHECK (true)"
        )
        op.execute(f"GRANT SELECT ON {relation} TO {worker}")
    op.execute(f"""
        GRANT UPDATE (state,available_at,lease_until,lease_owner,generation,
            cycle_attempts,total_attempts,row_version,completed_at,last_error_code,receipt_id)
        ON sender.jobs TO {worker}
    """)
    op.execute(f"GRANT INSERT ON sender.transitions TO {worker}")
    op.execute(f"GRANT USAGE ON SEQUENCE sender.transitions_id_seq TO {worker}")


def downgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    worker = f'"rl_{profile}_worker"'
    op.execute(f"REVOKE USAGE ON SEQUENCE sender.transitions_id_seq FROM {worker}")
    op.execute(f"REVOKE INSERT ON sender.transitions FROM {worker}")
    op.execute(f"""
        REVOKE UPDATE (state,available_at,lease_until,lease_owner,generation,
            cycle_attempts,total_attempts,row_version,completed_at,last_error_code,receipt_id)
        ON sender.jobs FROM {worker}
    """)
    for table in ("events", "destinations", "jobs", "transitions"):
        op.execute(f"REVOKE SELECT ON sender.{table} FROM {worker}")
        op.execute(f"DROP POLICY worker_queue ON sender.{table}")
    op.execute("DROP TABLE sender.attempts")
