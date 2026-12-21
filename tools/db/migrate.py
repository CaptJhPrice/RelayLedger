"""Alembic commands guarded by profile registry and DB marker."""

from __future__ import annotations

import argparse

from alembic import command
from alembic.config import Config

from relayledger.profiles import PROFILES, ROOT, Profile


def migration_config(profile: Profile) -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("rl_profile", profile.name)
    return config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("upgrade", "current"))
    parser.add_argument("--profile", choices=PROFILES, required=True)
    args = parser.parse_args()
    config = migration_config(Profile(args.profile))
    if args.operation == "upgrade":
        command.upgrade(config, "head")
    else:
        command.current(config, verbose=True)


if __name__ == "__main__":
    main()
