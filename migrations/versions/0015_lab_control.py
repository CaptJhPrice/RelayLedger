"""Dedicated lab manifest, versioned controls and bounded observation journal."""

from alembic import op
from sqlalchemy import text

revision = "0015_lab_control"
down_revision = "0014_scheduler"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    op.execute("""
        CREATE TABLE lab.control (
            run_id uuid PRIMARY KEY,
            owner_id uuid NOT NULL,
            scenario varchar(64) NOT NULL,
            seed integer NOT NULL CHECK(seed BETWEEN 0 AND 2147483647),
            status varchar(16) NOT NULL DEFAULT 'created'
                CHECK(status IN ('created','running','paused','completed','failed','cancelled')),
            control_version integer NOT NULL DEFAULT 1 CHECK(control_version>0),
            step_cursor integer NOT NULL DEFAULT 0 CHECK(step_cursor BETWEEN 0 AND 256),
            step_requested boolean NOT NULL DEFAULT false,
            timeout_seconds integer NOT NULL CHECK(timeout_seconds BETWEEN 5 AND 120),
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            manifest_hash char(64) NOT NULL CHECK(manifest_hash ~ '^[0-9a-f]{64}$')
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX single_active_lab_run ON lab.control((true))
        WHERE status IN ('created','running','paused')
    """)
    op.execute("""
        CREATE TABLE lab.observations (
            run_id uuid NOT NULL REFERENCES lab.control(run_id),
            ordinal integer NOT NULL CHECK(ordinal BETWEEN 1 AND 256),
            kind varchar(64) NOT NULL,
            detail jsonb NOT NULL CHECK(octet_length(detail::text)<=4096),
            recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            PRIMARY KEY(run_id,ordinal)
        )
    """)
    if profile == "lab":
        op.execute("GRANT USAGE ON SCHEMA lab TO rl_lab_lab")
        op.execute(
            "GRANT SELECT,INSERT,UPDATE(status,control_version,step_cursor,step_requested,updated_at) ON lab.control TO rl_lab_lab"
        )
        op.execute("GRANT SELECT,INSERT ON lab.observations TO rl_lab_lab")


def downgrade() -> None:
    op.execute("DROP TABLE lab.observations")
    op.execute("DROP TABLE lab.control")
