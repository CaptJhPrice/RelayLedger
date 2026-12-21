"""Synthetic signed producer. Use the same event ID to resend the same bytes."""

from __future__ import annotations

import argparse
import json
from uuid import UUID

import httpx

from relayledger.credentials import resolve_secret
from relayledger.profiles import PROFILES, Profile
from relayledger.signing import digest, parse_event, sign


def booking_bytes(event_id: str) -> bytes:
    payload = {
        "event_id": event_id,
        "type": "booking.created",
        "schema_version": 1,
        "occurred_at": "2026-12-21T08:00:00Z",
        "data": {
            "booking_ref": f"B-{event_id}"
            if len(event_id) <= 62
            else f"B-{digest(event_id.encode())[:62]}",
            "check_in": "2027-02-01",
            "check_out": "2027-02-03",
            "guest_ref": "fictional-1",
        },
    }
    body = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode()
    parse_event(body)
    return body


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--tenant", choices=("a", "b"), default="a")
    parser.add_argument("--port", type=int, default=8000)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--event-id")
    group.add_argument("--status-ref", type=UUID)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Invalid local port")
    profile = Profile(args.profile)
    key = f"{profile.name}-{args.tenant}-ingest"
    secret = resolve_secret(profile, key)
    if args.event_id is not None:
        body = booking_bytes(args.event_id)
        path = "/api/v1/events"
        method, purpose = "POST", "ingest"
    else:
        body = b""
        path = f"/api/v1/events/{args.status_ref}/status"
        method, purpose = "GET", "status"
    headers = sign(secret, purpose, method, path, key, body)
    if method == "POST":
        headers["Content-Type"] = "application/json"
    try:
        response = httpx.request(
            method,
            f"http://127.0.0.1:{args.port}{path}",
            headers=headers,
            content=body,
            trust_env=False,
            timeout=5,
            follow_redirects=False,
        )
    except httpx.HTTPError:
        print("Request failed; retry using the original event ID")
        return 1
    print(f"HTTP {response.status_code}")
    print(json.dumps(response.json(), indent=2))
    return 0 if response.is_success else 1


if __name__ == "__main__":
    raise SystemExit(main())
