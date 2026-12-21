"""Dead-letter view, outbound key metadata, audit and command identity."""

from alembic import op
from sqlalchemy import text

revision = "0010_replay"
down_revision = "0009_finalize"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    api = f'"rl_{profile}_api"'
    worker = f'"rl_{profile}_worker"'
    owner = f'"rl_{profile}_migrator"'
    evaluator = f'"rl_{profile}_evaluator"'
    op.execute("""
        CREATE TABLE sender.delivery_credentials (
            tenant_id uuid NOT NULL REFERENCES sender.tenants(id),
            key_id varchar(100) NOT NULL,
            producer_id varchar(64) NOT NULL,
            consumer_id varchar(64) NOT NULL,
            valid_from timestamptz NOT NULL DEFAULT clock_timestamp(),
            valid_until timestamptz NOT NULL,
            revoked_at timestamptz,
            PRIMARY KEY (tenant_id,key_id),
            CHECK(valid_until>valid_from)
        )
    """)
    op.execute("""
        CREATE TABLE sender.audit (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id uuid NOT NULL REFERENCES sender.tenants(id),
            actor_id uuid NOT NULL,
            action varchar(64) NOT NULL,
            target_id uuid NOT NULL,
            reason varchar(256) NOT NULL,
            request_id uuid NOT NULL,
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
    """)
    op.execute("""
        CREATE TABLE sender.replay_commands (
            tenant_id uuid NOT NULL REFERENCES sender.tenants(id),
            command_id uuid NOT NULL,
            job_id uuid NOT NULL,
            digest char(64) NOT NULL CHECK(digest ~ '^[0-9a-f]{64}$'),
            cycle integer NOT NULL CHECK(cycle>1),
            row_version bigint NOT NULL,
            audit_id bigint NOT NULL REFERENCES sender.audit(id),
            PRIMARY KEY (tenant_id,command_id),
            FOREIGN KEY (tenant_id,job_id) REFERENCES sender.jobs(tenant_id,id)
        )
    """)
    for table in ("delivery_credentials", "audit", "replay_commands"):
        relation = f"sender.{table}"
        scope = "tenant_id::text=NULLIF(current_setting('rl.tenant_id',true),'')"
        op.execute(f"ALTER TABLE {relation} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {relation} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY api_scope ON {relation} TO {api} USING ({scope}) WITH CHECK ({scope})"
        )
        op.execute(
            f"CREATE POLICY owner_scope ON {relation} TO {owner} USING (true) WITH CHECK (true)"
        )
        op.execute(
            f"CREATE POLICY evaluator_scope ON {relation} FOR SELECT TO {evaluator} USING (true)"
        )
        op.execute(f"GRANT SELECT ON {relation} TO {api},{evaluator}")
        if table != "delivery_credentials":
            op.execute(f"GRANT INSERT ON {relation} TO {api}")
    op.execute(
        f"CREATE POLICY worker_keys ON sender.delivery_credentials FOR SELECT TO {worker} USING (true)"
    )
    op.execute(f"GRANT SELECT ON sender.delivery_credentials TO {worker}")
    op.execute(f"GRANT USAGE ON SEQUENCE sender.audit_id_seq TO {api}")
    op.execute(f"""
        GRANT UPDATE (state,cycle,cycle_attempts,available_at,completed_at,last_error_code,row_version)
        ON sender.jobs TO {api}
    """)
    op.execute("""
        CREATE VIEW sender.dead_letters WITH (security_invoker=true) AS
        SELECT tenant_id,id,event_id,consumer_id,cycle,total_attempts,last_error_code,
               row_version,completed_at FROM sender.jobs WHERE state='dead'
    """)
    op.execute(f"GRANT SELECT ON sender.dead_letters TO {api},{evaluator}")
    op.execute("CREATE INDEX audit_history ON sender.audit(tenant_id,recorded_at DESC,id DESC)")


def downgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    api = f'"rl_{profile}_api"'
    op.execute("DROP VIEW sender.dead_letters")
    op.execute(f"""
        REVOKE UPDATE (state,cycle,cycle_attempts,available_at,completed_at,last_error_code,row_version)
        ON sender.jobs FROM {api}
    """)
    op.execute("DROP TABLE sender.replay_commands")
    op.execute("DROP TABLE sender.audit")
    op.execute("DROP TABLE sender.delivery_credentials")
