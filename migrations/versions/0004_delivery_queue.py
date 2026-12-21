"""Durable sender work, routing snapshot, and tenant-scoped state."""

from alembic import op
from sqlalchemy import text

revision = "0004_delivery_queue"
down_revision = "0003_signed_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    api = f'"rl_{profile}_api"'
    owner = f'"rl_{profile}_migrator"'
    worker = f'"rl_{profile}_worker"'
    evaluator = f'"rl_{profile}_evaluator"'

    op.execute("""
        CREATE TABLE sender.destinations (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES sender.tenants(id),
            consumer_id varchar(64) NOT NULL,
            alias varchar(64) NOT NULL CHECK (alias IN ('receiver','fault_proxy')),
            version integer NOT NULL CHECK (version > 0),
            enabled boolean NOT NULL DEFAULT true,
            signing_key_ref varchar(100) NOT NULL,
            UNIQUE (tenant_id,id),
            UNIQUE (tenant_id,consumer_id,version)
        )
    """)
    op.execute("""
        CREATE TABLE sender.subscriptions (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES sender.tenants(id),
            producer_id varchar(64) NOT NULL,
            event_type varchar(64) NOT NULL CHECK (event_type='booking.created'),
            consumer_id varchar(64) NOT NULL,
            destination_id uuid NOT NULL,
            version integer NOT NULL CHECK (version > 0),
            enabled boolean NOT NULL DEFAULT true,
            UNIQUE (tenant_id,id),
            FOREIGN KEY (tenant_id,destination_id)
                REFERENCES sender.destinations(tenant_id,id)
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX subscription_active ON sender.subscriptions
            (tenant_id,producer_id,event_type,consumer_id) WHERE enabled
    """)
    op.execute("""
        CREATE TABLE sender.events (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES sender.tenants(id),
            producer_id varchar(64) NOT NULL,
            external_event_id varchar(64) NOT NULL,
            type varchar(64) NOT NULL CHECK (type='booking.created'),
            schema_version integer NOT NULL CHECK (schema_version=1),
            raw_body bytea NOT NULL CHECK (octet_length(raw_body) <= 65536),
            sha256 char(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
            summary jsonb NOT NULL,
            accepted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            correlation_id uuid NOT NULL,
            UNIQUE (tenant_id,id),
            UNIQUE (tenant_id,producer_id,external_event_id)
        )
    """)
    op.execute("""
        CREATE TABLE sender.jobs (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES sender.tenants(id),
            event_id uuid NOT NULL,
            consumer_id varchar(64) NOT NULL,
            destination_id uuid NOT NULL,
            state text NOT NULL DEFAULT 'ready'
                CHECK (state IN ('ready','leased','retry_wait','delivered','dead')),
            available_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            lease_until timestamptz,
            lease_owner uuid,
            generation bigint NOT NULL DEFAULT 0 CHECK (generation >= 0),
            cycle integer NOT NULL DEFAULT 1 CHECK (cycle > 0),
            cycle_attempts integer NOT NULL DEFAULT 0 CHECK (cycle_attempts >= 0),
            total_attempts bigint NOT NULL DEFAULT 0 CHECK (total_attempts >= cycle_attempts),
            retry_policy_version integer NOT NULL DEFAULT 1 CHECK (retry_policy_version > 0),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            completed_at timestamptz,
            last_error_code varchar(64),
            receipt_id uuid,
            row_version bigint NOT NULL DEFAULT 1 CHECK (row_version > 0),
            UNIQUE (tenant_id,id),
            UNIQUE (tenant_id,event_id,consumer_id),
            FOREIGN KEY (tenant_id,event_id) REFERENCES sender.events(tenant_id,id),
            FOREIGN KEY (tenant_id,destination_id) REFERENCES sender.destinations(tenant_id,id),
            CHECK (
                (state='leased' AND lease_owner IS NOT NULL AND lease_until IS NOT NULL)
                OR (state<>'leased' AND lease_owner IS NULL AND lease_until IS NULL)
            )
        )
    """)
    op.execute("""
        CREATE TABLE sender.transitions (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id uuid NOT NULL REFERENCES sender.tenants(id),
            event_id uuid NOT NULL,
            job_id uuid,
            actor varchar(64) NOT NULL,
            from_state varchar(16),
            to_state varchar(16),
            reason_code varchar(64) NOT NULL,
            request_id uuid,
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            FOREIGN KEY (tenant_id,event_id) REFERENCES sender.events(tenant_id,id),
            FOREIGN KEY (tenant_id,job_id) REFERENCES sender.jobs(tenant_id,id)
        )
    """)
    for statement in (
        "CREATE INDEX events_history ON sender.events(tenant_id,accepted_at DESC,id DESC)",
        "CREATE INDEX jobs_due ON sender.jobs(available_at,id) WHERE state IN ('ready','retry_wait')",
        "CREATE INDEX jobs_tenant_due ON sender.jobs(tenant_id,available_at,id) WHERE state IN ('ready','retry_wait')",
        "CREATE INDEX jobs_expired ON sender.jobs(lease_until,id) WHERE state='leased'",
        "CREATE INDEX transitions_event ON sender.transitions(tenant_id,event_id,id)",
    ):
        op.execute(statement)
    for table in ("tenants", "destinations", "subscriptions", "events", "jobs", "transitions"):
        relation = f"sender.{table}"
        column = "id" if table == "tenants" else "tenant_id"
        predicate = f"{column}::text = NULLIF(current_setting('rl.tenant_id',true),'')"
        op.execute(f"ALTER TABLE {relation} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {relation} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY scope ON {relation} TO {api} USING ({predicate}) WITH CHECK ({predicate})"
        )
        op.execute(
            f"CREATE POLICY owner_scope ON {relation} TO {owner} USING (true) WITH CHECK (true)"
        )
        op.execute(
            f"CREATE POLICY evaluator_scope ON {relation} FOR SELECT TO {evaluator} USING (true)"
        )
        op.execute(f"GRANT SELECT ON {relation} TO {api}, {evaluator}")
        if table in ("events", "jobs", "transitions"):
            op.execute(f"GRANT INSERT ON {relation} TO {api}")
    op.execute(f"REVOKE SELECT ON sender.tenants FROM {worker}")
    op.execute(f"GRANT USAGE ON SEQUENCE sender.transitions_id_seq TO {api}")
    op.execute("""
        CREATE FUNCTION sender.lock_ingest_tenant(target uuid)
        RETURNS integer
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$
            SELECT t.backlog_limit FROM sender.tenants t
            WHERE t.id = target AND t.state = 'active'
            FOR UPDATE
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION sender.lock_ingest_tenant(uuid) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION sender.lock_ingest_tenant(uuid) TO {api}")


def downgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    op.execute("DROP FUNCTION sender.lock_ingest_tenant(uuid)")
    for table in ("transitions", "jobs", "events", "subscriptions", "destinations"):
        op.execute(f"DROP TABLE sender.{table}")
    for policy in ("scope", "owner_scope", "evaluator_scope"):
        op.execute(f"DROP POLICY {policy} ON sender.tenants")
    op.execute("ALTER TABLE sender.tenants NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sender.tenants DISABLE ROW LEVEL SECURITY")
    op.execute(f'GRANT SELECT ON sender.tenants TO "rl_{profile}_worker"')
