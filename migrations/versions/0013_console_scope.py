"""Scoped console route editing and platform tenant administration."""

from alembic import op
from sqlalchemy import text

revision = "0013_console_scope"
down_revision = "0012_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    api = f'"rl_{profile}_api"'
    op.execute(f"GRANT INSERT,UPDATE(state,backlog_limit) ON sender.tenants TO {api}")
    op.execute(f"GRANT INSERT ON sender.destinations TO {api}")
    op.execute(f"GRANT INSERT,UPDATE(enabled,version) ON sender.subscriptions TO {api}")
    op.execute("""
        CREATE FUNCTION sender.platform_tenants(target uuid)
        RETURNS TABLE(tenant_id uuid,slug varchar,state text,backlog_limit integer)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
            SELECT t.id,t.slug,t.state,t.backlog_limit FROM sender.tenants t
            WHERE EXISTS(SELECT 1 FROM sender.principals p
                         WHERE p.id=target AND p.platform_admin AND p.state='active')
            ORDER BY t.slug LIMIT 100
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION sender.platform_tenants(uuid) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION sender.platform_tenants(uuid) TO {api}")


def downgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    api = f'"rl_{profile}_api"'
    op.execute("DROP FUNCTION sender.platform_tenants(uuid)")
    op.execute(f"REVOKE INSERT,UPDATE(enabled,version) ON sender.subscriptions FROM {api}")
    op.execute(f"REVOKE INSERT ON sender.destinations FROM {api}")
    op.execute(f"REVOKE INSERT,UPDATE(state,backlog_limit) ON sender.tenants FROM {api}")
