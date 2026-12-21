from uuid import uuid4

import psycopg
import pytest
from alembic import command
from sqlalchemy import create_engine, text

from relayledger.profiles import Profile
from tools.db.migrate import migration_config


def test_migration_roundtrip_and_service_permissions() -> None:
    profile = Profile("migration")
    config = migration_config(profile)
    # The migration-only profile is provisioned explicitly; marker verification
    # precedes destructive schema rollback on this disposable database.
    with profile.connect("migrator") as owner:
        assert owner.execute("SELECT profile FROM rl_meta.profile").fetchone() == ("migration",)
    command.downgrade(config, "base")
    command.upgrade(config, "0001_foundation")
    with profile.connect("migrator") as owner:
        assert owner.execute("SELECT to_regclass('sender.tenants')").fetchone() == (
            "sender.tenants",
        )
        assert owner.execute("SELECT to_regclass('sender.credentials')").fetchone() == (None,)
    command.upgrade(config, "head")
    command.downgrade(config, "0001_foundation")
    command.upgrade(config, "head")
    engine = create_engine(profile.url("migrator"))
    tenant_a, tenant_b = uuid4(), uuid4()
    # Use committed synthetic identities for independent runtime connections; clean up in finally.
    try:
        with engine.begin() as owner:
            owner.execute(
                text(
                    "INSERT INTO sender.tenants(id,slug) VALUES (:a,'fixture-a'),(:b,'fixture-b')"
                ),
                {"a": tenant_a, "b": tenant_b},
            )
            owner.execute(
                text("""
                    INSERT INTO sender.credentials
                        (tenant_id,key_id,producer_id,key_version,secret_ref,valid_until)
                    VALUES (:a,'fixture-a-key','fixture',1,'dummy-ref',now()+interval '1 day'),
                           (:b,'fixture-b-key','fixture',1,'dummy-ref',now()+interval '1 day')
                """),
                {"a": tenant_a, "b": tenant_b},
            )
        with profile.connect("api") as api:
            assert api.execute("SELECT count(*) FROM sender.credentials").fetchone() == (0,)
            api.execute("SELECT set_config('rl.tenant_id',%s,true)", (str(tenant_a),))
            assert api.execute("SELECT key_id FROM sender.credentials").fetchall() == [
                ("fixture-a-key",)
            ]
            api.commit()
            assert api.execute("SELECT count(*) FROM sender.credentials").fetchone() == (0,)
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                api.execute("SELECT * FROM sink.credentials")
            api.rollback()
        with profile.connect("sink") as sink:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                sink.execute("SELECT * FROM sender.credentials")
            sink.rollback()
        with profile.connect("evaluator") as evaluator:
            assert evaluator.execute("SELECT count(*) FROM sender.credentials").fetchone() == (2,)
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                evaluator.execute("DELETE FROM sender.credentials")
            evaluator.rollback()
        with profile.connect("worker") as worker:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                worker.execute("SELECT * FROM sink.credentials")
            worker.rollback()
    finally:
        with engine.begin() as owner:
            owner.execute(
                text("DELETE FROM sender.credentials WHERE tenant_id IN (:a,:b)"),
                {"a": tenant_a, "b": tenant_b},
            )
            for table in ("scheduler", "limits"):
                owner.execute(
                    text(f"DELETE FROM sender.{table} WHERE tenant_id IN (:a,:b)"),
                    {"a": tenant_a, "b": tenant_b},
                )
            owner.execute(
                text("DELETE FROM sender.tenants WHERE id IN (:a,:b)"),
                {"a": tenant_a, "b": tenant_b},
            )
        engine.dispose()


def test_reject_unknown_profile() -> None:
    with pytest.raises(ValueError, match="Unknown local profile"):
        Profile("postgres")
