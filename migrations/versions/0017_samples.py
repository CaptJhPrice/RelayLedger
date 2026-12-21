"""Scoped UTC minute queue samples."""

from alembic import op
from sqlalchemy import text

revision = "0017_samples"
down_revision = "0016_worker_health"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    api = f'"rl_{profile}_api"'
    worker = f'"rl_{profile}_worker"'
    owner = f'"rl_{profile}_migrator"'
    evaluator = f'"rl_{profile}_evaluator"'
    op.execute("""
        CREATE TABLE sender.samples (
            tenant_id uuid NOT NULL REFERENCES sender.tenants(id),
            bucket timestamptz NOT NULL,
            observed_at timestamptz NOT NULL,
            ready bigint NOT NULL CHECK(ready>=0),
            leased bigint NOT NULL CHECK(leased>=0),
            retry_wait bigint NOT NULL CHECK(retry_wait>=0),
            dead bigint NOT NULL CHECK(dead>=0),
            delivered bigint NOT NULL CHECK(delivered>=0),
            attempts bigint NOT NULL CHECK(attempts>=0),
            PRIMARY KEY(tenant_id,bucket)
        )
    """)
    op.execute("ALTER TABLE sender.samples ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sender.samples FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY owner_samples ON sender.samples TO {owner} USING (true) WITH CHECK (true)"
    )
    op.execute(
        f"CREATE POLICY worker_samples ON sender.samples TO {worker} USING (true) WITH CHECK (true)"
    )
    op.execute(
        f"CREATE POLICY api_samples ON sender.samples FOR SELECT TO {api} USING (tenant_id::text=NULLIF(current_setting('rl.tenant_id',true),''))"
    )
    op.execute(
        f"CREATE POLICY evaluator_samples ON sender.samples FOR SELECT TO {evaluator} USING (true)"
    )
    op.execute(f"GRANT SELECT,INSERT,UPDATE ON sender.samples TO {worker}")
    op.execute(f"GRANT SELECT ON sender.samples TO {api},{evaluator}")


def downgrade() -> None:
    op.execute("DROP TABLE sender.samples")
