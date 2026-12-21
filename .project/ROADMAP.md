# RelayLedger • execution roadmap

18 phases, 61 initial tasks. Budget about 339 focused hours before rework, downloads and owner wait time. Estimates are planning assumptions, not a promised completion schedule. The broad console, measurement and teaching requirements exceed a minimal backend prototype. Split tasks into smaller checkpointed children as needed. Sequence may change with a recorded dependency reason.

## Verification contract

PowerShell from repository root. Phase 0 and 1 checks require manual review in addition to file checks. In phase 2 implement the portable tools/rl.py entry point first. All later commands are interfaces to build, not existing software. Before verification map each task ID to real commands in a versioned check registry. Use pytest node IDs, live DB probes, CLI assertions, npm scripts, Playwright and manual artifacts where applicable. Run via .venv Python. Echo resolved commands and versions, nonzero on unknown ID, no collected required tests, missing prerequisite, skip, timeout, failure or unapproved missing witness. Never generate a pass by path existence alone. Return distinct blocked or waiting states for private Git, CI and owner checks. Outside the app registry use a private local check for phase 17. Never require private teaching notes for public CI.

The check command validates existing evidence first for expensive or human steps. It cannot grant acceptance, push, mutate valued databases or run a costly benchmark implicitly. Provide explicit commands for execution. Use docs/development/checks.md to map ID to exact invocation and evidence. Run a phase check over all its rows at closeout and record any blocked exceptions. Git commits reference stable task IDs. Store machine results under ignored runs/verification and sanitized summaries in .project/TEST_STATUS.md with code revision, UTC, command, exit, counts, artifact hash and manual evidence. A commit alone never proves correctness.

## Phase 0 • Inspect and initialize

Estimate 4 h. Entry dependency none. Objective and exit criteria follow. Each check also requires the named observation.

### RL-00-01 • Inventory Windows tools, ports, disk, Git ownership and runtime limits

- Requires none. Work in `.project/ENVIRONMENT.md`.
- Test and acceptance — Record versions or blockers with no secrets and select native or justified fallback.
- Verify with `Get-Command git, py, node, npm.cmd, psql, gh, codex.cmd -ErrorAction Continue`. Record the observed result and supporting artifact under this ID.

### RL-00-02 • Protect private paths and establish local Git baseline

- Requires RL-00-01. Work in `.gitignore`, `AGENTS.md`, `.env.example`.
- Test and acceptance — git check-ignore protects sample secrets and private notes but allows .env.example.
- Verify with `git check-ignore -v --no-index .env .private/probe docs/interview-preparation/probe.md`. Record the observed result and supporting artifact under this ID.

### RL-00-03 • Initialize ledger, readme, docs and recovery drill

- Requires RL-00-02. Work in `.project/`, `README.md`, `CHANGELOG.md`, `docs/`.
- Test and acceptance — All tracking paths exist and an interrupted dummy task resumes without losing edits.
- Verify with `Get-ChildItem -Force .project`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `chore(workspace): inspect and initialize (P00)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 1 • Design and freeze contracts

Estimate 10 h. Entry dependency RL-00-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-01-01 • Map user journeys, non-goals, threat boundaries and integration contracts

- Requires RL-00-03. Work in `docs/architecture/context.md`, `docs/security/threat-model.md`.
- Test and acceptance — Trace booking through separate commits and identify ambiguous outcome.
- Verify with `Get-Content docs/architecture/context.md`. Record the observed result and supporting artifact under this ID.

### RL-01-02 • Design relational keys, access policies, state machine and lock order

- Requires RL-01-01. Work in `docs/architecture/schema.md`, `docs/architecture/states.md`.
- Test and acceptance — Every transition has actor, predicate and rollback rule including stale replies.
- Verify with `Get-Content docs/architecture/schema.md`. Record the observed result and supporting artifact under this ID.

### RL-01-03 • Record ADRs, test IDs and API examples

- Requires RL-01-02. Work in `docs/architecture/decisions/`, `docs/api/contracts.md`.
- Test and acceptance — Show two-tenant examples and map every invariant to a planned test.
- Verify with `Get-ChildItem docs/architecture/decisions, docs/api`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `docs(design): design and freeze contracts (P01)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 2 • Toolchain and database foundation

Estimate 16 h. Entry dependency RL-01-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-02-01 • Pin Python and frontend tools and implement verification entry point

- Requires RL-01-03. Work in `pyproject.toml`, `requirements.lock`, `web/package-lock.json`, `tools/rl.py`.
- Test and acceptance — Fresh install, format, lint, type checks and unknown check fails closed.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-02-01`. Record the observed result and supporting artifact under this ID.

### RL-02-02 • Bootstrap roles and independent schemas with Alembic

- Requires RL-02-01. Work in `migrations/`, `tools/db/`, `tests/migrations/`.
- Test and acceptance — Fresh upgrade, previous revision and disposable rollback tested with permissions.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-02-02`. Record the observed result and supporting artifact under this ID.

### RL-02-03 • Set up FastAPI, typed settings, health, fixtures and local launchers

- Requires RL-02-02. Work in `src/relayledger/`, `tests/integration/`, `tools/`.
- Test and acceptance — Live and unavailable DB readiness differ correctly and test profiles reject unsafe DB names.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-02-03`. Record the observed result and supporting artifact under this ID.

### RL-02-04 • Configure private remote and community files

- Requires RL-02-03. Work in `.github/`, `CONTRIBUTING.md`, `SECURITY.md`.
- Test and acceptance — Confirm authenticated owner, PRIVATE visibility and safe first push or record remote blocker.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-02-04`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `chore(tooling): toolchain and database foundation (P02)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 3 • Webhook ingestion

Estimate 17 h. Entry dependency RL-02-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-03-01 • Implement signed byte contract, timestamp, nonce and payload bounds

- Requires RL-02-03. Work in `src/relayledger/signing.py`, `tests/unit/test_signing.py`.
- Test and acceptance — Known vectors, tamper, oversized chunked input, skew and reused nonce rejected as specified.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-03-01`. Record the observed result and supporting artifact under this ID.

### RL-03-02 • Implement event and job transaction with conflict semantics

- Requires RL-03-01. Work in `src/relayledger/ingestion/`, `tests/integration/test_ingest.py`.
- Test and acceptance — Parallel duplicate creates one event per scoped identity and no partial jobs after injected failure.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-03-02`. Record the observed result and supporting artifact under this ID.

### RL-03-03 • Build status, error mapping, correlation and sample producer

- Requires RL-03-02. Work in `src/relayledger/api/`, `tools/producer.py`, `tests/contract/`.
- Test and acceptance — Verify 202 only after commit, same identity retry 200, changed bytes 409 and OpenAPI examples.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-03-03`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `feat(ingestion): webhook ingestion (P03)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 4 • Transactional booking receiver

Estimate 12 h. Entry dependency RL-03-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-04-01 • Implement separate sink process, mapped signing key and receipt constraints

- Requires RL-03-03. Work in `src/receiver/`, `migrations/sink/`, `tests/receiver/`.
- Test and acceptance — Other tenant keys denied and sender credentials cannot read sink DB.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-04-01`. Record the observed result and supporting artifact under this ID.

### RL-04-02 • Store deterministic response and booking atomically

- Requires RL-04-01. Work in `src/receiver/booking.py`, `tests/receiver/test_atomic.py`.
- Test and acceptance — Concurrent redelivery returns same receipt and conflicting booking rolls back both inserts.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-04-02`. Record the observed result and supporting artifact under this ID.

### RL-04-03 • Prove lost result with manual resend before automation

- Requires RL-04-02. Work in `tests/receiver/test_lost_result.py`, `docs/architecture/receipt.md`.
- Test and acceptance — Discard first response, re-sign and verify one independent effect.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-04-03`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `feat(receiver): transactional booking receiver (P04)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 5 • Competing delivery workers

Estimate 16 h. Entry dependency RL-04-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-05-01 • Implement bounded due-job claim and attempt creation

- Requires RL-04-03. Work in `src/relayledger/queue/`, `tests/queue/test_claim.py`.
- Test and acceptance — Two connections skip held row and never concurrently own same generation.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-05-01`. Record the observed result and supporting artifact under this ID.

### RL-05-02 • Run pooled HTTPX dispatch with signed immutable payload and hard deadlines

- Requires RL-05-01. Work in `src/relayledger/worker/`, `tests/worker/test_dispatch.py`.
- Test and acceptance — Probe no open sender transaction during slow I/O and reject invalid response shape.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-05-02`. Record the observed result and supporting artifact under this ID.

### RL-05-03 • Finalize with fenced writes and coordinated shutdown

- Requires RL-05-02. Work in `src/relayledger/worker/finalize.py`, `tests/worker/test_fencing.py`.
- Test and acceptance — Expired owner updates zero rows even before reclaim and drain stops new claims.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-05-03`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `feat(worker): competing delivery workers (P05)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 6 • Recovery and retry policy

Estimate 20 h. Entry dependency RL-05-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-06-01 • Implement jitter, Retry-After, classification, backpressure and attempt budget

- Requires RL-05-03. Work in `src/relayledger/retry.py`, `tests/unit/test_retry.py`.
- Test and acceptance — Boundary clock, malformed header, overload and excessive delays follow recorded policy.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-06-01`. Record the observed result and supporting artifact under this ID.

### RL-06-02 • Run reclaim loop and crash barriers

- Requires RL-06-01. Work in `src/relayledger/reaper.py`, `tests/recovery/`.
- Test and acceptance — Crash around claim, dispatch and commit, race two reapers and reject stale completion.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-06-02`. Record the observed result and supporting artifact under this ID.

### RL-06-03 • Add DLQ and command-idempotent audited replay

- Requires RL-06-02. Work in `src/relayledger/replay.py`, `tests/recovery/test_replay.py`.
- Test and acceptance — Replay race creates one cycle and preserves old receipts and generation.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-06-03`. Record the observed result and supporting artifact under this ID.

### RL-06-04 • Run first full reliability gate

- Requires RL-06-03. Work in `tests/reliability/`, `docs/development/reliability.md`.
- Test and acceptance — All applicable lifecycle tests pass against real PostgreSQL with bounded waits.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-06-04`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `feat(recovery): recovery and retry policy (P06)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 7 • Tenant security and fairness

Estimate 22 h. Entry dependency RL-06-04. Objective and exit criteria follow. Each check also requires the named observation.

### RL-07-01 • Implement sessions, membership, keys, rotation and audit

- Requires RL-06-04. Work in `src/relayledger/auth/`, `tests/security/`.
- Test and acceptance — Logout, CSRF, revoked role, last admin and key overlap cases verified.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-07-01`. Record the observed result and supporting artifact under this ID.

### RL-07-02 • Enforce scoped SQL, RLS, fixed local destinations and safe rendering

- Requires RL-07-01. Work in `migrations/`, `src/relayledger/policies/`, `tests/security/test_isolation.py`.
- Test and acceptance — Connection reuse, hidden ID, export, redirect, proxy and cross-tenant negative cases pass.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-07-02`. Record the observed result and supporting artifact under this ID.

### RL-07-03 • Implement quota locks and fair turn scheduling after safety gate

- Requires RL-07-02. Work in `src/relayledger/scheduler.py`, `tests/tenancy/`.
- Test and acceptance — No lost permits after death, no silent drops under load and quiet tenant progresses.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-07-03`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `feat(tenancy): tenant security and fairness (P07)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 8 • Controlled fault laboratory

Estimate 18 h. Entry dependency RL-07-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-08-01 • Build isolated coordinator, run manifests, typed controls and teardown

- Requires RL-07-03. Work in `src/lab/`, `tests/lab/test_scope.py`.
- Test and acceptance — Disabled by default, invalid targets and unrelated process controls denied.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-08-01`. Record the observed result and supporting artifact under this ID.

### RL-08-02 • Implement commit-aware proxy and seeded status schedules

- Requires RL-08-01. Work in `src/lab/proxy.py`, `tests/lab/test_proxy.py`.
- Test and acceptance — Receipt confirmed upstream before downstream loss, 429 and timeout triggers recorded.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-08-02`. Record the observed result and supporting artifact under this ID.

### RL-08-03 • Automate full fault matrix including restart and compound races

- Requires RL-08-02. Work in `tests/lab/scenarios/`, `docs/demonstrations/matrix.md`.
- Test and acceptance — Every section 6 scenario produces observed evidence and leaves no orphan process.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-08-03`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `feat(lab): controlled fault laboratory (P08)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 9 • Observability and investigation

Estimate 14 h. Entry dependency RL-08-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-09-01 • Implement structured redacted trace events and worker health

- Requires RL-08-03. Work in `src/relayledger/telemetry/`, `tests/telemetry/`.
- Test and acceptance — Follow one retry across process boundaries without raw data and detect stale boot ID.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-09-01`. Record the observed result and supporting artifact under this ID.

### RL-09-02 • Build scoped aggregates, search, stable cursors and freshness

- Requires RL-09-01. Work in `src/relayledger/analytics/`, `tests/analytics/`.
- Test and acceptance — Independent fixture totals match, repeated pages stable with active inserts.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-09-02`. Record the observed result and supporting artifact under this ID.

### RL-09-03 • Ship resource monitoring and incident runbooks

- Requires RL-09-02. Work in `tools/monitor/`, `docs/development/runbooks/`.
- Test and acceptance — Measured worker outage and DB readiness match documented triage steps.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-09-03`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `feat(observability): observability and investigation (P09)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 10 • Frontend product and console

Estimate 40 h. Entry dependency RL-09-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-10-01 • Build original logo, tokens, navigation, auth shell and typed client

- Requires RL-09-03. Work in `web/src/design/`, `web/src/api/`, `web/src/routes/`.
- Test and acceptance — Keyboard theme switch, login expiry, landing and safe docs navigation tested.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-10-01`. Record the observed result and supporting artifact under this ID.

### RL-10-02 • Implement overview, explorer, details and attempts

- Requires RL-10-01. Work in `web/src/features/events/`, `web/tests/events/`.
- Test and acceptance — Live updates preserve filters and expanded trace matches DB history.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-10-02`. Record the observed result and supporting artifact under this ID.

### RL-10-03 • Implement workers, queues and dead-letter workflows

- Requires RL-10-02. Work in `web/src/features/operations/`, `web/tests/operations/`.
- Test and acceptance — Stale heartbeat, delayed job drilldown and double-click replay verified.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-10-03`. Record the observed result and supporting artifact under this ID.

### RL-10-04 • Implement tenant, audit, API and settings journeys

- Requires RL-10-03. Work in `web/src/features/admin/`, `web/tests/admin/`.
- Test and acceptance — Forbidden direct links and invalid changes rejected, valid changes persist.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-10-04`. Record the observed result and supporting artifact under this ID.

### RL-10-05 • Review shared states and responsive design

- Requires RL-10-04. Work in `web/tests/accessibility/`, `docs/development/ui-review.md`.
- Test and acceptance — Non-lab routes reviewed at three widths, both themes and keyboard with defects recorded.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-10-05`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `feat(console): frontend product and console (P10)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 11 • Interactive demo

Estimate 22 h. Entry dependency RL-10-05. Objective and exit criteria follow. Each check also requires the named observation.

### RL-11-01 • Connect lab page and one-click flagship run to real barriers

- Requires RL-10-05. Work in `web/src/features/lab/`, `tests/e2e/demo.spec.ts`.
- Test and acceptance — Eleven observed facts, stable receipt and single reservation on clean run.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-11-01`. Record the observed result and supporting artifact under this ID.

### RL-11-02 • Implement replay controls, reset and sanitized exports

- Requires RL-11-01. Work in `web/src/features/replay/`, `tools/export/`.
- Test and acceptance — Pause and resume preserve ordering, owned reset safe, offline replay makes no backend calls.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-11-02`. Record the observed result and supporting artifact under this ID.

### RL-11-03 • Rehearse short and long scripts and alternate failures

- Requires RL-11-02. Work in `docs/demonstrations/`, `tests/e2e/scenarios.spec.ts`.
- Test and acceptance — Four timed walkthroughs include fallback and verified receiver evidence.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-11-03`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `feat(demo): interactive demo (P11)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 12 • Evaluation and comparative evidence

Estimate 28 h. Entry dependency RL-11-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-12-01 • Implement bounded driver, manifest generator and isolated naive schema

- Requires RL-11-03. Work in `src/evaluation/`, `tests/evaluation/test_manifest.py`.
- Test and acceptance — Exactly 10000 inputs and 9000 identities, identical paired schedules and no baseline route in normal profile.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-12-01`. Record the observed result and supporting artifact under this ID.

### RL-12-02 • Implement metrics, reconciliation and output validators

- Requires RL-12-01. Work in `src/evaluation/reports/`, `tests/evaluation/test_metrics.py`.
- Test and acceptance — Hand-counted missing and extra effects, zero denominators and CSV JSON Markdown agreement pass.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-12-02`. Record the observed result and supporting artifact under this ID.

### RL-12-03 • Build benchmark and comparison pages plus paired demo lanes

- Requires RL-12-02. Work in `web/src/features/benchmarks/`, `tests/e2e/comparison.spec.ts`.
- Test and acceptance — Show provenance and real extra effect, prevent mismatched comparisons, export reports.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-12-03`. Record the observed result and supporting artifact under this ID.

### RL-12-04 • Execute smoke and repeated reference runs

- Requires RL-12-03. Work in `docs/benchmarks/`, `.project/BENCHMARK_STATUS.md`.
- Test and acceptance — Record at least three complete pairs with actual fault counts, variability and independent outcome audits.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-12-04`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `feat(benchmarks): evaluation and comparative evidence (P12)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 13 • System verification and optimization

Estimate 24 h. Entry dependency RL-12-04. Objective and exit criteria follow. Each check also requires the named observation.

### RL-13-01 • Run exhaustive real-DB races, security, recovery and migration regression

- Requires RL-12-04. Work in `tests/system/`, `docs/security/review.md`.
- Test and acceptance — Matrix complete, no skipped critical checks and all critical findings resolved.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-13-01`. Record the observed result and supporting artifact under this ID.

### RL-13-02 • Review all 16 pages, browser contracts and accessibility

- Requires RL-13-01. Work in `tests/e2e/`, `docs/development/ui-review.md`.
- Test and acceptance — Screens reviewed and all actions, errors, focus, dark theme and small widths work.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-13-02`. Record the observed result and supporting artifact under this ID.

### RL-13-03 • Measure capacity, queue contention and fairness, profile bottlenecks

- Requires RL-13-02. Work in `docs/benchmarks/analysis.md`, `tests/load/`.
- Test and acceptance — Bounded stress ends safely, compare plans and explain measured limits or regressions.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-13-03`. Record the observed result and supporting artifact under this ID.

### RL-13-04 • Apply justified fixes and rerun affected comparison and full suite

- Requires RL-13-03. Work in `tests/regression/`, `docs/benchmarks/regression.md`.
- Test and acceptance — Evidence matches release candidate behavior, no unsupported improvement claims.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-13-04`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `test(system): system verification and optimization (P13)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 14 • CI and release rehearsal

Estimate 16 h. Entry dependency RL-13-04. Objective and exit criteria follow. Each check also requires the named observation.

### RL-14-01 • Define minimal private workflows and local equivalent

- Requires RL-13-04. Work in `.github/workflows/`, `tools/rl.py`.
- Test and acceptance — Pinned permissions and services, no paid runners, local pipeline passes, remote status separately verified.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-14-01`. Record the observed result and supporting artifact under this ID.

### RL-14-02 • Build versioned distribution, health-gated switch and rollback

- Requires RL-14-01. Work in `tools/release/`, `docs/development/deployment.md`.
- Test and acceptance — Fail a smoke test deliberately and restore matching prior code and DB snapshot.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-14-02`. Record the observed result and supporting artifact under this ID.

### RL-14-03 • Perform clean native installation and offline restart

- Requires RL-14-02. Work in `docs/development/windows.md`, `tests/install/`.
- Test and acceptance — Fresh dependency install, seed, demo, stop, restore, relaunch without internet and no ignored prerequisites.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-14-03`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `ci(release): ci and release rehearsal (P14)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 15 • Portfolio and documentation

Estimate 12 h. Entry dependency RL-14-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-15-01 • Produce README, Mermaid diagrams, API usage and actual captures

- Requires RL-14-03. Work in `README.md`, `docs/api/`, `docs/architecture/`.
- Test and acceptance — Links, commands, source numbers and redactions verified with 30-second reviewer test.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-15-01`. Record the observed result and supporting artifact under this ID.

### RL-15-02 • Finalize replay bundle and sanitized case study

- Requires RL-15-01. Work in `docs/demonstrations/`, `docs/benchmarks/`, `CHANGELOG.md`.
- Test and acceptance — Static preview tested, limitations and verified evidence included without publication.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-15-02`. Record the observed result and supporting artifact under this ID.

### RL-15-03 • Audit Git history, metadata and private synchronization

- Requires RL-15-02, RL-02-04. Work in `SECURITY.md`, `.project/KNOWN_ISSUES.md`.
- Test and acceptance — No secrets or private notes in tracked history and remote status explicitly recorded.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-15-03`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `docs(portfolio): portfolio and documentation (P15)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 16 • Final QA and owner verification

Estimate 10 h. Entry dependency RL-15-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-16-01 • Freeze candidate and reverify on matching revision

- Requires RL-15-02. Work in `.project/TEST_STATUS.md`, `.project/BENCHMARK_STATUS.md`.
- Test and acceptance — All applicable checks, comparison reports, manifest hashes and clean setup evidence current.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-16-01`. Record the observed result and supporting artifact under this ID.

### RL-16-02 • Deliver exact owner walkthrough and resolve reported defects

- Requires RL-16-01. Work in `docs/development/acceptance.md`, `.project/USER_ACTIONS.md`.
- Test and acceptance — Owner has runbook, commands and expected results. Reopen affected gates for changes.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-16-02`. Record the observed result and supporting artifact under this ID.

### RL-16-03 • Record explicit owner confirmation for tested revision

- Requires RL-16-02, explicit owner confirmation. Work in `.project/CURRENT_STATE.md`, `.project/USER_ACTIONS.md`.
- Test and acceptance — Dated explicit confirmation captured without private transcript. No inference from silence.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-16-03`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `test(acceptance): final qa and owner verification (P16)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.

## Phase 17 • Final interview preparation

Estimate 38 h. Entry dependency RL-16-03. Objective and exit criteria follow. Each check also requires the named observation.

### RL-17-01 • Expand all conceptual chapters and factual implementation history

- Requires RL-16-03. Work in `docs/interview-preparation/`.
- Test and acceptance — All 23 chapters linked to real code, tests and actual commits.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-17-01`. Record the observed result and supporting artifact under this ID.

### RL-17-02 • Audit every human-authored file and symbol explanation

- Requires RL-17-01. Work in `docs/interview-preparation/file-by-file/`.
- Test and acceptance — Inventory coverage checked against Git, generated artifacts classified, omissions resolved.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-17-02`. Record the observed result and supporting artifact under this ID.

### RL-17-03 • Write and review at least 150 detailed questions, answers and follow-ups

- Requires RL-17-02. Work in `docs/interview-preparation/19-interview-questions.md`.
- Test and acceptance — Unique IDs, distinct concepts, traceable answers, limitations and AI involvement verified.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-17-03`. Record the observed result and supporting artifact under this ID.

### RL-17-04 • Finish scripts, STAR examples, resume versions and final gate review

- Requires RL-17-03. Work in `docs/interview-preparation/20-resume-preparation.md`, `.project/CURRENT_STATE.md`.
- Test and acceptance — Evidence-only claims and private delivery verified, final status reflects all four gates.
- Verify with `.\.venv\Scripts\python.exe tools/rl.py check RL-17-04`. Record the observed result and supporting artifact under this ID.

**Checkpoint** — `docs(interview): final interview preparation (P17)`. Record task evidence, outstanding exceptions and last verified SHA before advancing.
