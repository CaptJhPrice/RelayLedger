"""Provision only fresh owned benchmark tenants and local transport keys."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from uuid import UUID, uuid4

from relayledger.profiles import Profile


@dataclass(frozen=True)
class Namespace:
    tenant_id: UUID
    ingest_key: str
    deliver_key: str


def provision(profile: Profile, slots: int, run_id: UUID, warmup: bool = False) -> Namespace:
    if profile.name not in ("baseline", "candidate"):
        raise ValueError("Evaluation namespaces require dedicated profiles")
    tenant = uuid4()
    destination = uuid4()
    suffix = run_id.hex + ("-warm" if warmup else "")
    ingest = f"bench-{suffix}-ingest"
    deliver = f"bench-{suffix}-deliver"
    for key, direction in ((ingest, "ingest"), (deliver, "deliver")):
        directory = profile.credential_path.parent / f"{profile.name}-secrets" / direction
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / f"{key}.key").open("x", encoding="ascii") as file:
            file.write(secrets.token_hex(32))
    with profile.connect("migrator") as db:
        db.execute(
            "INSERT INTO sender.tenants(id,slug,backlog_limit) VALUES (%s,%s,10000)",
            (tenant, "bench-" + suffix),
        )
        db.execute(
            "UPDATE sender.scheduler SET in_flight_limit=%s WHERE tenant_id=%s", (slots, tenant)
        )
        db.execute(
            """
            INSERT INTO sender.credentials(tenant_id,key_id,producer_id,key_version,secret_ref,valid_until)
            VALUES (%s,%s,'producer',1,%s,clock_timestamp()+interval '1 day')
        """,
            (tenant, ingest, ingest),
        )
        db.execute(
            """
            INSERT INTO sink.credentials(tenant_id,key_id,producer_id,consumer_id,key_version,secret_ref,valid_until)
            VALUES (%s,%s,'producer','bookings',1,%s,clock_timestamp()+interval '1 day')
        """,
            (tenant, deliver, deliver),
        )
        db.execute(
            """
            INSERT INTO sender.delivery_credentials(tenant_id,key_id,producer_id,consumer_id,valid_until)
            VALUES (%s,%s,'producer','bookings',clock_timestamp()+interval '1 day')
        """,
            (tenant, deliver),
        )
        db.execute(
            """
            INSERT INTO sender.destinations(id,tenant_id,consumer_id,alias,version,signing_key_ref)
            VALUES (%s,%s,'bookings','fault_proxy',1,%s)
        """,
            (destination, tenant, deliver),
        )
        db.execute(
            """
            INSERT INTO sender.subscriptions(id,tenant_id,producer_id,event_type,consumer_id,destination_id,version)
            VALUES (%s,%s,'producer','booking.created','bookings',%s,1)
        """,
            (uuid4(), tenant, destination),
        )
    return Namespace(tenant, ingest, deliver)


def disable(profile: Profile, namespace: Namespace) -> None:
    if profile.name not in ("baseline", "candidate"):
        raise ValueError("Wrong evaluation profile")
    with profile.connect("migrator") as db:
        db.execute(
            "UPDATE sender.tenants SET state='disabled' WHERE id=%s AND slug LIKE 'bench-%%'",
            (namespace.tenant_id,),
        )
