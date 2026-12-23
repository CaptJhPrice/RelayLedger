# Task register

Checkpoint P16-005 • 2026-12-23T06:19:06+00:00. Task transitions below.

## RL-00-01 • Inventory Windows tools, ports, disk, Git ownership and runtime limits

- Dependencies — none
- Acceptance — Record versions or blockers with no secrets and select native or justified fallback
- Status — VERIFIED
- Paths — .project/ENVIRONMENT.md
- Verification — `Get-Command git, py, node, npm.cmd, psql, gh, codex.cmd -ErrorAction Continue`
- Result and evidence — 2026-12-21T14:34:51+00:00. Sanitized environment inventory recorded. Native tools available; isolated PostgreSQL 17/18 needed for DB phase; owner confirmed GitHub account.
- Remaining — None.

## RL-00-02 • Protect private paths and establish local Git baseline

- Dependencies — RL-00-01
- Acceptance — git check-ignore protects sample secrets and private notes but allows .env.example
- Status — VERIFIED
- Paths — .gitignore AGENTS.md .env.example
- Verification — `git check-ignore -v --no-index .env .private/probe docs/interview-preparation/probe.md`
- Result and evidence — 2026-12-21T14:34:53+00:00. git check-ignore confirmed secret, private teaching, and run paths ignored; .env.example returned 1 (trackable). Git main initialized.
- Remaining — None.

## RL-00-03 • Initialize ledger, readme, docs and recovery drill

- Dependencies — RL-00-02
- Acceptance — All tracking paths exist and an interrupted dummy task resumes without losing edits
- Status — VERIFIED
- Paths — .project/ README.md CHANGELOG.md docs/
- Verification — `Get-ChildItem -Force .project`
- Result and evidence — 2026-12-21T14:35:23+00:00. All tracker files and documentation indexes present; recovery drill detected incomplete note, matched checkpoint, preserved and resolved it. Private notes ignored.
- Remaining — None.

## RL-01-01 • Map user journeys, non-goals, threat boundaries and integration contracts

- Dependencies — RL-00-03
- Acceptance — Trace booking through separate commits and identify ambiguous outcome
- Status — VERIFIED
- Paths — docs/architecture/context.md docs/security/threat-model.md
- Verification — `Get-Content docs/architecture/context.md`
- Result and evidence — 2026-12-21T14:36:50+00:00. Reviewed separate acceptance, claim, receiver and finalize commits plus dropped response; trust boundaries, roles, non-goals and abuse checks mapped.
- Remaining — None.

## RL-01-02 • Design relational keys, access policies, state machine and lock order

- Dependencies — RL-01-01
- Acceptance — Every transition has actor, predicate and rollback rule including stale replies
- Status — VERIFIED
- Paths — docs/architecture/schema.md docs/architecture/states.md
- Verification — `Get-Content docs/architecture/schema.md`
- Result and evidence — 2026-12-21T14:36:51+00:00. Reviewed all lifecycle transitions with actor, predicate, atomic changes, rollback, stale response and consistent lock order; independent schemas and scoped uniqueness documented.
- Remaining — None.

## RL-01-03 • Record ADRs, test IDs and API examples

- Dependencies — RL-01-02
- Acceptance — Show two-tenant examples and map every invariant to a planned test
- Status — VERIFIED
- Paths — docs/architecture/decisions/ docs/api/contracts.md
- Verification — `Get-ChildItem docs/architecture/decisions, docs/api`
- Result and evidence — 2026-12-21T14:36:52+00:00. Two tenant examples and planned check map reviewed; ADRs capture correctness tradeoffs, hardware and revisit conditions.
- Remaining — None.

## RL-02-01 • Pin Python and frontend tools and implement verification entry point

- Dependencies — RL-01-03
- Acceptance — Fresh install, format, lint, type checks and unknown check fails closed
- Status — VERIFIED
- Paths — pyproject.toml requirements.lock web/package-lock.json tools/rl.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-02-01`
- Result and evidence — 2026-12-21T14:43:20+00:00. Fresh pinned Python lock and npm ci passed. CLI doctor and check passed including two pytest cases, format, lint, type checks. PostgreSQL 18.7 isolated cluster accepting on 55432.
- Remaining — None.

## RL-02-02 • Bootstrap roles and independent schemas with Alembic

- Dependencies — RL-02-01
- Acceptance — Fresh upgrade, previous revision and disposable rollback tested with permissions
- Status — VERIFIED
- Paths — migrations/ tools/db/ tests/migrations/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-02-02`
- Result and evidence — 2026-12-21T14:46:13+00:00. Real PostgreSQL 18.7 migration test 2 passed; independent schemas, scoped credentials, role grants and rollback/upgrade verified on migration-only profile. Demo at 0002_identity.
- Remaining — None.

## RL-02-03 • Set up FastAPI, typed settings, health, fixtures and local launchers

- Dependencies — RL-02-02
- Acceptance — Live and unavailable DB readiness differ correctly and test profiles reject unsafe DB names
- Status — VERIFIED
- Paths — src/relayledger/ tests/integration/ tools/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-02-03`
- Result and evidence — 2026-12-21T14:49:01+00:00. Actual FastAPI foreground process and async database health verified: five integration tests pass. Missing async extra and Windows loop mismatch fixed. Test DB is at 0002_identity.
- Remaining — None.

## RL-02-04 • Configure private remote and community files

- Dependencies — RL-02-03
- Acceptance — Confirm authenticated owner, PRIVATE visibility and safe first push or record remote blocker
- Status — VERIFIED
- Paths — .github/ CONTRIBUTING.md SECURITY.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-02-04`
- Result and evidence — 2026-12-21T14:50:13+00:00. Confirmed PRIVATE remote identity and first push; ls-remote matched local HEAD 24005b2. No workflows or deployment configured.
- Remaining — None.

## RL-03-01 • Implement signed byte contract, timestamp, nonce and payload bounds

- Dependencies — RL-02-03
- Acceptance — Known vectors, tamper, oversized chunked input, skew and reused nonce rejected as specified
- Status — VERIFIED
- Paths — src/relayledger/signing.py tests/unit/test_signing.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-03-01`
- Result and evidence — 2026-12-21T14:53:33+00:00. 18 signing and nonce tests passed including real DB race and independent HMAC vector. Test schema 0003_signed_requests.
- Remaining — None.

## RL-03-02 • Implement event and job transaction with conflict semantics

- Dependencies — RL-03-01
- Acceptance — Parallel duplicate creates one event per scoped identity and no partial jobs after injected failure
- Status — VERIFIED
- Paths — src/relayledger/ingestion/ tests/integration/test_ingest.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-03-02`
- Result and evidence — 2026-12-21T14:56:59+00:00. 5 actual transactional tests passed; 2 migration and 18 signing regression checks also passed. Test/demo at 0004_delivery_queue.
- Remaining — None.

## RL-03-03 • Build status, error mapping, correlation and sample producer

- Dependencies — RL-03-02
- Acceptance — Verify 202 only after commit, same identity retry 200, changed bytes 409 and OpenAPI examples
- Status — VERIFIED
- Paths — src/relayledger/api/ tools/producer.py tests/contract/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-03-03`
- Result and evidence — 2026-12-21T15:01:31+00:00. HTTP contract test real PostgreSQL and managed producer CLI succeeded, 202 then 200 duplicate then 200 status. Current regression 33 passed. Demo/test schema 0004, seed tenants present.
- Remaining — None.

## RL-04-01 • Implement separate sink process, mapped signing key and receipt constraints

- Dependencies — RL-03-03
- Acceptance — Other tenant keys denied and sender credentials cannot read sink DB
- Status — VERIFIED
- Paths — src/receiver/ migrations/sink/ tests/receiver/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-04-01`
- Result and evidence — 2026-12-21T15:04:58+00:00. Receiver auth/health 2 passed, sender contract regression passed; separate managed receiver process verified and stopped. Demo/test schema 0005_receiver.
- Remaining — None.

## RL-04-02 • Store deterministic response and booking atomically

- Dependencies — RL-04-01
- Acceptance — Concurrent redelivery returns same receipt and conflicting booking rolls back both inserts
- Status — VERIFIED
- Paths — src/receiver/booking.py tests/receiver/test_atomic.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-04-02`
- Result and evidence — 2026-12-21T15:07:33+00:00. 3 receiver atomicity tests and full 38-test regression passed. Exact receipt reuse, business collision rollback and injected fault verified. Demo/test at 0006_receipt_journal.
- Remaining — None.

## RL-04-03 • Prove lost result with manual resend before automation

- Dependencies — RL-04-02
- Acceptance — Discard first response, re-sign and verify one independent effect
- Status — VERIFIED
- Paths — tests/receiver/test_lost_result.py docs/architecture/receipt.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-04-03`
- Result and evidence — 2026-12-21T15:08:34+00:00. Manual lost-result process test passed. Real receiver commit observed independently before response discard; fresh signed resend returned stored receipt, one reservation, two observations. Child stopped.
- Remaining — None.

## RL-05-01 • Implement bounded due-job claim and attempt creation

- Dependencies — RL-04-03
- Acceptance — Two connections skip held row and never concurrently own same generation
- Status — VERIFIED
- Paths — src/relayledger/queue/ tests/queue/test_claim.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-05-01`
- Result and evidence — 2026-12-21T15:11:12+00:00. Real PostgreSQL claim race passed. Held due job skipped, one remaining generation won, attempts persisted, future job untouched. Dedicated queue profile at 0007.
- Remaining — None.

## RL-05-02 • Run pooled HTTPX dispatch with signed immutable payload and hard deadlines

- Dependencies — RL-05-01
- Acceptance — Probe no open sender transaction during slow I/O and reject invalid response shape
- Status — VERIFIED
- Paths — src/relayledger/worker/ tests/worker/test_dispatch.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-05-02`
- Result and evidence — 2026-12-21T15:14:14+00:00. Three controlled real HTTP tests passed: no sender DB transaction during slow I/O, immutable signed bytes, invalid success rejected and expired lease does not dispatch. DB head 0008.
- Remaining — None.

## RL-05-03 • Finalize with fenced writes and coordinated shutdown

- Dependencies — RL-05-02
- Acceptance — Expired owner updates zero rows even before reclaim and drain stops new claims
- Status — VERIFIED
- Paths — src/relayledger/worker/finalize.py tests/worker/test_fencing.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-05-03`
- Result and evidence — 2026-12-21T15:17:57+00:00. Three real fence/drain tests passed and actual three-process signed ingestion delivered in one claim with independently one reservation. Managed processes stopped. DB head 0009.
- Remaining — None.

## RL-06-01 • Implement jitter, Retry-After, classification, backpressure and attempt budget

- Dependencies — RL-05-03
- Acceptance — Boundary clock, malformed header, overload and excessive delays follow recorded policy
- Status — VERIFIED
- Paths — src/relayledger/retry.py tests/unit/test_retry.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-06-01`
- Result and evidence — 2026-12-21T15:19:39+00:00. 36 retry, clock, backpressure and real schedule tests passed, no fails/skips. Retry horizon and bounded attempts documented.
- Remaining — None.

## RL-06-02 • Run reclaim loop and crash barriers

- Dependencies — RL-06-01
- Acceptance — Crash around claim, dispatch and commit, race two reapers and reject stale completion
- Status — VERIFIED
- Paths — src/relayledger/reaper.py tests/recovery/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-06-02`
- Result and evidence — 2026-12-21T15:22:47+00:00. 3 actual crash/reclaim tests passed including exit after claim, two-reaper race and old ACK, exit after committed receipt and single reservation after replacement. No child processes remain.
- Remaining — None.

## RL-06-03 • Add DLQ and command-idempotent audited replay

- Dependencies — RL-06-02
- Acceptance — Replay race creates one cycle and preserves old receipts and generation
- Status — VERIFIED
- Paths — src/relayledger/replay.py tests/recovery/test_replay.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-06-03`
- Result and evidence — 2026-12-21T15:25:40+00:00. Two real replay tests passed, one audit/one cycle on command race, version conflict, retained attempts/generation and revoked-key denial. DB head 0011.
- Remaining — None.

## RL-06-04 • Run first full reliability gate

- Dependencies — RL-06-03
- Acceptance — All applicable lifecycle tests pass against real PostgreSQL with bounded waits
- Status — VERIFIED
- Paths — tests/reliability/ docs/development/reliability.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-06-04`
- Result and evidence — 2026-12-21T15:27:32+00:00. Full current gate exit 0: 84 pytest passed in 50.59 seconds, Ruff format/lint and mypy passed; no failures/skips. Manifest hash recorded. Phase 6 core lifecycle complete.
- Remaining — None.

## RL-07-01 • Implement sessions, membership, keys, rotation and audit

- Dependencies — RL-06-04
- Acceptance — Logout, CSRF, revoked role, last admin and key overlap cases verified
- Status — VERIFIED
- Paths — src/relayledger/auth/ tests/security/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-07-01`
- Result and evidence — 2026-12-21T15:35:15+00:00. Three real console auth cases passed after project-local private ACL protection. Session/CSRF, two-tenant membership, revocation, last admin and key overlap/revoke verified. DB head 0012.
- Remaining — None.

## RL-07-02 • Enforce scoped SQL, RLS, fixed local destinations and safe rendering

- Dependencies — RL-07-01
- Acceptance — Connection reuse, hidden ID, export, redirect, proxy and cross-tenant negative cases pass
- Status — VERIFIED
- Paths — migrations/ src/relayledger/policies/ tests/security/test_isolation.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-07-02`
- Result and evidence — 2026-12-21T15:42:35+00:00. 16 scoped resource, authorization, RLS, export, approved-route, proxy/redirect and migration tests passed; session rechecked at resource access. DB head 0013.
- Remaining — None.

## RL-07-03 • Implement quota locks and fair turn scheduling after safety gate

- Dependencies — RL-07-02
- Acceptance — No lost permits after death, no silent drops under load and quiet tenant progresses
- Status — VERIFIED
- Paths — src/relayledger/scheduler.py tests/tenancy/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-07-03`
- Result and evidence — 2026-12-21T15:46:51+00:00. 6 fairness/claim/crash checks and full 101-test regression passed. Persistent token bucket and derived in-flight cap verified. Schema 0014.
- Remaining — None.

## RL-08-01 • Build isolated coordinator, run manifests, typed controls and teardown

- Dependencies — RL-07-03
- Acceptance — Disabled by default, invalid targets and unrelated process controls denied
- Status — VERIFIED
- Paths — src/lab/ tests/lab/test_scope.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-08-01`
- Result and evidence — 2026-12-21T15:51:22+00:00. Three lab control/scope tests passed, manifest checksum and bounded journal verified, actual owned child teardown. Dedicated lab profile at 0015.
- Remaining — None.

## RL-08-02 • Implement commit-aware proxy and seeded status schedules

- Dependencies — RL-08-01
- Acceptance — Receipt confirmed upstream before downstream loss, 429 and timeout triggers recorded
- Status — VERIFIED
- Paths — src/lab/proxy.py tests/lab/test_proxy.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-08-02`
- Result and evidence — 2026-12-21T15:54:31+00:00. Three actual commit-aware proxy and status schedule tests passed. Independent receipt observed before one downstream close, and re-sign returns same receipt. No orphan children.
- Remaining — None.

## RL-08-03 • Automate full fault matrix including restart and compound races

- Dependencies — RL-08-02
- Acceptance — Every section 6 scenario produces observed evidence and leaves no orphan process
- Status — VERIFIED
- Paths — tests/lab/scenarios/ docs/demonstrations/matrix.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-08-03`
- Result and evidence — 2026-12-21T18:32:20+00:00. 19 real controlled scenarios reconciled and complete matrix verified; 8 focused tests passed plus one failure-report/teardown regression. No orphan children; demo/test/queue/lab head 0015.
- Remaining — None.

## RL-09-01 • Implement structured redacted trace events and worker health

- Dependencies — RL-08-03
- Acceptance — Follow one retry across process boundaries without raw data and detect stale boot ID
- Status — VERIFIED
- Paths — src/relayledger/telemetry/ tests/telemetry/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-09-01`
- Result and evidence — 2026-12-21T18:36:16+00:00. 3 real telemetry checks passed: redacted logs, boot heartbeat/stale scope, cross-process retry trace and receipt. Raw run ACL restricted, schema 0016.
- Remaining — None.

## RL-09-02 • Build scoped aggregates, search, stable cursors and freshness

- Dependencies — RL-09-01
- Acceptance — Independent fixture totals match, repeated pages stable with active inserts
- Status — VERIFIED
- Paths — src/relayledger/analytics/ tests/analytics/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-09-02`
- Result and evidence — 2026-12-21T18:42:26+00:00. 12 analytics and isolation tests passed. Independent live totals, actual minute samples, active-insert cursors, receipt attempts/timeline and platform worker scope verified. Schema 0017.
- Remaining — None.

## RL-09-03 • Ship resource monitoring and incident runbooks

- Dependencies — RL-09-02
- Acceptance — Measured worker outage and DB readiness match documented triage steps
- Status — VERIFIED
- Paths — tools/monitor/ docs/development/runbooks/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-09-03`
- Result and evidence — 2026-12-21T18:46:46+00:00. 7 monitor/health/outage tests passed, actual stale after 13.11s with DB ready. Two owned lab teardown regressions passed; Windows launcher identity fix. No managed children remain.
- Remaining — None.

## RL-10-01 • Build original logo, tokens, navigation, auth shell and typed client

- Dependencies — RL-09-03
- Acceptance — Keyboard theme switch, login expiry, landing and safe docs navigation tested
- Status — VERIFIED
- Paths — web/src/design/ web/src/api/ web/src/routes/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-10-01`
- Result and evidence — 2026-12-21T19:00:12+00:00. Actual responsive original shell and typed client built; fresh npm ci, build and Chromium 2 tests passed. Landing screenshot visually reviewed. TypeScript 5.9 pin resolved generator peer.
- Remaining — None.

## RL-10-02 • Implement overview, explorer, details and attempts

- Dependencies — RL-10-01
- Acceptance — Live updates preserve filters and expanded trace matches DB history
- Status — VERIFIED
- Paths — web/src/features/events/ web/tests/events/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-10-02`
- Result and evidence — 2026-12-21T19:10:51+00:00. 12 scoped DB tests and real Chromium explorer passed; production build, lint, format, mypy and Ruff pass; reviewed both actual captures.
- Remaining — None.

## RL-10-03 • Implement workers, queues and dead-letter workflows

- Dependencies — RL-10-02
- Acceptance — Stale heartbeat, delayed job drilldown and double-click replay verified
- Status — VERIFIED
- Paths — web/src/features/operations/ web/tests/operations/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-10-03`
- Result and evidence — 2026-12-21T19:19:26+00:00. Registry passed: 4 DB tests and real Chromium operations journey; production build and format/lint passed. Actual single replay and audit verified.
- Remaining — None.

## RL-10-04 • Implement tenant, audit, API and settings journeys

- Dependencies — RL-10-03
- Acceptance — Forbidden direct links and invalid changes rejected, valid changes persist
- Status — VERIFIED
- Paths — web/src/features/admin/ web/tests/admin/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-10-04`
- Result and evidence — 2026-12-21T19:26:55+00:00. Registry passed: 14 real DB security tests, 3 actual Chromium journeys, production build and static checks. Tenant, membership, key rotation, audit/filter/export and direct denial proven.
- Remaining — None.

## RL-10-05 • Review shared states and responsive design

- Dependencies — RL-10-04
- Acceptance — Non-lab routes reviewed at three widths, both themes and keyboard with defects recorded
- Status — VERIFIED
- Paths — web/tests/accessibility/ docs/development/ui-review.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-10-05`
- Result and evidence — 2026-12-21T19:39:01+00:00. All 78 browser configurations clean for axe and document overflow; manual captures inspected, both-theme keyboard pass; stale/expiry and explorer tests 2 pass; split production build, lint and format pass.
- Remaining — None.

## RL-11-01 • Connect lab page and one-click flagship run to real barriers

- Dependencies — RL-10-05
- Acceptance — Eleven observed facts, stable receipt and single reservation on clean run
- Status — VERIFIED
- Paths — web/src/features/lab/ tests/e2e/demo.spec.ts
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-11-01`
- Result and evidence — 2026-12-22T07:03:43+00:00. Real Chromium live lab run displayed 11 causal facts; independent report/DB confirms 2 claims 1 reservation stable receipt, cross-owner and disabled profile denied; static checks and scope tests pass.
- Remaining — None.

## RL-11-02 • Implement replay controls, reset and sanitized exports

- Dependencies — RL-11-01
- Acceptance — Pause and resume preserve ordering, owned reset safe, offline replay makes no backend calls
- Status — VERIFIED
- Paths — web/src/features/replay/ tools/export/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-11-02`
- Result and evidence — 2026-12-22T07:11:37+00:00. Offline playback, tamper rejection and zero API calls passed; actual confirmed reset created a unique run preserving prior JSON/Markdown, both runs independently reconciled. Static checks pass.
- Remaining — None.

## RL-11-03 • Rehearse short and long scripts and alternate failures

- Dependencies — RL-11-02
- Acceptance — Four timed walkthroughs include fallback and verified receiver evidence
- Status — VERIFIED
- Paths — docs/demonstrations/ tests/e2e/scenarios.spec.ts
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-11-03`
- Result and evidence — 2026-12-22T07:16:44+00:00. Four timed action rehearsals passed; real lost ACK, replay race, lease expiry independently reconciled; all 19 prior controlled cases verify. Scripts contain recording fallback; paired result portions require Phase 12.
- Remaining — None.

## RL-12-01 • Implement bounded driver, manifest generator and isolated naive schema

- Dependencies — RL-11-03
- Acceptance — Exactly 10000 inputs and 9000 identities, identical paired schedules and no baseline route in normal profile
- Status — VERIFIED
- Paths — src/evaluation/ tests/evaluation/test_manifest.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-12-01`
- Result and evidence — 2026-12-22T07:31:20+00:00. Reference manifest exact 10000/9000 identities and matched hashes; baseline-only schema, 6 manifest/proxy checks, 4 regressions and two actual smoke pairs with 4 drops and baseline 94 vs candidate 90 effects. Instrumented final pair complete.
- Remaining — None.

## RL-12-02 • Implement metrics, reconciliation and output validators

- Dependencies — RL-12-01
- Acceptance — Hand-counted missing and extra effects, zero denominators and CSV JSON Markdown agreement pass
- Status — VERIFIED
- Paths — src/evaluation/reports/ tests/evaluation/test_metrics.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-12-02`
- Result and evidence — 2026-12-22T07:39:43+00:00. 5 deterministic metric/validation tests pass; actual instrumented smoke report regenerated and independently DB/raw/CSV/Markdown validated. Failed comparator visible and mismatched cohorts refused.
- Remaining — None.

## RL-12-03 • Build benchmark and comparison pages plus paired demo lanes

- Dependencies — RL-12-02
- Acceptance — Show provenance and real extra effect, prevent mismatched comparisons, export reports
- Status — VERIFIED
- Paths — web/src/features/benchmarks/ tests/e2e/comparison.spec.ts
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-12-03`
- Result and evidence — 2026-12-22T07:54:00+00:00. Actual browser-started smoke pair, sealed comparison, exports and mismatch denial passed. Independent report validation, normal disabled API/browser, lock and offline paired replay passed.
- Remaining — None.

## RL-12-04 • Execute smoke and repeated reference runs

- Dependencies — RL-12-03
- Acceptance — Record at least three complete pairs with actual fault counts, variability and independent outcome audits
- Status — VERIFIED
- Paths — docs/benchmarks/ .project/BENCHMARK_STATUS.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-12-04`
- Result and evidence — 2026-12-22T15:06:13+00:00. Three complete matched reference pairs independently verified, 27000 identities per variant, baseline 1324 extra effects, candidate zero; zero missing. Measured P95 deterioration flagged for Phase 13.
- Remaining — None.

## RL-13-01 • Run exhaustive real-DB races, security, recovery and migration regression

- Dependencies — RL-12-04
- Acceptance — Matrix complete, no skipped critical checks and all critical findings resolved
- Status — VERIFIED
- Paths — tests/system/ docs/security/review.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-13-01`
- Result and evidence — 2026-12-22T15:09:33+00:00. 126 backend tests passed; 19 lab reports independently verified; Ruff/mypy pass. Security, race, migration and recovery mapping recorded.
- Remaining — None.

## RL-13-02 • Review all 16 pages, browser contracts and accessibility

- Dependencies — RL-13-01
- Acceptance — Screens reviewed and all actions, errors, focus, dark theme and small widths work
- Status — VERIFIED
- Paths — tests/e2e/ docs/development/ui-review.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-13-02`
- Result and evidence — 2026-12-22T15:21:31+00:00. 8 normal, 4 lab and 1 offline replay contracts passed across focused runs. 114 configurations passed; comparison keyboard scroll fixed and verified; 12 sheets inspected. Static checks pass.
- Remaining — None.

## RL-13-03 • Measure capacity, queue contention and fairness, profile bottlenecks

- Dependencies — RL-13-02
- Acceptance — Bounded stress ends safely, compare plans and explain measured limits or regressions
- Status — VERIFIED
- Paths — docs/benchmarks/analysis.md tests/load/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-13-03`
- Result and evidence — 2026-12-22T15:28:02+00:00. Two saturated fairness cases pass Jain 1.0 and no starvation; actual SQL plans documented. Two independently verified bounded stress pairs and scoped stress cancellation with retained disabled state. Reference performance threshold disposition recorded.
- Remaining — None.

## RL-13-04 • Apply justified fixes and rerun affected comparison and full suite

- Dependencies — RL-13-03
- Acceptance — Evidence matches release candidate behavior, no unsupported improvement claims
- Status — VERIFIED
- Paths — tests/regression/ docs/benchmarks/regression.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-13-04`
- Result and evidence — 2026-12-22T15:35:03+00:00. Full 128 backend pass, generated OpenAPI matches, 3 new web component tests pass and static checks pass. Corrected browser evidence applicable. No benchmark hot-path changes; reference and stress evidence retained with warnings.
- Remaining — None.

## RL-14-01 • Define minimal private workflows and local equivalent

- Dependencies — RL-13-04
- Acceptance — Pinned permissions and services, no paid runners, local pipeline passes, remote status separately verified
- Status — VERIFIED
- Paths — .github/workflows/ tools/rl.py
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-14-01`
- Result and evidence — 2026-12-22T15:49:55+00:00. Local pipeline checks all pass across initial and focused recoveries; GitHub recognizes dormant manual workflow, private with zero registered runners and zero runs. Remote dispatch remains unavailable under zero-cost constraints.
- Remaining — None.

## RL-14-02 • Build versioned distribution, health-gated switch and rollback

- Dependencies — RL-14-01
- Acceptance — Fail a smoke test deliberately and restore matching prior code and DB snapshot
- Status — VERIFIED
- Paths — tools/release/ docs/development/deployment.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-14-02`
- Result and evidence — 2026-12-22T16:05:31+00:00. Corrected versioned package a289ec6 retained after deliberately failed 41ac6e8; guarded transactional backup restore verified exact revision, counts and row digests. Packaged browser and owned stop pass; no managed processes remain.
- Remaining — None.

## RL-14-03 • Perform clean native installation and offline restart

- Dependencies — RL-14-02
- Acceptance — Fresh dependency install, seed, demo, stop, restore, relaunch without internet and no ignored prerequisites
- Status — VERIFIED
- Paths — docs/development/windows.md tests/install/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-14-03`
- Result and evidence — 2026-12-23T05:49:37+00:00. Clean checkout 856e5f5, fresh dependencies and eight profiles, actual packaged smoke and lost_ack, transactional restore exact rows, native and offline browser restart passed. Clean cluster stopped; original restored. Manifest integrity check passes.
- Remaining — None.

## RL-15-01 • Produce README, Mermaid diagrams, API usage and actual captures

- Dependencies — RL-14-03
- Acceptance — Links, commands, source numbers and redactions verified with 30-second reviewer test
- Status — VERIFIED
- Paths — README.md docs/api/ docs/architecture/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-15-01`
- Result and evidence — 2026-12-23T05:55:17+00:00. Reviewer README and original logo, three inspected actual synthetic captures, Mermaid flow/sequence/ER diagrams, signed API examples, current indexes. 54 links and capture hashes/source metrics verified; prior actual command evidence applied.
- Remaining — None.

## RL-15-02 • Finalize replay bundle and sanitized case study

- Dependencies — RL-15-01
- Acceptance — Static preview tested, limitations and verified evidence included without publication
- Status — VERIFIED
- Paths — docs/demonstrations/ docs/benchmarks/ CHANGELOG.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-15-02`
- Result and evidence — 2026-12-23T05:58:31+00:00. Standalone static replay bundle four local assets, verified ZIP and offline Chromium playback/tamper test passed, case study and private changelog finalized. 62 local links checked.
- Remaining — None.

## RL-15-03 • Audit Git history, metadata and private synchronization

- Dependencies — RL-15-02, RL-02-04
- Acceptance — No secrets or private notes in tracked history and remote status explicitly recorded
- Status — VERIFIED
- Paths — SECURITY.md .project/KNOWN_ISSUES.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-15-03`
- Result and evidence — 2026-12-23T06:01:11+00:00. Reachable history audited: 280 paths, 859 blobs, 312 actual credential values, no matches. Author metadata limitation recorded. CaptJhPrice/RelayLedger PRIVATE, no runs and synchronized at 8fb24b7.
- Remaining — None.

## RL-16-01 • Freeze candidate and reverify on matching revision

- Dependencies — RL-15-02
- Acceptance — All applicable checks, comparison reports, manifest hashes and clean setup evidence current
- Status — VERIFIED
- Paths — .project/TEST_STATUS.md .project/BENCHMARK_STATUS.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-16-01`
- Result and evidence — 2026-12-23T06:16:46+00:00. Frozen fdffe5dc41c74d1bbd5f718306417a5bad4a4690, package 0.1.0-fdffe5dc41c7. Full RL-16-01 single invocation passed 128 backend, 3 component, 13 browser, 114 views, 19 matrix and 5 pair verifications. Additional frozen package browser and rollback check passed; no managed services remain.
- Remaining — None.

## RL-16-02 • Deliver exact owner walkthrough and resolve reported defects

- Dependencies — RL-16-01
- Acceptance — Owner has runbook, commands and expected results. Reopen affected gates for changes
- Status — VERIFIED
- Paths — docs/development/acceptance.md .project/USER_ACTIONS.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-16-02`
- Result and evidence — 2026-12-23T06:19:05+00:00. Exact Windows owner runbook and user action card delivered, with actual frozen candidate ID, package hash, expected observable results and defect/rejection protocol. RL-16-02 docs check passed.
- Remaining — None.

## RL-16-03 • Record explicit owner confirmation for tested revision

- Dependencies — RL-16-02, explicit owner confirmation
- Acceptance — Dated explicit confirmation captured without private transcript. No inference from silence
- Status — BLOCKED
- Paths — .project/CURRENT_STATE.md .project/USER_ACTIONS.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-16-03`
- Result and evidence — 2026-12-23T06:19:06+00:00. Automated verification and owner walkthrough complete. Explicit owner confirmation for frozen fdffe5dc41c74d1bbd5f718306417a5bad4a4690 has not been supplied. Phase 17 remains locked.
- Remaining — Owner must execute acceptance walkthrough and explicitly accept tested revision or report defects. No Phase 17 expansion until confirmation.

## RL-17-01 • Expand all conceptual chapters and factual implementation history

- Dependencies — RL-16-03
- Acceptance — All 23 chapters linked to real code, tests and actual commits
- Status — TODO
- Paths — docs/interview-preparation/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-17-01`
- Result and evidence — NOT_RUN. No commit yet.
- Remaining — Expand all conceptual chapters and factual implementation history. Verify acceptance and attach evidence.

## RL-17-02 • Audit every human-authored file and symbol explanation

- Dependencies — RL-17-01
- Acceptance — Inventory coverage checked against Git, generated artifacts classified, omissions resolved
- Status — TODO
- Paths — docs/interview-preparation/file-by-file/
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-17-02`
- Result and evidence — NOT_RUN. No commit yet.
- Remaining — Audit every human-authored file and symbol explanation. Verify acceptance and attach evidence.

## RL-17-03 • Write and review at least 150 detailed questions, answers and follow-ups

- Dependencies — RL-17-02
- Acceptance — Unique IDs, distinct concepts, traceable answers, limitations and AI involvement verified
- Status — TODO
- Paths — docs/interview-preparation/19-interview-questions.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-17-03`
- Result and evidence — NOT_RUN. No commit yet.
- Remaining — Write and review at least 150 detailed questions, answers and follow-ups. Verify acceptance and attach evidence.

## RL-17-04 • Finish scripts, STAR examples, resume versions and final gate review

- Dependencies — RL-17-03
- Acceptance — Evidence-only claims and private delivery verified, final status reflects all four gates
- Status — TODO
- Paths — docs/interview-preparation/20-resume-preparation.md .project/CURRENT_STATE.md
- Verification — `.\.venv\Scripts\python.exe tools/rl.py check RL-17-04`
- Result and evidence — NOT_RUN. No commit yet.
- Remaining — Finish scripts, STAR examples, resume versions and final gate review. Verify acceptance and attach evidence.
