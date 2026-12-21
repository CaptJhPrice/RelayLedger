# API contract examples

The authoritative complete endpoint inventory, statuses, fields and encodings are in .project/PROJECT_SPEC.md §4. Examples below use synthetic data, with dummy references.

```json
{"event_id":"evt-demo-1","type":"booking.created","schema_version":1,"occurred_at":"2026-12-21T08:00:00Z","data":{"booking_ref":"B-1","check_in":"2027-02-01","check_out":"2027-02-03","guest_ref":"fictional-1"}}
```

Tenant A / producer p1 signs original bytes using ingest credential key-a. Input fields separated by LF: v1, ingest, POST, /api/v1/events, key-a, timestamp, nonce, hex body SHA256. Tenant B / producer p1 signs the same bytes using key-b. Each gets a different server event_ref and one job despite sharing external event_id. A fresh nonce retry for A returns 200 with duplicate=true, same event_ref and jobs_created=0. Changed bytes under A identity return 409. A viewer from A accessing B event_ref receives 404 and cannot infer existence. Keys are resolved by trusted mappings, not tenant headers.

Worker delivers original bytes to /internal/v1/bookings, purpose deliver, receiver credential scoped to tenant, producer and logical consumer. Receiver reply contains receipt_id, event_id, booking_ref, payload_sha256 and reservation_id. Repeated delivery returns exact stored reply. Separate tenant B has its own receipt and reservation keys.

Console session authorizes role for every scoped action. Replay accepts expected_version, reason and Idempotency-Key; same command returns prior result, different command at a stale version returns 409. Errors carry code, message, request_id, retryable and optional field_errors. Cursor pages use accepted_at and id with tenant filter.

All examples are plans until implementation and contract tests run.
