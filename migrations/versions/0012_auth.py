"""Console principals, scoped memberships and opaque sessions."""

from alembic import op
from sqlalchemy import text

revision = "0012_auth"
down_revision = "0011_audit_scope"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    api = f'"rl_{profile}_api"'
    owner = f'"rl_{profile}_migrator"'
    op.execute("""
        CREATE TABLE sender.principals (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            login varchar(64) NOT NULL UNIQUE CHECK(login=lower(login)),
            password_hash varchar(512) NOT NULL,
            state varchar(16) NOT NULL DEFAULT 'active' CHECK(state IN ('active','disabled')),
            platform_admin boolean NOT NULL DEFAULT false,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
    """)
    op.execute("""
        CREATE TABLE sender.memberships (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id uuid NOT NULL REFERENCES sender.tenants(id),
            principal_id uuid NOT NULL REFERENCES sender.principals(id),
            role varchar(16) NOT NULL CHECK(role IN ('viewer','operator','admin')),
            state varchar(16) NOT NULL DEFAULT 'active' CHECK(state IN ('active','disabled')),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE(tenant_id,id),
            UNIQUE(tenant_id,principal_id)
        )
    """)
    op.execute("""
        CREATE TABLE sender.sessions (
            token_hash char(64) PRIMARY KEY CHECK(token_hash ~ '^[0-9a-f]{64}$'),
            csrf_hash char(64) NOT NULL CHECK(csrf_hash ~ '^[0-9a-f]{64}$'),
            principal_id uuid NOT NULL REFERENCES sender.principals(id),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            last_seen_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            expires_at timestamptz NOT NULL,
            revoked_at timestamptz,
            CHECK(expires_at>created_at)
        )
    """)
    op.execute("CREATE INDEX sessions_principal ON sender.sessions(principal_id)")
    op.execute("ALTER TABLE sender.memberships ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sender.memberships FORCE ROW LEVEL SECURITY")
    scope = "tenant_id::text=NULLIF(current_setting('rl.tenant_id',true),'')"
    op.execute(
        f"CREATE POLICY api_membership ON sender.memberships TO {api} USING ({scope}) WITH CHECK ({scope})"
    )
    op.execute(
        f"CREATE POLICY owner_membership ON sender.memberships TO {owner} USING (true) WITH CHECK (true)"
    )
    op.execute(f"GRANT SELECT,INSERT,UPDATE(role,state) ON sender.memberships TO {api}")
    op.execute(f"GRANT SELECT ON sender.principals TO {api}")
    op.execute(f"GRANT SELECT,INSERT,UPDATE(last_seen_at,revoked_at) ON sender.sessions TO {api}")
    op.execute(f"GRANT INSERT,UPDATE(valid_until,revoked_at) ON sender.credentials TO {api}")
    op.execute("""
        CREATE FUNCTION sender.visible_memberships(target uuid)
        RETURNS TABLE(tenant_id uuid,slug varchar,role varchar)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
            SELECT m.tenant_id,t.slug,m.role FROM sender.memberships m
                JOIN sender.tenants t ON t.id=m.tenant_id
            WHERE m.principal_id=target AND m.state='active' AND t.state='active'
            ORDER BY t.slug
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION sender.visible_memberships(uuid) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION sender.visible_memberships(uuid) TO {api}")


def downgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    op.execute(
        f'REVOKE INSERT,UPDATE(valid_until,revoked_at) ON sender.credentials FROM "rl_{profile}_api"'
    )
    op.execute("DROP FUNCTION sender.visible_memberships(uuid)")
    op.execute("DROP TABLE sender.sessions")
    op.execute("DROP TABLE sender.memberships")
    op.execute("DROP TABLE sender.principals")
