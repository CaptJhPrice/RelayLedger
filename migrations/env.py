"""Run only in an explicitly selected, marked local database."""

from alembic import context
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from relayledger.profiles import Profile

config = context.config
profile = Profile(config.get_main_option("rl_profile") or "")
if context.is_offline_mode():
    raise RuntimeError("Offline migration unsupported: profile marker check required")

engine = create_engine(profile.url("migrator"), poolclass=NullPool)
with engine.connect() as connection:
    if connection.execute(text("SELECT profile FROM rl_meta.profile")).scalars().all() != [
        profile.name
    ]:
        raise RuntimeError("Database profile marker mismatch")
    connection.rollback()
    context.configure(connection=connection, version_table_schema="rl_meta")
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
