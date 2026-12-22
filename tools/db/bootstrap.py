"""Explicit owner bootstrap for the workspace-owned PostgreSQL cluster."""

from __future__ import annotations

import argparse
import json
import secrets
from pathlib import Path
from typing import cast

import psycopg
from psycopg import sql

from relayledger.profiles import DATA_ROOT, PORT, PROFILES, Profile, Role


def bootstrap(profile: Profile) -> None:
    cluster = DATA_ROOT / ".private" / "postgres"
    password = (cluster / "bootstrap.pw").read_text(encoding="ascii").strip()
    with psycopg.connect(
        host="127.0.0.1",
        port=PORT,
        dbname="postgres",
        user="rl_bootstrap",
        password=password,
        connect_timeout=3,
        autocommit=True,
    ) as conn:
        location = conn.execute("SHOW data_directory").fetchone()
        if location is None or Path(str(location[0])).resolve() != (cluster / "data").resolve():
            raise ValueError("PostgreSQL is not the workspace-owned cluster")
        if conn.info.server_version // 10000 not in (17, 18):
            raise ValueError("Unsupported PostgreSQL major")
        credential_path = profile.credential_path
        existing = conn.execute(
            "SELECT datname FROM pg_database WHERE datname=%s", (profile.database,)
        ).fetchone()
        if not credential_path.exists():
            if existing:
                raise ValueError("Pre-existing database without local ownership record")
            credential_path.parent.mkdir(parents=True, exist_ok=True)
            with credential_path.open("x", encoding="utf-8") as output:
                json.dump({role: secrets.token_urlsafe(40) for role in profile.roles}, output)
        for role_value in profile.roles:
            role = cast(Role, role_value)
            name = profile.role(role)
            found = conn.execute(
                "SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole, rolcanlogin "
                "FROM pg_roles WHERE rolname=%s",
                (name,),
            ).fetchone()
            if found is None:
                conn.execute(
                    sql.SQL(
                        "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT "
                        "NOBYPASSRLS PASSWORD {}"
                    ).format(sql.Identifier(name), sql.Literal(profile.password(role)))
                )
            elif found != (False, False, False, False, True):
                raise ValueError("Unexpected privileges on existing role")
        database = sql.Identifier(profile.database)
        migrator = sql.Identifier(profile.role("migrator"))
        if existing is None:
            conn.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(database, migrator))
        else:
            owner = conn.execute(
                "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=%s",
                (profile.database,),
            ).fetchone()
            if owner != (profile.role("migrator"),):
                raise ValueError("Database ownership mismatch")
        conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(database))
        for role_value in profile.roles:
            conn.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    database, sql.Identifier(profile.role(cast(Role, role_value)))
                )
            )
    with profile.connect("migrator", verify_marker=False) as conn:
        conn.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        conn.execute("CREATE SCHEMA IF NOT EXISTS rl_meta")
        conn.execute("CREATE TABLE IF NOT EXISTS rl_meta.profile (profile text PRIMARY KEY)")
        marker = conn.execute("SELECT profile FROM rl_meta.profile").fetchall()
        if not marker:
            conn.execute("INSERT INTO rl_meta.profile VALUES (%s)", (profile.name,))
        elif marker != [(profile.name,)]:
            raise ValueError("Profile marker mismatch")
        for role_value in profile.roles:
            role_identifier = sql.Identifier(profile.role(cast(Role, role_value)))
            conn.execute(sql.SQL("GRANT USAGE ON SCHEMA rl_meta TO {}").format(role_identifier))
            conn.execute(sql.SQL("GRANT SELECT ON rl_meta.profile TO {}").format(role_identifier))
    print(f"Local profile {profile.name}: owner marker and restricted roles verified")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    args = parser.parse_args()
    bootstrap(Profile(args.profile))


if __name__ == "__main__":
    main()
