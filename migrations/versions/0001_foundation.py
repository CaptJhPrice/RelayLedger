"""Independent service schemas and tenant registry."""

from alembic import op
from sqlalchemy import text

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA sender")
    op.execute("CREATE SCHEMA sink")
    op.execute("CREATE SCHEMA lab")
    op.execute("""
        CREATE TABLE sender.tenants (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            slug varchar(64) NOT NULL UNIQUE,
            state text NOT NULL DEFAULT 'active' CHECK (state IN ('active','disabled')),
            backlog_limit integer NOT NULL DEFAULT 10000 CHECK (backlog_limit > 0),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp()
        )
    """)
    bind = op.get_bind()
    profile = bind.execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    for schema, roles in {
        "sender": ("api", "worker", "evaluator"),
        "sink": ("sink", "evaluator"),
        "lab": (),
    }.items():
        for role in roles:
            op.execute(f'GRANT USAGE ON SCHEMA {schema} TO "rl_{profile}_{role}"')
    for role in ("api", "worker", "evaluator"):
        op.execute(f'GRANT SELECT ON sender.tenants TO "rl_{profile}_{role}"')


def downgrade() -> None:
    op.execute("DROP TABLE sender.tenants")
    op.execute("DROP SCHEMA lab")
    op.execute("DROP SCHEMA sink")
    op.execute("DROP SCHEMA sender")
