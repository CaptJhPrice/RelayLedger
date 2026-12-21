"""Isolated synthetic booking receiver state, nonce ledger and key lookup."""

from alembic import op
from sqlalchemy import text

revision = "0005_receiver"
down_revision = "0004_delivery_queue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    sink = f'"rl_{profile}_sink"'
    owner = f'"rl_{profile}_migrator"'
    evaluator = f'"rl_{profile}_evaluator"'
    op.execute("""
        CREATE TABLE sink.signed_requests (
            tenant_id uuid NOT NULL,
            credential_id uuid NOT NULL,
            nonce char(32) NOT NULL CHECK (nonce ~ '^[0-9a-f]{32}$'),
            signed_at timestamptz NOT NULL,
            digest char(64) NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
            expires_at timestamptz NOT NULL CHECK (expires_at > signed_at),
            PRIMARY KEY (credential_id,nonce),
            FOREIGN KEY (tenant_id,credential_id) REFERENCES sink.credentials(tenant_id,id)
        )
    """)
    op.execute("""
        CREATE TABLE sink.receipts (
            receipt_id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL,
            consumer_id varchar(64) NOT NULL,
            producer_id varchar(64) NOT NULL,
            external_event_id varchar(64) NOT NULL,
            digest char(64) NOT NULL CHECK (digest ~ '^[0-9a-f]{64}$'),
            booking_ref varchar(64) NOT NULL,
            response_bytes bytea NOT NULL CHECK (octet_length(response_bytes) <= 4096),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (tenant_id,receipt_id),
            UNIQUE (tenant_id,consumer_id,producer_id,external_event_id)
        )
    """)
    op.execute("""
        CREATE TABLE sink.reservations (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL,
            consumer_id varchar(64) NOT NULL,
            booking_ref varchar(64) NOT NULL,
            receipt_id uuid NOT NULL,
            check_in date NOT NULL,
            check_out date NOT NULL CHECK (check_out > check_in),
            status varchar(16) NOT NULL DEFAULT 'reserved' CHECK (status='reserved'),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (tenant_id,id),
            UNIQUE (tenant_id,consumer_id,booking_ref),
            UNIQUE (tenant_id,receipt_id),
            FOREIGN KEY (tenant_id,receipt_id) REFERENCES sink.receipts(tenant_id,receipt_id)
        )
    """)
    op.execute("CREATE INDEX sink_nonce_expiry ON sink.signed_requests(expires_at)")
    for table in ("signed_requests", "receipts", "reservations"):
        relation = f"sink.{table}"
        scope = "tenant_id::text = NULLIF(current_setting('rl.tenant_id',true),'')"
        op.execute(f"ALTER TABLE {relation} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {relation} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY sink_scope ON {relation} TO {sink} USING ({scope}) WITH CHECK ({scope})"
        )
        op.execute(
            f"CREATE POLICY owner_scope ON {relation} TO {owner} USING (true) WITH CHECK (true)"
        )
        op.execute(f"GRANT SELECT,INSERT ON {relation} TO {sink}")
        if table != "signed_requests":
            op.execute(
                f"CREATE POLICY evaluator_read ON {relation} FOR SELECT TO {evaluator} USING (true)"
            )
            op.execute(f"GRANT SELECT ON {relation} TO {evaluator}")
    op.execute("""
        CREATE FUNCTION sink.lookup_credential(request_key text)
        RETURNS TABLE(id uuid,tenant_id uuid,consumer_id varchar,producer_id varchar,
                      key_id varchar,secret_ref varchar)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
            SELECT c.id,c.tenant_id,c.consumer_id,c.producer_id,c.key_id,c.secret_ref
            FROM sink.credentials c
            WHERE c.key_id=request_key AND c.revoked_at IS NULL
                AND c.valid_from<=clock_timestamp() AND c.valid_until>clock_timestamp()
            FOR SHARE OF c
        $$
    """)
    op.execute("REVOKE ALL ON FUNCTION sink.lookup_credential(text) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION sink.lookup_credential(text) TO {sink}")


def downgrade() -> None:
    op.execute("DROP FUNCTION sink.lookup_credential(text)")
    for table in ("reservations", "receipts", "signed_requests"):
        op.execute(f"DROP TABLE sink.{table}")
