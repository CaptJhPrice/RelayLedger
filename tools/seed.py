"""Provision deterministic synthetic tenants and runtime-only signing credentials."""

from __future__ import annotations

import argparse
import json
import os
import secrets
from uuid import NAMESPACE_URL, uuid5

from relayledger.auth import HASHER
from relayledger.profiles import Profile


def seed(profile: Profile) -> None:
    if profile.name == "migration":
        raise ValueError("Migration profile is reserved for schema checks")
    legacy_path = profile.credential_path.with_suffix(".signing.json")
    legacy: dict[str, str] = (
        json.loads(legacy_path.read_text(encoding="utf-8")) if legacy_path.exists() else {}
    )
    with profile.connect("migrator") as db:
        existing_refs = {
            row[0]
            for row in db.execute(
                "SELECT secret_ref FROM sender.credentials UNION SELECT secret_ref FROM sink.credentials"
            ).fetchall()
        }
    for direction in ("ingest", "deliver"):
        path = profile.credential_path.with_suffix(f".{direction}.json")
        material: dict[str, str] = (
            json.loads(path.read_text(encoding="utf-8"))
            if path.exists()
            else {name: secret for name, secret in legacy.items() if name.endswith(f"-{direction}")}
        )
        for tenant_label in ("a", "b"):
            key = f"{profile.name}-{tenant_label}-{direction}"
            if key not in material:
                if key in existing_refs:
                    raise ValueError(
                        "Existing signing credential material is absent; recover private store"
                    )
                material[key] = secrets.token_hex(32)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(material), encoding="utf-8")
        os.replace(temp, path)
    with profile.connect("migrator") as db:
        for label in ("a", "b"):
            tenant = uuid5(NAMESPACE_URL, f"relayledger/{profile.name}/{label}")
            ingest_key = f"{profile.name}-{label}-ingest"
            deliver_key = f"{profile.name}-{label}-deliver"
            destination = uuid5(tenant, "bookings-v1")
            db.execute(
                "INSERT INTO sender.tenants(id,slug) VALUES (%s,%s) ON CONFLICT(id) DO NOTHING",
                (tenant, f"synthetic-{label}"),
            )
            db.execute(
                """
                INSERT INTO sender.credentials
                    (tenant_id,key_id,producer_id,key_version,secret_ref,valid_until)
                VALUES (%s,%s,'producer',1,%s,now()+interval '365 days')
                ON CONFLICT(key_id) DO NOTHING
            """,
                (tenant, ingest_key, ingest_key),
            )
            db.execute(
                """
                INSERT INTO sink.credentials
                    (tenant_id,key_id,producer_id,consumer_id,key_version,secret_ref,valid_until)
                VALUES (%s,%s,'producer','bookings',1,%s,now()+interval '365 days')
                ON CONFLICT(key_id) DO NOTHING
            """,
                (tenant, deliver_key, deliver_key),
            )
            db.execute(
                """
                INSERT INTO sender.delivery_credentials
                    (tenant_id,key_id,producer_id,consumer_id,valid_until)
                VALUES (%s,%s,'producer','bookings',now()+interval '365 days')
                ON CONFLICT(tenant_id,key_id) DO NOTHING
                """,
                (tenant, deliver_key),
            )
            db.execute(
                """
                INSERT INTO sender.destinations
                    (id,tenant_id,consumer_id,alias,version,signing_key_ref)
                VALUES (%s,%s,'bookings',%s,1,%s)
                ON CONFLICT(id) DO NOTHING
            """,
                (
                    destination,
                    tenant,
                    "fault_proxy" if profile.name == "lab" else "receiver",
                    deliver_key,
                ),
            )
            db.execute(
                """
                INSERT INTO sender.subscriptions
                    (id,tenant_id,producer_id,event_type,consumer_id,destination_id,version)
                VALUES (%s,%s,'producer','booking.created','bookings',%s,1)
                ON CONFLICT(id) DO NOTHING
            """,
                (uuid5(tenant, "subscription-v1"), tenant, destination),
            )
    seed_console(profile)
    print(f"Synthetic tenants provisioned for {profile.name}; signing material stored locally")


def seed_console(profile: Profile) -> None:
    path = profile.credential_path.with_suffix(".console.json")
    material: dict[str, str] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    accounts = [
        ("platform", None, "admin"),
        ("a-admin", "a", "admin"),
        ("a-operator", "a", "operator"),
        ("a-viewer", "a", "viewer"),
        ("b-admin", "b", "admin"),
        ("b-viewer", "b", "viewer"),
    ]
    with profile.connect("migrator") as db:
        existing = {row[0] for row in db.execute("SELECT login FROM sender.principals").fetchall()}
    for alias, _, _ in accounts:
        login = f"{profile.name}-{alias}"
        if login not in material:
            if login in existing:
                raise ValueError("Existing console password absent; recover private store")
            material[login] = secrets.token_urlsafe(24)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(material), encoding="utf-8")
    os.replace(temp, path)
    with profile.connect("migrator") as db:
        for alias, label, role in accounts:
            login = f"{profile.name}-{alias}"
            principal = uuid5(NAMESPACE_URL, f"relayledger/{profile.name}/principal/{alias}")
            if login not in existing:
                db.execute(
                    """
                    INSERT INTO sender.principals(id,login,password_hash,platform_admin)
                    VALUES (%s,%s,%s,%s) ON CONFLICT(login) DO NOTHING
                """,
                    (principal, login, HASHER.hash(material[login]), alias == "platform"),
                )
            if label is not None:
                tenant = uuid5(NAMESPACE_URL, f"relayledger/{profile.name}/{label}")
                db.execute(
                    """
                    INSERT INTO sender.memberships(tenant_id,principal_id,role)
                    VALUES (%s,%s,%s) ON CONFLICT(tenant_id,principal_id) DO NOTHING
                """,
                    (tenant, principal, role),
                )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    args = parser.parse_args()
    seed(Profile(args.profile))


if __name__ == "__main__":
    main()
