"""Fenced completion privileges and append-only late observations."""

from alembic import op
from sqlalchemy import text

revision = "0009_finalize"
down_revision = "0008_dispatch"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    worker = f'"rl_{profile}_worker"'
    evaluator = f'"rl_{profile}_evaluator"'
    api = f'"rl_{profile}_api"'
    owner = f'"rl_{profile}_migrator"'
    op.execute(f"""
        GRANT UPDATE (finished_at,classification,http_status,elapsed_ms,retry_due,outcome)
        ON sender.attempts TO {worker}
    """)
    op.execute("""
        CREATE TABLE sender.late_observations (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id uuid NOT NULL,
            job_id uuid NOT NULL,
            generation bigint NOT NULL,
            worker_id uuid NOT NULL,
            trace_id uuid NOT NULL,
            http_status integer CHECK (http_status BETWEEN 100 AND 599),
            receipt_id uuid,
            error_code varchar(64),
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (tenant_id,job_id,generation,trace_id),
            FOREIGN KEY (tenant_id,job_id,generation)
                REFERENCES sender.attempts(tenant_id,job_id,generation)
        )
    """)
    op.execute("ALTER TABLE sender.late_observations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sender.late_observations FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY worker_late ON sender.late_observations TO {worker} USING (true) WITH CHECK (true)"
    )
    op.execute(
        f"CREATE POLICY owner_late ON sender.late_observations TO {owner} USING (true) WITH CHECK (true)"
    )
    op.execute(
        f"CREATE POLICY evaluator_late ON sender.late_observations FOR SELECT TO {evaluator} USING (true)"
    )
    op.execute(
        f"CREATE POLICY api_late ON sender.late_observations FOR SELECT TO {api} USING (tenant_id::text=NULLIF(current_setting('rl.tenant_id',true),''))"
    )
    op.execute(f"GRANT INSERT,SELECT ON sender.late_observations TO {worker}")
    op.execute(f"GRANT SELECT ON sender.late_observations TO {evaluator},{api}")
    op.execute(f"GRANT USAGE ON SEQUENCE sender.late_observations_id_seq TO {worker}")


def downgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    worker = f'"rl_{profile}_worker"'
    op.execute("DROP TABLE sender.late_observations")
    op.execute(f"""
        REVOKE UPDATE (finished_at,classification,http_status,elapsed_ms,retry_due,outcome)
        ON sender.attempts FROM {worker}
    """)
