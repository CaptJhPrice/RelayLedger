# First reliability gate

Run from repository root after the demo, test, queue and migration profiles are bootstrapped and upgraded. Test and queue profiles have synthetic keys/routes seeded. Migration is dedicated to disposable upgrade and rollback.

```powershell
.\.venv\Scripts\python.exe tools/rl.py check RL-06-04
```

This invokes Ruff, mypy and the actual pytest suite. Integration, race, recovery and contract cases use PostgreSQL 18.7 on isolated local port 55432. Controlled HTTP peers and child processes are bound to loopback. No billing or external destinations are involved.

| Invariant established through phase 6 | Evidence |
|---|---|
| Event and job atomicity, duplicate/conflicting ID | tests/integration/test_ingest.py, tests/contract/test_events.py |
| Signed replay protection, strict bytes and schema | tests/unit/test_signing.py |
| Independent credential and receipt isolation | tests/receiver/test_auth.py, tests/receiver/test_atomic.py |
| Lost response after independent effect | tests/receiver/test_lost_result.py |
| Real competing claims, no duplicate generation | tests/queue/test_claim.py |
| Outside-transaction delivery and valid receipt | tests/worker/test_dispatch.py |
| Fencing and drain | tests/worker/test_fencing.py |
| Retry lower bound, budget and overload | tests/unit/test_retry.py, tests/worker/test_retry_schedule.py, tests/worker/test_budget.py |
| Real child exits and reaping | tests/worker/test_recovery.py |
| Command-idempotent audited replay | tests/worker/test_replay.py |

The current lifecycle evidence is limited to the local single-host product and synthetic receiver. The full fault laboratory, console authentication, fairness, dashboards, benchmarks, release and owner acceptance remain future gates. Dead letters describe sender uncertainty, so replay must preserve receiver identity.

Full test results are recorded in .project/TEST_STATUS.md.
