# Completion evidence

Initial state open. Append evidence link, revision and UTC before checking any item. Mark BLOCKED separately with reason and next action. A blocked release must never be described as complete.

## Implementation

- [ ] Native clean setup, locked dependencies, PostgreSQL migrations and working integrated frontend/backend
- [x] Signed, scoped ingestion and durable routing with duplicate/conflict protection — initial implementation evidence P06-008, previous b524062 dirty, 2026-12-21 UTC, tests/integration/test_ingest.py and tests/contract/test_events.py. Reverify at release.
- [x] Independent receipt and reservation atomicity under concurrent retries — P06-008, previous b524062 dirty, 2026-12-21 UTC, tests/receiver/test_atomic.py and tests/receiver/test_lost_result.py. Reverify at release.
- [x] Claims, leases, stale acknowledgment rejection, crash recovery, backpressure, DLQ and audited replay — core lifecycle P06-008, previous b524062 dirty, 2026-12-21 UTC, tests/queue and tests/worker. Full matrix and operator UI still open.
- [ ] Authentication, tenant isolation, rate limits, fair scheduling and observability
- [ ] All controlled simulations, eleven-step demonstration, comparison, reset and offline replay
- [ ] Automatic metric calculation, dashboards, export validation and reproducibility

## Automated and reviewed evidence

- [ ] Clean checkout install, restart, offline operation, release smoke and rollback rehearsal
- [ ] Unit, integration, contract, migration, race, security, E2E, accessibility, stress and regression evidence
- [ ] Full reliability matrix, no unresolved critical security findings and all mandatory tests passing
- [ ] Three matched reference pairs, real host details and benchmark limitations
- [ ] 16 responsive routes, visual review, keyboard journeys and no inert controls
- [ ] README, deployment and API guides, scripts, actual captures, limitations and release notes
- [ ] Private GitHub synchronized and remote workflows verified where available, blockers identified independently

## Human acceptance

- [ ] Owner ran installation, demonstration, evaluation and recovery on target Windows laptop
- [ ] Explicit positive confirmation associated with revision and date, no unresolved rejection

## Final teaching package

- [ ] All chapters and file inventory verified against accepted source
- [ ] At least 150 distinct answered questions, scripts, STAR examples and evidence-only résumé variants
- [ ] Private handoff and backup verified. No unauthorized publication
