"""Naive receiver effects exist only inside the dedicated baseline database."""

from alembic import op
from sqlalchemy import text

revision = "0018_naive_fixture"
down_revision = "0017_samples"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    if profile != "baseline":
        return
    op.execute("CREATE SCHEMA evaluation_naive")
    op.execute("""
        CREATE TABLE evaluation_naive.effects (
            reservation_id uuid PRIMARY KEY,
            receipt_id uuid NOT NULL,
            tenant_id uuid NOT NULL,
            producer_id varchar(64) NOT NULL,
            consumer_id varchar(64) NOT NULL,
            external_event_id varchar(64) NOT NULL,
            booking_ref varchar(64) NOT NULL,
            digest char(64) NOT NULL CHECK(digest ~ '^[0-9a-f]{64}$'),
            response_bytes bytea NOT NULL CHECK(octet_length(response_bytes)<=4096),
            committed_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
    """)
    op.execute(
        "CREATE INDEX naive_effects_tenant_event ON evaluation_naive.effects(tenant_id,external_event_id)"
    )
    op.execute("ALTER TABLE evaluation_naive.effects ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE evaluation_naive.effects FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY naive_sink_scope ON evaluation_naive.effects TO rl_baseline_sink
        USING (tenant_id::text=NULLIF(current_setting('rl.tenant_id',true),''))
        WITH CHECK (tenant_id::text=NULLIF(current_setting('rl.tenant_id',true),''))
    """)
    op.execute(
        "CREATE POLICY naive_owner_scope ON evaluation_naive.effects TO rl_baseline_migrator USING(true) WITH CHECK(true)"
    )
    op.execute(
        "CREATE POLICY naive_evaluator_scope ON evaluation_naive.effects TO rl_baseline_evaluator USING(true)"
    )
    op.execute("GRANT USAGE ON SCHEMA evaluation_naive TO rl_baseline_sink,rl_baseline_evaluator")
    op.execute("GRANT INSERT ON evaluation_naive.effects TO rl_baseline_sink")
    op.execute("GRANT SELECT ON evaluation_naive.effects TO rl_baseline_evaluator")


def downgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    if profile == "baseline":
        op.execute("DROP TABLE evaluation_naive.effects")
        op.execute("DROP SCHEMA evaluation_naive")
