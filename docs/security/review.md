# System security and recovery review

Review execution P13-001, code revision d883c2e. The complete backend suite passed 126 tests in 131 seconds against the native isolated PostgreSQL cluster. The retained 19 controlled lab cases were independently reconciled. Ruff and mypy passed. The reference evaluation results are recorded in `docs/benchmarks/reference-results.md`.

| Requirement | Verified evidence |
|---|---|
| Request signing, nonce and immutable ingestion | `tests/unit/test_signing.py`, `tests/contract/test_events.py`, `tests/integration/test_ingest.py` include atomic event/job rollback, concurrent duplicate transmission, changed payload conflict, and outage response. |
| Receiver isolation and effect atomicity | `tests/receiver/test_auth.py`, `test_atomic.py`, `test_lost_result.py` cover receiver role, concurrent receipts, transaction rollback and fresh signed retransmission. |
| Claims, retries, ownership and recovery | `tests/queue/test_claim.py`, `tests/worker/test_fencing.py`, `test_recovery.py`, `test_retry_schedule.py` include real child crashes, two reapers, stale replies, lease fencing, persisted retry deadlines and bounded drain. |
| Operator permissions and replay auditing | `tests/worker/test_replay.py`, `tests/security/test_auth.py`, `test_isolation.py` exercise scope, session revocation, CSRF, key rotation, last-admin protection, direct routes and CSV injection. |
| Tenant constraints and network destinations | `tests/tenancy/test_fairness.py`, `tests/worker/test_target.py`, `tests/security/test_isolation.py` check quiet-tenant progress, concurrent token budget, scoped database access, approved aliases and redirect refusal. |
| Database privileges and migration | `tests/migrations/test_foundation.py`, `tests/evaluation/test_manifest.py`, `tests/integration/test_health.py` exercise migration roundtrip, role grants, profile marker and baseline-only fixture permissions. |
| Laboratory and evaluation controls | `tests/lab/test_scope.py`, `test_proxy.py`, `tests/evaluation/test_api.py`, `test_coordination.py` cover default-disabled controls, scoped ownership, real process teardown and evaluation lock. |
| Metrics and report integrity | `tests/evaluation/test_metrics.py`, `tests/lab/test_recording.py`, three independently reconciled reference pairs and 19 lab reports. |

No failures or skips were reported by the complete backend suite. Browser review, capacity investigation and release-specific checks remain subsequent Phase 13–16 gates. The platform is an isolated local synthetic system with a fixed destination policy. Its durability guarantees depend on the database and receiver transaction boundaries. Remote deployment and production security certification are outside the observed evidence.
