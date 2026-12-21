"""Persistent tenant token budget and fair turn scheduler."""

from alembic import op
from sqlalchemy import text

revision = "0014_scheduler"
down_revision = "0013_console_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    api = f'"rl_{profile}_api"'
    worker = f'"rl_{profile}_worker"'
    owner = f'"rl_{profile}_migrator"'
    evaluator = f'"rl_{profile}_evaluator"'
    op.execute("""
        CREATE TABLE sender.scheduler (
            tenant_id uuid PRIMARY KEY REFERENCES sender.tenants(id),
            last_served timestamptz NOT NULL DEFAULT 'epoch',
            in_flight_limit integer NOT NULL DEFAULT 2 CHECK(in_flight_limit BETWEEN 1 AND 32)
        )
    """)
    op.execute("""
        CREATE TABLE sender.limits (
            tenant_id uuid PRIMARY KEY REFERENCES sender.tenants(id),
            capacity integer NOT NULL DEFAULT 100 CHECK(capacity BETWEEN 1 AND 10000),
            refill_per_second integer NOT NULL DEFAULT 50 CHECK(refill_per_second BETWEEN 1 AND 1000),
            balance_milli bigint NOT NULL DEFAULT 100000,
            refill_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            CHECK(balance_milli BETWEEN 0 AND capacity::bigint*1000)
        )
    """)
    op.execute("INSERT INTO sender.scheduler(tenant_id) SELECT id FROM sender.tenants")
    op.execute("INSERT INTO sender.limits(tenant_id) SELECT id FROM sender.tenants")
    for table in ("scheduler", "limits"):
        relation = f"sender.{table}"
        op.execute(f"ALTER TABLE {relation} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {relation} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY owner_scope ON {relation} TO {owner} USING (true) WITH CHECK (true)"
        )
        op.execute(
            f"CREATE POLICY api_scope ON {relation} FOR SELECT TO {api} USING (tenant_id::text=NULLIF(current_setting('rl.tenant_id',true),''))"
        )
        op.execute(
            f"CREATE POLICY evaluator_scope ON {relation} FOR SELECT TO {evaluator} USING (true)"
        )
        op.execute(f"GRANT SELECT ON {relation} TO {api},{evaluator}")
    op.execute(
        f"CREATE POLICY worker_scheduler ON sender.scheduler TO {worker} USING (true) WITH CHECK (true)"
    )
    op.execute(f"GRANT SELECT,UPDATE(last_served) ON sender.scheduler TO {worker}")
    op.execute(
        f"CREATE POLICY worker_tenants ON sender.tenants FOR SELECT TO {worker} USING (true)"
    )
    op.execute(f"GRANT SELECT(id,state) ON sender.tenants TO {worker}")
    op.execute("""
        CREATE FUNCTION sender.create_tenant_controls()
        RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
        BEGIN
            INSERT INTO sender.scheduler(tenant_id) VALUES(NEW.id);
            INSERT INTO sender.limits(tenant_id) VALUES(NEW.id);
            RETURN NEW;
        END
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION sender.create_tenant_controls() FROM PUBLIC")
    op.execute("""
        CREATE TRIGGER tenant_controls AFTER INSERT ON sender.tenants
        FOR EACH ROW EXECUTE FUNCTION sender.create_tenant_controls()
    """)
    op.execute("""
        CREATE FUNCTION sender.consume_ingress(target uuid)
        RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
        DECLARE
            bucket sender.limits%ROWTYPE;
            observed timestamptz := clock_timestamp();
            available bigint;
        BEGIN
            IF target::text IS DISTINCT FROM NULLIF(current_setting('rl.tenant_id',true),'') THEN
                RETURN false;
            END IF;
            SELECT * INTO bucket FROM sender.limits WHERE tenant_id=target FOR UPDATE;
            IF NOT FOUND THEN RETURN false; END IF;
            available := least(bucket.capacity::bigint*1000,bucket.balance_milli +
                greatest(0,floor(extract(epoch FROM observed-bucket.refill_at)*bucket.refill_per_second*1000)::bigint));
            IF available<1000 THEN RETURN false; END IF;
            UPDATE sender.limits SET balance_milli=available-1000,
                refill_at=greatest(refill_at,observed) WHERE tenant_id=target;
            RETURN true;
        END
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION sender.consume_ingress(uuid) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION sender.consume_ingress(uuid) TO {api}")


def downgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    worker = f'"rl_{profile}_worker"'
    op.execute("DROP FUNCTION sender.consume_ingress(uuid)")
    op.execute("DROP TRIGGER tenant_controls ON sender.tenants")
    op.execute("DROP FUNCTION sender.create_tenant_controls()")
    op.execute(f"REVOKE SELECT(id,state) ON sender.tenants FROM {worker}")
    op.execute("DROP POLICY worker_tenants ON sender.tenants")
    op.execute("DROP TABLE sender.limits")
    op.execute("DROP TABLE sender.scheduler")
