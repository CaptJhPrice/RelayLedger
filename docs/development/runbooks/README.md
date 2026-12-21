# Incident runbooks

All commands are PowerShell from the RelayLedger root. Use only the local selected profile.

```powershell
.\.venv\Scripts\python.exe -m tools.monitor --profile demo --count 3 --interval 2
.\.venv\Scripts\python.exe tools/rl.py status --profile demo
```

The monitor is read-only: PostgreSQL marker readiness, sender/receiver HTTP readiness status, actual queue counts, boot heartbeat freshness, worker RSS and host available memory. Worker RSS covers only registered active workers. Do not interpret host CPU or memory as benchmark workload capacity.

## Backlog

Check ready, retry_wait, leased, dead, worker freshness and oldest due age in /api/v1/queues and /api/v1/metrics/summary. A rising ready count with live receiver suggests claim capacity or tenant inflight limit. A high future retry count often follows recorded Retry-After. Investigate scoped event and attempt timeline before changing capacity. Rejecting excess new ingress via 429 preserves existing accepted work. For dead jobs reconcile receiver evidence before an authorized versioned replay.

## Database unavailable

Liveness can remain HTTP 200 while readiness returns 503. Confirm only the marked project cluster:

```powershell
& .private\postgres\dist\pgsql\bin\pg_isready.exe -h 127.0.0.1 -p 55432
& .private\postgres\dist\pgsql\bin\pg_ctl.exe -D .private\postgres\data status
```

If the owned cluster is stopped, start that exact project data directory:

```powershell
& .private\postgres\dist\pgsql\bin\pg_ctl.exe -D .private\postgres\data -l .private\postgres\server.log start -w -t 30
.\.venv\Scripts\python.exe tools/rl.py db current --profile demo
```

Do not alter any unrelated Windows service. If readiness was lost during a signed acceptance, re-sign the original immutable body with a fresh nonce; this determines whether a prior commit survived. Tests exercise actual unavailable connection 503 and restoration 202.

## Receiver outage

Confirm receiver readiness on port 8001. If its owned foreground terminal was stopped, launch another receiver process on the same profile and port after checking for collisions:

```powershell
.\.venv\Scripts\python.exe -m tools.receiver --profile demo
```

Watch retries and queue drain. Transport error does not establish whether a booking was performed; compare independent receipt counts. Persisted retries and the reaper retain accepted work.

## Worker death

A worker boot with heartbeat age over 15 seconds is stale. This is a health observation. Lease expiry—not a heartbeat guess—authorizes reclaim. With receiver ready, start a new worker if the prior owned worker is stopped:

```powershell
.\.venv\Scripts\python.exe -m tools.worker --profile demo --concurrency 2
```

New boot ID should report fresh heartbeat. Monitor the expired job generation and its replacement claim; stale acknowledgment is separate evidence. Before planned stop, Ctrl+C requests drain in the foreground worker terminal. Unresolved work stays durable until reclaimed.

## Signing key rotation

Use tenant-admin session via the local console or authenticated local API. List keys (metadata only), rotate the current key using its scoped ID, provision the returned signing secret locally, and test signing with the new key. The old key's overlap is at most five minutes. Revoke when the producer has switched; test rejected old signatures. Record the audit reference. Do not paste secrets or private credential files into the chat or logs.

## Suspected unauthorized access

Revoke the affected scoped key or disable the affected membership; session revocation occurs on membership changes. Inspect the tenant audit and sanitized request ID, not raw credentials. Preserve ignored evidence privately, avoid global deletion, and run `tools/rl.py check RL-07-02` from the local venv before resuming affected work.

Observed 2026-12-21, queue profile: after stopping an owned worker, stale was observed 13.11 seconds later (threshold 15 seconds from last heartbeat). PostgreSQL remained ready. Seven monitor/health/outage checks passed. Windows virtualenv launcher PID can differ from actual Python interpreter PID; ownership is checked via live subprocess descendants rather than PID equality.
