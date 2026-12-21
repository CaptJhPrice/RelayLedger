"""Independent scoped identity registries and default-deny row policy."""

from alembic import op
from sqlalchemy import text

revision = "0002_identity"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE sender.credentials (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES sender.tenants(id),
            key_id varchar(64) NOT NULL UNIQUE,
            producer_id varchar(64) NOT NULL,
            key_version integer NOT NULL CHECK (key_version > 0),
            secret_ref varchar(100) NOT NULL,
            valid_from timestamptz NOT NULL DEFAULT clock_timestamp(),
            valid_until timestamptz NOT NULL,
            revoked_at timestamptz,
            UNIQUE (tenant_id,id),
            UNIQUE (tenant_id,producer_id,key_version),
            CHECK (valid_until > valid_from)
        )
    """)
    op.execute("""
        CREATE TABLE sink.credentials (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL,
            key_id varchar(64) NOT NULL UNIQUE,
            producer_id varchar(64) NOT NULL,
            consumer_id varchar(64) NOT NULL,
            key_version integer NOT NULL CHECK (key_version > 0),
            secret_ref varchar(100) NOT NULL,
            valid_from timestamptz NOT NULL DEFAULT clock_timestamp(),
            valid_until timestamptz NOT NULL,
            revoked_at timestamptz,
            UNIQUE (tenant_id,id),
            UNIQUE (tenant_id,producer_id,consumer_id,key_version),
            CHECK (valid_until > valid_from)
        )
    """)
    bind = op.get_bind()
    profile = bind.execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    for schema, runtime in (("sender", "api"), ("sink", "sink")):
        table = f"{schema}.credentials"
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f'CREATE POLICY tenant_scope ON {table} TO "rl_{profile}_{runtime}" '
            "USING (tenant_id::text = NULLIF(current_setting('rl.tenant_id', true), '')) "
            "WITH CHECK (tenant_id::text = NULLIF(current_setting('rl.tenant_id', true), ''))"
        )
        op.execute(
            f'CREATE POLICY migration_owner ON {table} TO "rl_{profile}_migrator" '
            "USING (true) WITH CHECK (true)"
        )
        op.execute(f'GRANT SELECT ON {table} TO "rl_{profile}_{runtime}"')
        op.execute(f'GRANT SELECT ON {table} TO "rl_{profile}_evaluator"')
        op.execute(
            f'CREATE POLICY evaluator_read ON {table} FOR SELECT TO "rl_{profile}_evaluator" '
            "USING (true)"
        )


def downgrade() -> None:
    op.execute("DROP TABLE sink.credentials")
    op.execute("DROP TABLE sender.credentials")
