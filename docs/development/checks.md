# Planned verification mapping

| Invariant | Acceptance task IDs |
|---|---|
| Toolchain fail closed and reproducible install | RL-02-01, RL-14-03 |
| Composite identities, roles, schema and DB isolation | RL-02-02, RL-07-02 |
| Profile marker and readiness | RL-02-03 |
| HMAC, freshness, nonce and bounded strict JSON | RL-03-01, RL-04-01 |
| Durable event plus jobs, duplicate/conflict, status | RL-03-02, RL-03-03 |
| Independent atomic receipt and business uniqueness | RL-04-02, RL-04-03 |
| Bounded claim, no network DB transaction, fencing | RL-05-01, RL-05-02, RL-05-03 |
| Retry budget, unknown outcome, expiry and replay | RL-06-01, RL-06-02, RL-06-03, RL-06-04 |
| Auth, CSRF, keys, scoping and fairness | RL-07-01, RL-07-02, RL-07-03 |
| Lab scope, controlled schedule, full scenario matrix | RL-08-01, RL-08-02, RL-08-03 |
| Redacted telemetry, query totals and runbooks | RL-09-01, RL-09-02, RL-09-03 |
| All console interactions and accessible state | RL-10-01 through RL-10-05, RL-13-02 |
| Eleven facts, playback/reset, timed demos | RL-11-01 through RL-11-03 |
| Paired manifests, validated metrics, three reference pairs | RL-12-01 through RL-12-04 |
| Full DB and UI regressions, bounded load | RL-13-01 through RL-13-04 |
| Local release, rollback, clean setup/offline restart | RL-14-01 through RL-14-03 |
| Evidence doc audit and private sync | RL-15-01 through RL-15-03 |
| Candidate freeze and explicit owner acceptance | RL-16-01 through RL-16-03 |

Exact executable checks will be added to the registry as their implementation becomes available. Unknown or unavailable IDs must fail closed.

RL-02-01: tools/rl.py check RL-02-01 invokes actual pip, Ruff, mypy, pytest toolchain, TypeScript, ESLint and Prettier. Additional fresh-lock install verified separately.

RL-02-02: bootstrap the dedicated migration profile, then tools/rl.py check RL-02-02 runs two real PostgreSQL tests for migration roundtrip/permissions and unknown profile.

RL-02-03: bootstrap and migrate test profile, then tools/rl.py check RL-02-03 exercises real async readiness, dependency loss, marker mismatch, invalid settings and managed loopback process launch.

RL-03-01: test profile migrated, tools/rl.py check RL-03-01 exercises signing, strict request body and real nonce race.

RL-03-02: tools/rl.py check RL-03-02 runs real five-case transaction suite. Test and demo profiles use 0004_delivery_queue.

RL-03-03: bootstrap/migrate/seed test then check RL-03-03 exercises signed HTTP ingestion and status with real PostgreSQL. Actual loopback CLI smoke additionally recorded.

RL-04-01: migrate/seed test profile, then check RL-04-01 verifies separate credential mapping, wrong-key refusal, role isolation and receiver health; separate process launch observed.

RL-04-02: test profile upgraded to 0006, tools/rl.py check RL-04-02 runs three actual receipt and booking transaction cases.

RL-04-03: tools/rl.py check RL-04-03 starts owned receiver process, discards first response after independent commit, retries signed immutable bytes and reconciles one reservation.

RL-05-01: bootstrap/migrate/seed queue profile (disposable queue tests), then check RL-05-01 proves competing SKIP LOCKED claims and attempt persistence.

RL-05-02: check RL-05-02 runs controlled real loopback HTTP peer with DB transaction probe and fenced dispatch.

RL-05-03: check RL-05-03 verifies unexpired fence, expired-before-reclaim rejection/late evidence, and drain at a real controlled response barrier. Actual three-process smoke additionally verified.

RL-06-01: check RL-06-01 invokes retry/rate-limit units, schedule persisted against PostgreSQL and ingestion backpressure integration tests. Retry horizon 300 seconds; five claims per cycle and full jitter up to min(30s, 0.5s × 2^(attempt-1)).

RL-06-02: check RL-06-02 runs bounded actual child crash barriers, two-reaper race and stale acknowledgment checks on queue profile.

RL-06-03: check RL-06-03 exercises scoped durable DLQ, audited replay command race and revoked key denial.

RL-06-04: check RL-06-04 runs Ruff format/lint, mypy and the complete current pytest suite. tools/rl.py verify --suite full additionally invokes the locked toolchain checks.

RL-07-01: migrate/seed test profile then check RL-07-01 verifies login, logout/revoked token, CSRF, scoped admin roles, membership revocation/last admin, key rotation overlap and revoke.

RL-07-02: check RL-07-02 executes tenant isolation, safe exports, platform and route admin, RLS, fixed transport/redirect/proxy, scoped replay and real migration tests.

RL-07-03: check RL-07-03 runs noisy/quiet fairness, token bucket contention/backpressure, competing claims and actual crash recovery. Full regression after schema 0014 separately recorded.

RL-08-01: bootstrap/migrate/seed lab profile, check RL-08-01 verifies disabled scope, lab role separation, owner state and process ownership.

RL-08-02: check RL-08-02 starts real receiver and bounded loopback proxy with commit-aware lost result and deterministic response schedule.
\nRL-08-03: check RL-08-03 verifies run manifest/report hashes, complete actual scenario keys and independent DB counts via tools.lab_matrix verify, then runs lab scope, proxy, dependency outage/recovery and revoked-session cached-result tests. Rebuild matrix via tools/rl.py demo <scenario> and tools.lab_matrix collect. Local evidence is required for this expensive gate.

RL-09-01: check RL-09-01 verifies structured logs, actual heartbeat and role access, and a real managed lost-ack run's cross-process trace IDs.

RL-09-02: check RL-09-02 verifies independent totals and sample/history, search/facet/date range, keyset cursor under active insert, actual receipt trace, tenant worker scope and platform resource detail.

RL-09-03: check RL-09-03 measures actual stopped worker becoming stale, real DB health/marker and controlled unavailable-connection recovery, using local read-only monitor.

RL-10-01: check RL-10-01 builds the frontend and runs ESLint, Prettier and actual Chromium shell tests against the test API. Regenerate types from actual OpenAPI after server contract edits.
