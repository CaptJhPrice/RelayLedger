"""Worker boot identities and scoped health telemetry."""

from alembic import op
from sqlalchemy import text

revision = "0016_worker_health"
down_revision = "0015_lab_control"
branch_labels = None
depends_on = None


def upgrade() -> None:
    profile = op.get_bind().execute(text("SELECT profile FROM rl_meta.profile")).scalar_one()
    worker = f'"rl_{profile}_worker"'
    api = f'"rl_{profile}_api"'
    evaluator = f'"rl_{profile}_evaluator"'
    op.execute("""
        CREATE TABLE sender.workers (
            boot_id uuid PRIMARY KEY,
            process_id integer NOT NULL CHECK(process_id>0),
            started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            heartbeat_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            concurrency integer NOT NULL CHECK(concurrency BETWEEN 1 AND 4),
            draining boolean NOT NULL DEFAULT false,
            rss_bytes bigint NOT NULL CHECK(rss_bytes>=0),
            cpu_ms bigint NOT NULL CHECK(cpu_ms>=0)
        )
    """)
    op.execute(
        f"GRANT SELECT,INSERT,UPDATE(heartbeat_at,draining,rss_bytes,cpu_ms) ON sender.workers TO {worker}"
    )
    op.execute(f"GRANT SELECT ON sender.workers TO {evaluator}")
    op.execute("""
        CREATE FUNCTION sender.platform_workers(target uuid)
        RETURNS TABLE(boot_id uuid,process_id integer,started_at timestamptz,heartbeat_at timestamptz,
                      concurrency integer,draining boolean,rss_bytes bigint,cpu_ms bigint,stale boolean)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
            SELECT w.boot_id,w.process_id,w.started_at,w.heartbeat_at,w.concurrency,w.draining,
                   w.rss_bytes,w.cpu_ms,w.heartbeat_at<=clock_timestamp()-interval '15 seconds'
            FROM sender.workers w
            WHERE EXISTS(SELECT 1 FROM sender.principals p
                         WHERE p.id=target AND p.platform_admin AND p.state='active')
            ORDER BY w.heartbeat_at DESC,w.boot_id LIMIT 100
        $$
    """)
    op.execute("""
        CREATE FUNCTION sender.tenant_workers(target uuid)
        RETURNS TABLE(boot_id uuid,heartbeat_at timestamptz,draining boolean,stale boolean)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
            SELECT w.boot_id,w.heartbeat_at,w.draining,w.heartbeat_at<=clock_timestamp()-interval '15 seconds'
            FROM sender.workers w
            WHERE target::text=NULLIF(current_setting('rl.tenant_id',true),'')
              AND EXISTS(SELECT 1 FROM sender.attempts a WHERE a.tenant_id=target AND a.worker_id=w.boot_id)
            ORDER BY w.heartbeat_at DESC,w.boot_id LIMIT 100
        $$
    """)
    for function in ("platform_workers", "tenant_workers"):
        op.execute(f"REVOKE ALL ON FUNCTION sender.{function}(uuid) FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION sender.{function}(uuid) TO {api}")


def downgrade() -> None:
    op.execute("DROP FUNCTION sender.tenant_workers(uuid)")
    op.execute("DROP FUNCTION sender.platform_workers(uuid)")
    op.execute("DROP TABLE sender.workers")
