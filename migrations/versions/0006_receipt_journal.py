"""Receipts record independent evidence of the accepted effect and redelivery."""

from alembic import op
from sqlalchemy import text

revision = "0006_receipt_journal"
down_revision = "0005_receiver"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    sink = f'"rl_{profile}_sink"'
    evaluator = f'"rl_{profile}_evaluator"'
    owner = f'"rl_{profile}_migrator"'
    op.execute("""
        ALTER TABLE sink.receipts ADD CONSTRAINT receipt_booking_scope
            UNIQUE (tenant_id,receipt_id,consumer_id,booking_ref)
    """)
    op.execute("""
        ALTER TABLE sink.reservations ADD CONSTRAINT reservation_matches_receipt
            FOREIGN KEY (tenant_id,receipt_id,consumer_id,booking_ref)
            REFERENCES sink.receipts(tenant_id,receipt_id,consumer_id,booking_ref)
    """)
    op.execute("""
        ALTER TABLE sink.signed_requests ADD CONSTRAINT sink_nonce_scope
            UNIQUE (tenant_id,credential_id,nonce)
    """)
    op.execute("""
        CREATE TABLE sink.observations (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id uuid NOT NULL,
            receipt_id uuid NOT NULL,
            credential_id uuid NOT NULL,
            nonce char(32) NOT NULL,
            duplicate boolean NOT NULL,
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            UNIQUE (tenant_id,credential_id,nonce),
            FOREIGN KEY (tenant_id,receipt_id) REFERENCES sink.receipts(tenant_id,receipt_id),
            FOREIGN KEY (tenant_id,credential_id,nonce)
                REFERENCES sink.signed_requests(tenant_id,credential_id,nonce)
        )
    """)
    op.execute("ALTER TABLE sink.observations ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE sink.observations FORCE ROW LEVEL SECURITY")
    scope = "tenant_id::text = NULLIF(current_setting('rl.tenant_id',true),'')"
    op.execute(
        f"CREATE POLICY sink_scope ON sink.observations TO {sink} USING ({scope}) WITH CHECK ({scope})"
    )
    op.execute(
        f"CREATE POLICY owner_scope ON sink.observations TO {owner} USING (true) WITH CHECK (true)"
    )
    op.execute(
        f"CREATE POLICY evaluator_scope ON sink.observations FOR SELECT TO {evaluator} USING (true)"
    )
    op.execute(f"GRANT INSERT,SELECT ON sink.observations TO {sink}")
    op.execute(f"GRANT SELECT ON sink.observations TO {evaluator}")
    op.execute(f"GRANT USAGE ON SEQUENCE sink.observations_id_seq TO {sink}")


def downgrade() -> None:
    op.execute("DROP TABLE sink.observations")
    op.execute("ALTER TABLE sink.signed_requests DROP CONSTRAINT sink_nonce_scope")
    op.execute("ALTER TABLE sink.reservations DROP CONSTRAINT reservation_matches_receipt")
    op.execute("ALTER TABLE sink.receipts DROP CONSTRAINT receipt_booking_scope")
