# Verification ledger

Initial state NOT_RUN. Distinguish PASS, FAIL, SKIPPED, BLOCKED and NOT_RUN. A skipped mandatory case leaves its gate open. Index compact summaries here and keep raw artifacts ignored.

| UTC | Task/check | Code SHA and dirty flag | Environment/schema | Exact command | Exit | Passed/failed/skipped | Verdict | Evidence digest/path | Next check |
|---|---|---|---|---|---|---|---|---|---|

## Reliability matrix

| Case | Preconditions and seed | Injection and barrier | Expected | Observed | Recovery | Duration | Verdict | Test ID and report |
|---|---|---|---|---|---|---|---|---|

Populate every specification section 6 scenario and compound case. Track manual reviews, flaky repeats, reopened checks and reason a prior result remains applicable after docs-only commits.

- P00-004 — git check-ignore verified secret/private paths and allowed sample env. PASS. No application tests yet.
- P00-005 — Recovery rehearsal detected partial note with matching checkpoint and preserved it while appending resolution. PASS.

- RL-02-01 P02-001, previous code 79f093e (dirty): fresh Python lock install in isolated venv and pip check exit 0; npm ci exit 0; CLI doctor and check RL-02-01 exit 0; Ruff format/lint, mypy, pytest 2 passed 0 failed 0 skipped, TS typecheck, ESLint, Prettier passed. Locks SHA256 Python 652D61916C56C17E677B23D86E070ACD4A66C498F10C877EF77B958CC84F942D; npm 0DDC8E621D0B5E1EAC2F3A0534188BF3D4C16FE1A063E7261D5DF9A0FCEC13FE. Vitest 5 requires a different Node major; resolved by Vitest 4.1.12 and jest-dom 6.9.1.

- RL-02-02 P02-003, previous dbcf086 dirty, PostgreSQL 18.7 55432: check RL-02-02 2 passed, no failure or skip; previous revision 0001 → head → 0001 → head in migration-only profile. API scope reset after transaction, cross-schema privileges denied, evaluator read-only; demo upgraded to 0002_identity. Ruff/mypy passed.

- RL-02-03 P02-005, b604f37 dirty: first collection failed missing greenlet; added SQLAlchemy async extra and locked greenlet 3.5.6. Next test ready failed because Windows Proactor loop is incompatible with psycopg; switched test and uvicorn to selector loop. Rerun check RL-02-03: 5 passed, 0 failed/skipped including actual managed process. Ruff/mypy pass.

- RL-02-04 P02-008: gh repo view verified PRIVATE and intended owner, first git push succeeded, git ls-remote matched full local HEAD 24005b2. CI not configured or run.

- RL-03-01 P03-001, previous 0b5aa24 dirty: check RL-03-01 18 passed, 0 failed/skipped. Independent Node crypto fixed HMAC vector, body/purpose tamper, timestamp ±300 boundaries, duplicate headers/query, max chunked body, strict payload and two concurrent PostgreSQL nonce reservations (one winner). Ruff/mypy passed. Test head 0003_signed_requests.

- RL-03-02 P03-003, previous c7ea64a dirty, test DB 0004_delivery_queue: five real integration tests passed: concurrent identical requests create one event/job; two tenants independently accept same identity; changed bytes conflict; after-event injected failure rolls back event/job/journal/nonce; no active route rolls back. Quota rejects new work yet permits duplicate. Migration regression 2 passed, signing regression 18 passed. Demo upgraded to 0004.

- RL-03-03 P03-005, previous 929d340 dirty: signed HTTP contract test passed (202 durable independent DB query; repeated nonce 401; different fresh nonce duplicate 200 same reference, 409 changed body, 404 cross-tenant status, 401 tamper; OpenAPI example). Managed loopback CLI produced HTTP 202/200/200 with 1 initial job, 0 retry jobs. Full current pytest suite 33 passed, zero fails/skips; final focused contract rerun passed. Ruff/mypy passed.

- RL-04-01 P04-001, previous c3c6c09 dirty: 2 receiver auth/health tests passed; API role cannot read sink receipts and sink role cannot query sender events; signature bound to tenant credential; ingest key rejected. Actual isolated receiver process returned readiness 200 and sender endpoint 404. Sender contract regression passed. Demo/test schema 0005_receiver.

- RL-04-02 P04-003, previous 7d89847 dirty: 3 actual receipt transaction tests passed; concurrent delivery same exact response and one reservation, distinct tenant independent, changed body and business collision 409, injected post-receipt failure leaves no receipt/reservation and nonce reusable. Full regression 38 passed, none failed or skipped. All source/fixtures/migrations Ruff checks and types passed. Test/demo 0006_receipt_journal.

- RL-04-03 P04-005, previous 5b87161 dirty: real socket/managed receiver lost-result check passed (1 passed, 0 failed/skipped). Independent evaluator observed receipt and booking before sender discarded response; retry returns exactly stored receipt, one reservation, two journal observations (new, duplicate); child stopped.

- RL-05-01 P05-001, previous d8e0d46 dirty: real queue profile test 1 passed. Held oldest due job locked by independent connection, claimant skipped it and took second; after release two competing claimants yielded one winner. Future job remained ready; each leased job had one attempt/generation. Types/Ruff passed. Demo/test/queue head 0007_attempts.

- RL-05-02 P05-003, previous 612dcac dirty: actual local HTTP peer tests 3 passed. Peer verified original body and signature; independent same-role pg_stat_activity saw zero open sender transactions while handling slow I/O. Valid receipt recognized, malformed success rejected, expired lease had no dispatch marker. Ruff/mypy passed. Demo/test/queue schema 0008_dispatch.

- RL-05-03 P05-005, previous db13f50 dirty: 3 fencing/drain tests passed. Valid lease finalizes job+attempt; expired before reclaim leaves authoritative row/attempt unchanged and preserves late receipt; draining one slot completes in-flight and leaves second job ready. Real three-process sender, receiver and worker smoke produced 202, delivered signed status 200, one claim and independently one reservation with receipt. Owned processes stopped. Ruff/mypy passed; demo/test/queue 0009_finalize.

- RL-06-01 P06-001, previous 472a437 dirty: check RL-06-01 36 passed (30 retry/rate-limit boundaries, actual persisted Retry-After and no early claim then generation 2, five ingestion/overload cases). Ruff/mypy passed.

- RL-06-02 P06-003, previous 8da024f dirty: 3 real recovery tests passed (repeat passed). Owned child exited after claim with no dispatch; lease expired and was reclaimed, generation 2 claimed. Two reapers raced, one succeeded, old acknowledgment after generation 2 delivered changed no authoritative state. Actual child exited after receiving committed receiver receipt, replacement recovered same receipt and evaluator found one reservation. Child processes stopped. Ruff/mypy passed.

- RL-06-03 P06-005, previous d60cf98 dirty: 2 real replay tests passed, zero failures/skips. Two same-command concurrent requests one cycle and audit, stale expected version/different body conflict, generation monotonic and totals retained, revoked outbound credential blocks replay. Demo/test/queue head 0011_audit_scope; delivery key metadata seeded. Ruff/mypy passed.

- RL-06-04 P06-008, previous b524062 dirty: actual check RL-06-04 exit 0. Ruff format 65 files, lint pass, mypy 34 files pass, full pytest 84 passed in 50.59s; 0 failed/skipped. Includes exact five-claim budget and reaper exhaustion, real PostgreSQL migration roundtrip and child crash barriers. Local raw manifest runs/verification/P06-008.txt SHA256 55E445BD100931543D011EBFAF040F39B96A0F474BECD8382C67767EFDC18111. Full release matrix remains open.

- RL-07-01 P07-001, previous b150bc4 dirty: 3 real PostgreSQL console security tests passed (repeated after ACL restriction). Origin required, wrong password generic 401, viewer denied admin keys, logout requires CSRF and old cookie rejected. Two tenants hide membership, session revoked after role change, last admin guarded; key creation/list/rotation overlapping valid signatures and revoked old signature rejected. Ruff/mypy passed. Demo/test/queue head 0012_auth.

- RL-07-02 P07-003, previous 44b9813 dirty: final check 16 passed, 0 failed/skipped. Cross-tenant list/detail/export/cursor and wrong-scope insert denied; transaction context resets. Platform create/state lifecycle and scoped route pause/resume verified. Local peer redirect not followed and proxy env ignored. Viewer/operator replay authorization and CSRF checked, same command one result. CSV formula cases and offline docs/CSP/Host verified. Migration regression passed. Ruff/mypy passed. Initial test import failure corrected before final rerun.

- RL-07-03 P07-006, previous 8e3557c dirty: fairness check 6 passed: noisy/quiet tenant progress among first two claims, inflight cap two, expiry restores capacity, concurrent token budget accepts only one and duplicate returns original; claim/crash regression. Full current pytest 101 passed in 50.57 seconds, 0 failed/skipped, after fixing duplicate test module import names via importlib mode. Ruff/mypy passed. Verification output runs/verification/P07-006.txt SHA256 1967B01E5BA8DD74CBF789E0AA4439BD9A7CCC2FB5C2E9A2874B11C250A5039B. Demo/test/queue schema 0014_scheduler.

- RL-08-01 P08-001, previous deeda7a dirty: three lab scope tests passed. Normal profile enable rejected and lab API role denied lab schema; dedicated role run controls enforce owner/version, active singleton, bounded journal and manifest hash; actual owned receiver child launched/stopped, invalid role controls denied. Lab profile 0015_lab_control separately seeded. Ruff/mypy passed.

- RL-08-02 P08-003, previous cea75c5 dirty: three actual proxy tests passed. Receiver commit independently verified before one downstream socket drop; re-sign resend returns stored receipt bytes; proxy journal records causal order. Seeded 429 Retry-After=2 and 500/503 then 200 verified on real receiver. Owned children and sockets closed; Ruff/mypy passed.
