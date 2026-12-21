"""Signed request nonce ledger and restricted credential resolution."""

from alembic import op
from sqlalchemy import text

revision = "0003_signed_requests"
down_revision = "0002_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    profile = bind.execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    api = f'"rl_{profile}_api"'
    migrator = f'"rl_{profile}_migrator"'
    op.execute("""
        CREATE TABLE sender.signed_requests (
            tenant_id uuid NOT NULL,
            credential_id uuid NOT NULL,
            nonce char(32) NOT NULL CHECK (nonce ~ '^[a-f0-9]{32}$'),
            signed_at timestamptz NOT NULL,
            digest char(64) NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
            expires_at timestamptz NOT NULL CHECK (expires_at > signed_at),
            PRIMARY KEY (credential_id,nonce),
            FOREIGN KEY (tenant_id,credential_id)
                REFERENCES sender.credentials(tenant_id,id)
        )
    """)
    op.execute("CREATE INDEX signed_requests_expiry ON sender.signed_requests(expires_at)")
    op.execute("ALTER TABLE sender.signed_requests ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sender.signed_requests FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_nonce ON sender.signed_requests TO {api} "
        "USING (tenant_id::text = NULLIF(current_setting('rl.tenant_id',true),'')) "
        "WITH CHECK (tenant_id::text = NULLIF(current_setting('rl.tenant_id',true),''))"
    )
    op.execute(
        f"CREATE POLICY owner_nonce ON sender.signed_requests TO {migrator} "
        "USING (true) WITH CHECK (true)"
    )
    op.execute(f"GRANT SELECT,INSERT ON sender.signed_requests TO {api}")
    op.execute("""
        CREATE FUNCTION sender.lookup_credential(request_key text)
        RETURNS TABLE(id uuid,tenant_id uuid,producer_id varchar,key_id varchar,secret_ref varchar)
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$
            SELECT c.id,c.tenant_id,c.producer_id,c.key_id,c.secret_ref
            FROM sender.credentials c JOIN sender.tenants t ON c.tenant_id=t.id
            WHERE c.key_id=request_key AND c.revoked_at IS NULL
              AND c.valid_from <= clock_timestamp() AND c.valid_until > clock_timestamp()
              AND t.state='active'
            FOR SHARE OF c,t
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION sender.lookup_credential(text) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION sender.lookup_credential(text) TO {api}")


def downgrade() -> None:
    op.execute("DROP FUNCTION sender.lookup_credential(text)")
    op.execute("DROP TABLE sender.signed_requests")
