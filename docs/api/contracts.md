# API contract examples

The authoritative complete endpoint inventory, statuses, fields and encodings are in .project/PROJECT_SPEC.md §4. Examples below use synthetic data, with dummy references.

```json
{"event_id":"evt-demo-1","type":"booking.created","schema_version":1,"occurred_at":"2026-12-21T08:00:00Z","data":{"booking_ref":"B-1","check_in":"2027-02-01","check_out":"2027-02-03","guest_ref":"fictional-1"}}
```

Tenant A / producer p1 signs original bytes using ingest credential key-a. Input fields separated by LF: v1, ingest, POST, /api/v1/events, key-a, timestamp, nonce, hex body SHA256. Tenant B / producer p1 signs the same bytes using key-b. Each gets a different server event_ref and one job despite sharing external event_id. A fresh nonce retry for A returns 200 with duplicate=true, same event_ref and jobs_created=0. Changed bytes under A identity return 409. A viewer from A accessing B event_ref receives 404 and cannot infer existence. Keys are resolved by trusted mappings, not tenant headers.

Worker delivers original bytes to /internal/v1/bookings, purpose deliver, receiver credential scoped to tenant, producer and logical consumer. Receiver reply contains receipt_id, event_id, booking_ref, payload_sha256 and reservation_id. Repeated delivery returns exact stored reply. Separate tenant B has its own receipt and reservation keys.

Console session authorizes role for every scoped action. Replay accepts expected_version, reason and Idempotency-Key; same command returns prior result, different command at a stale version returns 409. Errors carry code, message, request_id, retryable and optional field_errors. Cursor pages use accepted_at and id with tenant filter.

The signed examples are covered by real PostgreSQL contract, isolation and delivery tests.

## Executable signed producer

After bootstrapping and upgrading the demo profile, run the local sender:

```powershell
.\.venv\Scripts\python.exe tools/rl.py seed --profile demo
.\.venv\Scripts\python.exe tools/rl.py start --profile demo --stack
```

In a second terminal:

```powershell
.\.venv\Scripts\python.exe -m tools.producer --profile demo --event-id evt_example_1
.\.venv\Scripts\python.exe -m tools.producer --profile demo --event-id evt_example_1
```

The first submission of a new ID returns 202 when its event and job commit. The next returns 200, same reference, duplicate true and zero jobs. The integrated stack claims and delivers the stored job. Copy its event_ref into:

```powershell
.\.venv\Scripts\python.exe -m tools.producer --profile demo --status-ref <event_ref>
```

The signed GET purpose is status and path /api/v1/events/{event_ref}/status with empty-body SHA256. Re-sign each transport request with a new nonce. The producer uses original deterministic bytes and local private signing material. A 409 means conflicting bytes or missing active route; a 429 means bounded request/backlog capacity. OpenAPI includes strict event schema, signing header parameters and response examples.
