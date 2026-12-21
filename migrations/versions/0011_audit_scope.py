"""Bind replay command audit reference to its tenant."""

from alembic import op

revision = "0011_audit_scope"
down_revision = "0010_replay"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE sender.audit ADD CONSTRAINT scoped_audit_id UNIQUE (tenant_id,id)")
    op.execute("""
        ALTER TABLE sender.replay_commands ADD CONSTRAINT replay_audit_scope
            FOREIGN KEY (tenant_id,audit_id) REFERENCES sender.audit(tenant_id,id)
    """)


def downgrade() -> None:
    op.execute("ALTER TABLE sender.replay_commands DROP CONSTRAINT replay_audit_scope")
    op.execute("ALTER TABLE sender.audit DROP CONSTRAINT scoped_audit_id")
