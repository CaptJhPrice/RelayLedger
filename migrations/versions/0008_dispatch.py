"""Allow workers to mark dispatch intent without altering attempt identity."""

from alembic import op
from sqlalchemy import text

revision = "0008_dispatch"
down_revision = "0007_attempts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    op.execute(f'GRANT UPDATE (dispatched_at) ON sender.attempts TO "rl_{profile}_worker"')


def downgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    op.execute(f'REVOKE UPDATE (dispatched_at) ON sender.attempts FROM "rl_{profile}_worker"')
