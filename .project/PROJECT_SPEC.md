# RelayLedger • engineering specification 1.0

## 1. Outcome and boundaries

Build a locally deployable webhook platform and companion synthetic booking receiver. A webhook is an HTTP message announcing a business event. A producer can lose a reply even after the receiver has acted. Demonstrate this ambiguity in a real, repeatable experiment, then reconcile the sender's view with the receiver's independent database. Target backend, platform, SRE and distributed systems interviews. Support one developer on Windows 11 Home Single Language build 26300, HP Pavilion Gaming 15-ec0xxx, Ryzen 5 3550H (4 cores, 8 threads), 16 GB RAM and GTX 1650 with 4 GB VRAM. Use no GPU. Budget ₹0 including deployments. No chargeable API, hosted runtime, credit, card or subscription dependence. Initial downloads are allowed. Demonstrate core operation with internet disconnected.

**Reliability contract.** For valid committed events, retain durable work until acknowledged or explicitly quarantined. With durable PostgreSQL commits, a live reclaimer, eventual capacity, reachable cooperative destination before retry exhaustion and retained keys, pursue at-least-once delivery. Attempts may be repeated or never reach the peer under persistent failure. A bounded retry budget cannot ensure unconditional eventual receipt. A 202 promises durable acceptance only. A 2xx from the controlled sink means committed processing only when the receipt contract is met. Quarantine, timeouts and even a crash before logging an attempt can leave the actual effect uncertain. Distinguish sender status, transport observations and receiver facts everywhere.

**Effect boundary.** One receiver transaction per tenant, logical consumer, producer and immutable event identity creates a receipt and a business row or returns a previous receipt. A separate unique business key guards against different events referring to the same booking. This covers the receiver database while keys survive. It cannot atomically cover payment networks, email, a restored database missing receipts, or a third party ignoring identities. Downstream side effects require their own transactional outbox and downstream cooperation. Fencing protects sender updates and cannot unsend packets. Do not call this universal exactly-once. Single-host tests do not establish multi-host availability, geo-replication, catastrophic loss recovery or production capacity.

## 2. Architecture decisions

Start as a modular monolith plus independently started workers and one synthetic HTTP receiver. A role is a runtime boundary, not a mandate for a separately deployed microservice. Use one database server with logically independent sender and receiver schemas and different restricted credentials. No cross-schema foreign keys or shared commit between them. Use separate disposable databases or isolated schemas and roles for test, demo, baseline and candidate. Production-oriented means explicit invariants, monitoring, runbooks and evidence within this operating envelope.

```mermaid
flowchart TD
    P["Signed synthetic producer"] --> A["FastAPI ingestion and console API"]
    U["React console"] --> A
    A --> S[("Sender database")]
    S --> W["Competing worker processes"]
    W -->|"Signed HTTP outside transaction"| X["Optional local fault proxy"]
    X --> R["Booking receiver"]
    W -->|"Normal path"| R
    R --> B[("Receipts and reservations")]
    S --> O["Read-only evidence collector"]
    B --> O
    O --> E["Run reports and static replay"]
    E --> U
```

| Decision | Need and reason | Alternative and cost | Hardware and scaling boundary |
|---|---|---|---|
| Python 3.13 target, FastAPI, Pydantic | One typed request contract and generated OpenAPI | Django offers built-in admin but needs more unrelated wiring here | Async I/O on a small process. Profile CPU before adding replicas |
| SQLAlchemy 2 async, psycopg 3, Alembic | Explicit transaction lifetime and reviewable migrations | Raw driver gives control and requires more mapping. Use parameterized SQL for claims | One session per operation, small bounded pools. Never share an AsyncSession across concurrent jobs |
| PostgreSQL 17 or 18 supported patch | Atomic event and jobs, partial indexes and competing claims | SQLite cannot validate this locking design. Separate broker adds dual-write complexity | Single instance, inspect churn and vacuum. Consider partitioning then broker/outbox only after measured pressure |
| HTTPX async reusable client | Timeouts, pooling and bounded delivery | Synchronous client requires more threads | Per-process connection limits, no hidden retries. Tune against observed queue delay |
| React strict TypeScript Vite Tailwind | Dense accessible operator workflows with typed API | Server templates lighten builds but complicate synchronized playback | Static build served by API. One Vite process only in development |
| Recharts plus text/table equivalents | Interactive time series without a second monitoring stack | Hand-authored SVG for sparse timelines | Downsample displayed points, retain raw samples for analysis |
| Structured JSON, correlation spans, SQL counters and psutil | Investigate one event and profile the whole run | Collector and Grafana add permanent services | Rotate local files, low-cardinality metrics. Optional OTLP adapter after measuring overhead |
| Pytest, HTTPX, Vitest, Testing Library, Playwright, axe | Exercise real races, contracts and keyboard journeys | Mocks alone miss PostgreSQL and browser behavior | One browser worker and bounded fixtures. Separate test jobs later |
| Custom Python load driver | Precomputed fault schedule and independent business reconciliation | k6 or Locust useful for separate saturation tests | Measure load generator separately, bounded queues and streaming output |
| Native PowerShell plus portable Python tooling | One simple host and reproducible commands | WSL2 when a verified incompatibility arises, optional Compose for parity | No required VM. Start with 2 workers × 2 in flight, small pools, target under 6 GB aggregate workload, stop on sustained memory pressure |
| Local versioned releases and optional Actions | Rehearse installation and rollback with no bill | Managed cloud has operating costs | Standard Linux checks only when quotas safe. No hosted runtime required |

Pin compatible tested patches and dependency trees. Record actual choices, evidence and alternatives in a numbered ADR before changing any boundary. Track model or cloud integrations as outside scope. Prefer a full native setup over mixing Windows paths with WSL virtual environments. Default loopback ports API 8000, sink 8001, fault proxy 8002, Vite 5173 and PostgreSQL 5432. Make them configurable and check conflicts. No public listener by default.

## 3. Data model and database protocol

All operational instants use PostgreSQL timestamptz in UTC, API ISO 8601 with Z. Use database time for persisted scheduling and monotonic clocks for local durations. Keep Windows clock synchronized. IDs are server UUIDs unless explicitly external. Nonoptional fields NOT NULL, positive bounded counters, restrictive deletes, enumerated state CHECK constraints, validated foreign keys. Use composite UNIQUE (tenant_id,id) for every tenant-owned parent and composite foreign keys in children. Scope even UUID lookups. Clients cannot choose authoritative tenant, attempt count, worker identity or state.

| Relation | Required columns and invariants |
|---|---|
| tenants, principals, memberships | tenant id, unique slug, state, limits, created_at. Principal id, normalized unique login, password hash, state. Membership unique tenant and principal, role viewer/operator/admin, platform privileges separate |
| sessions, credentials | Hashed opaque session token, principal, expires_at, revocation, CSRF binding. Credential id, tenant, producer identity, direction, key version, secret reference, validity window and revoked_at. No cleartext signing secrets in tables |
| signed_requests | Unique credential version plus nonce, timestamp, digest and expiry. Separate store per verifying service. Retain through full validity including positive clock skew and cleanup margin |
| destinations, subscriptions | Immutable versioned destination alias, fixed local endpoint mapping, logical consumer, signing key reference, enabled flag, event type, tenant and version. Unique active mapping per tenant, producer, type and logical consumer. Snapshot on acceptance |
| events | id, tenant_id, producer_id, external_event_id, type, schema_version, raw_body bytea, sha256, sanitized summary, accepted_at marker, correlation_id. Unique tenant, producer and external ID. Immutable bytes under bounded retention |
| jobs | id, tenant_id, event_id, consumer_id, destination_version, state, available_at, lease_until, lease_owner, generation bigint, cycle, cycle_attempts, total_attempts, retry_policy_version, created_at, completed_at, last_error_code, receipt_id, row_version. Unique tenant, event and consumer. Only leased rows can have owner and expiry |
| attempts | id, tenant_id, job_id, generation, cycle, ordinal, worker_id, started_at, dispatch marker, finished_at, class, bounded status, elapsed_ms, trace_id, retry_due, outcome. Unique tenant, job and generation. Missing end is observable. Late evidence append-only |
| transitions, audit | Ordered identity, scoped target and actor, action, from/to, reason code, redacted detail, request/run ID, recorded_at. Record in mutation transaction. No update/delete grant to app. Enforce unique replay command ID and body digest per tenant |
| workers, scheduler, limits | Per-process boot ID, heartbeat, capabilities and drain flag. Per-tenant scheduler cursor, claim budget, in-flight limit, refill timestamp and quota bucket. Separate anonymous ingress abuse limits |
| samples, runs | Timestamped bounded queue and health aggregates. Mode, seed, manifest hash, status, revision, immutable output reference and checksums. Sparse IDs in logs, never metric dimensions |
| sink.receipts | receipt_id, tenant, consumer, producer, external ID, digest, booking ID, response bytes, created marker. Unique tenant, consumer, producer and external ID. No sender FK |
| sink.reservations | Reservation id, scoped booking reference, receipt FK, synthetic dates and status. Unique tenant, consumer and booking_ref under stated business policy. One reservation per receipt. Baseline fixture has separate relaxed tables only |
| lab.control, lab.observations | Owner, isolated run namespace, allowed scenario, seed, step cursor, timeout, control version and bounded immutable journal. No access from ordinary tenant credentials |

Index ready jobs on (available_at,id) and (tenant_id,available_at,id) for ready states, expired leases on (lease_until,id) where leased, history on (tenant_id,accepted_at DESC,id DESC), attempts on scoped job and generation, audit on scoped time and ID. Add indexes to referencing columns as needed. Do not place now() in a partial index predicate. Capture query plans on representative disposable data. Compare write amplification, bloat and p95 before adding indexes. Limit JSON fields to flexible metadata.

Use READ COMMITTED with constraints and explicit row locks. For an insert losing a unique race, use INSERT ... ON CONFLICT DO NOTHING RETURNING followed by a new SELECT under a fresh statement snapshot or retry the short transaction. Never assume a same-statement fallback SELECT sees a concurrent winner. Order locks consistently and retry whole transient DB-only transactions on serialization errors or deadlocks with a small bounded budget. Use lock/statement timeouts. No remote operation inside a retryable DB closure. On ambiguous COMMIT inspect durable state by identity before retrying. Keep durable commit settings enabled.

Enable PostgreSQL row-level security for tenant tables with transaction-local tenant context and default-deny policies for normal roles. Use non-owner runtime identities without BYPASSRLS, apply FORCE where appropriate. Test connection reuse, absent context, read/write checks and privileged pathways. Limit cross-tenant worker operations to explicit queue functions or a dedicated restricted worker role. If using privileged functions, pin a safe search_path, qualify objects, revoke PUBLIC execution and audit grants. Separate migration owner, API, worker, sink and read-only evaluator. Document trust in the API to establish context. Database policy complements authorization. Test migration upgrade from empty, previous snapshot upgrade, rollback on expendable data and forward repair. Never auto-migrate a valued database during startup.

Default exercise retention keeps identities and receipts for lifetime of a namespace. Bound payload and audit growth with visible quotas and operator reports. Purge only finished disposable runs after scope and ownership checks. For a future TTL require receipt/tombstone survival beyond every permitted retry, replay and backup-restoration horizon or close replay first. Document how point-in-time restore can invalidate the guarantee.
## 4. Wire contracts and trust

Version application routes under /api/v1. JSON UTF-8, no implicit redirects, stable error codes, OpenAPI schemas with examples. Correlate requests with minted request_id, event and run links, propagate trace context after validation. Sanitize incoming IDs. Error object contains code, safe message, request_id, retryable and optional field errors. No stack traces, secret values or cross-tenant existence hints. Return 400 malformed, 401 invalid authentication or replayed nonce, 403 insufficient role, 404 hidden resource, 409 conflicting identity or state, 413 too large, 415 unsupported media, 422 semantic validation, 429 capacity with Retry-After and 503 dependency unavailable. Unknown commit status returns retryable uncertainty, never inferred success.

### Signed event exchange

Illustrative request body, exact bytes matter.

```json
{"event_id":"evt_demo_0001","type":"booking.created","schema_version":1,"occurred_at":"2026-12-21T08:00:00Z","data":{"booking_ref":"B-0001","check_in":"2027-02-01","check_out":"2027-02-03","guest_ref":"fictional-42"}}
```

Require Content-Type application/json, no content encoding, max 64 KiB counted on stream including chunked bodies. Reject duplicate JSON keys, nonfinite numbers, unexpected fields and invalid Unicode. Constrain IDs to short ASCII identifiers without separators or control characters, valid UTC instants, strict calendar dates and check_out after check_in. Use synthetic references only. Do not use occurred_at as signature freshness. Identical means exact same body bytes under same logical identity. A whitespace change conflicts by design. Provide a deterministic serializer in the sample producer retaining original bytes across retries. Do not trust a client hash.

- POST /api/v1/events uses X-RL-Key-Id, X-RL-Timestamp (decimal Unix seconds), X-RL-Nonce (128 random bits encoded as 32 lowercase hex), X-RL-Signature (v1= followed by lowercase hex). Disallow duplicate signing headers, query strings and ambiguous paths. Use established HMAC-SHA256 library, high-entropy per-direction secrets, constant-time verification, no custom primitives. Signing input is UTF-8 fields joined by one LF without a trailing LF in this order: version v1, purpose ingest, uppercase method POST, exact path /api/v1/events, key ID, timestamp, nonce, lowercase SHA-256 hex of untouched body. Include fixed test vectors generated independently with dummy credentials. Document encodings and negative tests.
- For POST /internal/v1/bookings on the separate receiver use purpose deliver, the actual path and separate delivery credential. Bind tenant, logical producer and consumer via its trusted key mapping. If carrying routing metadata outside that mapping include it in a versioned signed input. Never trust arbitrary tenant headers. Send original bytes. Retain delivery identity across key rotation. Use a fresh nonce and signature per transport attempt. Exclude unrelated unsigned headers from decisions.
- Check key status and timestamp within ±300 seconds using trusted local time. After signature verification atomically reserve nonce with a unique constraint in the relevant service transaction. Keep until signed timestamp plus 300 seconds plus margin, even for a timestamp in the future. Test identical signed request rejection, race, skew edges and replay after rotation. Valid producer retries sign the same body with a new nonce. Transport replay rejection and business deduplication solve different problems.
- Local secret references resolve in explicitly provisioned runtime-only restricted storage. Do not hash away a verification secret needed for HMAC. Use separate signing material for inbound and outbound, grace overlap and audited revoke/rotate. Provision trusted key mapping before enabling subscriptions. Show a new producer secret once over the authenticated local provisioning channel, never in history or browser storage. No secrets sent to static assets. Use TLS for any future remote access, beyond current loopback deployment.

### Ingestion transaction

Apply bounded anonymous limits before expensive checks. Resolve key and tenant, verify body then validate fields. Within a short transaction reserve nonce and lock relevant quota/routing state. Recheck credential and tenant status. Find or insert immutable event. Equal existing digest returns original reference even if routing has changed. Different digest returns 409 without modifying original jobs. On a new event snapshot at least one authorized active subscription and insert one job per logical destination plus acceptance journal. No active route means reject and roll back. On storage saturation reject new work with 429 or 503. Never silently drop accepted work. Keep duplicate lookup possible when backlog is full within request limits. Commit before response. Disconnect after commit remains recoverable by resubmission. Test fault injection between event and job insert and before response write.

New 202 body contains event_ref, event_id, duplicate false, accepted_at, jobs_created, status_url and request_id. Identical re-sign returns 200, same event_ref, duplicate true and zero new jobs. Do not mark duplicate responses as fresh work. A producer key may access its own signed status via a separately documented signed GET purpose status with empty-body digest and exact path. Console sessions have scoped read APIs. Provide OpenAPI request examples and locally runnable signed client examples.

### Receiver transaction

Authenticate separately. In a single transaction reserve nonce, attempt receipt insert for stable identity and digest, insert booking with distinct business uniqueness, persist deterministic response, then commit. Concurrent losers wait on uniqueness and read committed receipt using a new statement. Equal digest returns identical stored status 200 and body including receipt_id, event_id, booking_ref, payload_sha256 and reservation_id. Never leak other tenant state. Different digest or reused booking_ref under a different event returns 409, with no partial receipt. Test intentional business validation failure. A lost result is recovered by another signed delivery. Derive replay information from the receiver journal, without changing stored body. Validate successful receipts at sender against expected identity, digest and schema. Malformed success is an uncertain outcome. Only controlled local peers use HTTP.

### Console endpoint inventory

All paths below relative to /api/v1 unless absolute path is stated. Publish schemas, request examples, permissions and typed errors for each. Use opaque keyset cursors with a stable (timestamp,id) order, max page 100, default 25, bounded date ranges, allowlisted sort/filter fields and server-side tenant filters. Never turn an arbitrary URL into a fetch target.

| Route group | Input, result and access |
|---|---|
| POST /auth/login, POST /auth/logout, GET /me | Local login issues rotated opaque session and CSRF token. Logout revokes. Return memberships and permissions. Limit brute-force attempts and use generic errors |
| POST /tenants, GET /tenants, PATCH /tenants/{id} | Platform administrator creates tenant and initial admin atomically. Return visible memberships or authorized limits. Explicit audited lifecycle changes |
| GET/POST /tenants/{id}/members, PATCH /tenants/{id}/members/{member} | Tenant admin invitations or local assignment, scoped role changes and last-admin protection. No self elevation |
| GET/POST /tenants/{id}/keys, POST /tenants/{id}/keys/{key}/rotate or /revoke | Admin only. Scoped producer, expiry and creation response with one-time secret. Lists only masked metadata |
| GET/POST /tenants/{id}/routes, PATCH /tenants/{id}/routes/{route} | Admin chooses an approved alias and event type. Versioned updates, pause and drain rules. Never retarget old jobs silently |
| GET /events, /events/{ref}, /events/{ref}/attempts, /events/{ref}/timeline | Viewer. Filter by dates, external ID, consumer, state and error. Include job summaries, paged redacted evidence, source timestamps and cursor |
| GET /queues, /workers, /metrics/summary, /metrics/history | Scoped aggregates for viewer. Global capacity, process identifiers and resource details platform-only. Include observed_at and freshness |
| GET /dead-letters, POST /jobs/{id}/replay | Operator. Body reason and expected_version, Idempotency-Key command header. Return 202 with cycle, actor and audit reference or original command outcome. Stale or conflicting change 409 |
| GET /audit, GET/PATCH /settings | Admin scoped audit search, validated versioned preferences and permitted policies. Personal theme preference may remain local. Explain effects on in-flight work |
| POST /lab/runs, GET /lab/runs/{id}, POST /lab/runs/{id}/control | Lab-enabled operator, synthetic namespace only. Scenario enum, bounded seed/config and versioned start, step, pause, resume, reset controls. Return 202 for async work and durable status URL |
| POST /benchmarks, GET /benchmarks/{id}, GET /benchmarks/{id}/reports/{format} | Authorized lab operator starts bounded preset. Owner reads progress and exports allowlisted formats. One heavy run at a time. No shell text or client file paths |
| GET /health/live, /health/ready, /openapi.json | Public loopback minimal liveness, readiness by dependencies with 503 and no internals. Serve sanitized OpenAPI at documented configured location. Restrict detailed diagnostics |

Use established password hashing, e.g. Argon2id with parameters tested on laptop, server-side sessions hashed at rest, idle and absolute expiry, revocation after access changes, HttpOnly SameSite cookies, Secure on HTTPS and explicit loopback development exception. Validate Origin, Host and CSRF tokens for state changes, restrictive CSP, no wildcard credentialed CORS, Vite same-origin proxy and no localStorage secrets. Deny by default. Reauthorize every action, export, feed update and cache lookup. Escape untrusted strings in charts and HTML. Protect CSV from spreadsheet formulas. Do not embed raw JSON directly into script tags. Write a data-flow threat model with abuse cases, residual risks and tests. No arbitrary target URLs, redirects, environment HTTP proxies or unrestricted DNS. Fixed literal loopback + port + path allowlist including test proxy. Reject userinfo, alternate schemes and host overrides. Limit response body and total elapsed time.

## 5. Job lifecycle and scheduling

```mermaid
stateDiagram-v2
    [*] --> ready
    ready --> leased : claim
    retry_wait --> leased : due claim
    leased --> delivered : valid receipt
    leased --> retry_wait : transient or expiry
    leased --> dead : terminal or budget
    dead --> ready : authorized replay
    delivered --> [*]
```

Derived event state aggregates individual jobs. All delivered means delivered. Any dead shows attention required even if other jobs are active. Distinguish partial delivery from total failure. New replay cycle retains event identity and old attempts. No ordinary transition out of delivered.

1. Generate unique worker boot ID. Reserve local semaphore capacity before DB claim. In a short transaction choose due ready or retry_wait rows ordered by available_at,id using SELECT ... FOR UPDATE SKIP LOCKED LIMIT bounded to capacity. Increment generation and attempt counters, set owner and database-time expiry, insert attempt and transition and commit. Claim SQL must lock only intended rows. Default one claim per free slot. Poll with bounded idle jitter, never prefetch a batch whose leases expire in memory.
2. Outside any DB transaction build request from immutable data, recheck disabled destinations, record dispatch intent, deliver with pooled HTTPX, follow_redirects false, trust_env false and no implicit client retries. Bound connect, pool, write, read and total wall time. Starting policy: 1 s connect, 3 s read/write, 5 s total, 20 s lease, 1 s reaper poll. Validate lease exceeds total plus finalize margin. Stop new I/O when ownership is lost. Use shorter deliberate lab leases only in isolated tests.
3. Finalize in a new transaction with predicate on tenant, job, leased state, worker boot ID, generation and unexpired lease evaluated against actual DB clock after lock waits. Require one affected row. Update job, attempt, journal and scheduler permits atomically. Zero rows indicates stale ownership. Append a late observation separately and never overwrite authoritative state. Test an old reply both after expiry before reclaim and after another generation succeeds.
4. Reaper locks expired rows in small SKIP LOCKED batches. Recheck expiry, mark attempt outcome unknown, release permits exactly once and schedule retry or dead. Crashes just after claim count toward a bounded cycle. Audit unknown outcomes separately from observed wire calls. No simultaneous reaper and finalizer may win. Do not require worker health guesses for correctness.
5. For transient errors use full jitter uniform from zero to min(30 s, 0.5 s × 2^(cycle_attempts−1)). Five total attempts per cycle initially. Respect valid Retry-After integer seconds or HTTP date as a lower bound. For delays beyond the configured safe horizon quarantine with reason instead of retrying early. Store selected delay and reason. Clamp negative dates and test invalid formats. Inject clock and seeded randomness in tests, ordinary randomness at runtime.
6. Retry connect errors, lost responses, timeouts, 408, 429, 500, 502, 503, 504 and invalid or truncated success within budget. Treat other statuses as permanent by default including 3xx, invalid signature, schema errors and conflicting IDs. Document endpoint policy exceptions. Quarantine on exhaustion. DLQ is a view of durable dead jobs. Present unknown effects and reconcile before replay. Recheck policy and key status. Transactionally compare expected version, deduplicate command, record reason and actor, reset cycle attempts, increment cycle, preserve total attempts and fencing monotonicity. No bypass for a different payload.
7. On stop, drain claims, bound wait for active attempts, then permit expiry of unresolved work. Reconcile after restart. Health markers never substitute for lease predicates. Bound disconnected-worker retry loops and size pool connections including API, workers, receiver and tooling.
8. Apply per-tenant token buckets and backlog caps under concurrency. After basic safety passes, implement fair scheduling using a short locked tenant turn with oldest service marker, round-robin tie break and per-tenant in-flight cap. Avoid nested lock inversion by specifying a global order for claims, finishes and reaper or decouple permits with reconciliation. Prove no leaked capacity after crash. Measure noisy versus quiet tenant progress under equal weights. SKIP LOCKED alone is not FIFO or fair. No per-booking ordering guarantee in v1.

```mermaid
sequenceDiagram
    participant P as Producer
    participant A as Sender API
    participant D as Sender DB
    participant W as Worker
    participant R as Receiver with DB
    P->>A: Signed event
    A->>D: Commit event and job
    D-->>A: Durable
    A-->>P: 202 and status reference
    W->>D: Claim and commit generation 1
    W->>R: Signed delivery
    R->>R: Commit receipt and reservation
    R--xW: Proxy discards response
    W->>D: Record uncertainty and retry due
    W->>D: Claim and commit generation 2
    W->>R: Same event with fresh signature
    R-->>W: Return stored receipt
    W->>D: Conditional completion
```
## 6. Failure laboratory, demo and telemetry

Lab requires a separate local profile, isolated credentials and DB namespaces, authorization, loopback and explicit enable flag. Use a bounded fixture coordinator with a typed scenario registry. No arbitrary URLs, OS commands, SQL, PIDs or unrestricted file controls. Only terminate child workers launched for that run after verifying process identity. Do not kill database processes or alter a system clock. Use deterministic schedules, barriers and monotonic deadlines, with a bounded safety timeout. Record planned fault, actual trigger, causal order, time, owner and cleanup even on cancel. Fail closed if isolation cannot be proven. The normal build exposes no fault trigger.

| Scenario | Controlled mechanism | Required evidence and recovery |
|---|---|---|
| Network timeout | Proxy holds a request before forwarding until total deadline then discards | Timeout recorded, retry succeeds with one effect |
| Commit then lost acknowledgment | Proxy waits for valid upstream committed receipt then closes downstream without success bytes exactly once | Receiver journal precedes disconnect, retry returns same receipt, two intended calls and one reservation in flagship |
| Worker crash | Exit managed worker after claim, separately after receiver commit before finalize | Reaper observes expiry and replacement makes progress. No duplicate effect |
| Temporary outage | Stop fixture listener for known interval then restart | Connection errors, backlog rises then drains within test deadline |
| Slow reply | Hold reply below timeout and above timeout in separate runs | Correct threshold behavior and bounded outstanding work |
| Duplicates and concurrency | Re-sign same body and release synchronized clients on independent connections | One accepted event and one job per route, concurrent sink receipts identical |
| 429 | Fixed Retry-After date or seconds then success | No early retry. Excessive horizon is explained |
| 500 and 503 | Separate seeded status sequences, then permanent outage variant | Backoff and recovery or exact attempt cap, dead and audited replay |
| Lease expiry and stale acknowledgment | Pause first claimant at finalize barrier. Expire using short lab lease, finish newer generation then release original | Old update changes zero authoritative rows. Preserve late trace |
| Invalid signature or nonce | Alter dummy signed bytes, stale timestamp, reuse signed nonce | Reject before event creation. No secret leakage |
| Conflicting ID | Re-sign changed booking under same external event ID | 409, immutable original booking and digest |
| Application restart | Stop and relaunch managed API and workers against retained run DB | Durable work and evidence survive, no duplicate work record |
| Atomicity and DB outage | Inject transaction rollback and temporarily block test connection factory | No false acceptance, no partial receipt. Resume on restoration |
| DLQ and replay race | Two commands with same token then different tokens for same version | One new cycle with durable actor and reason |
| Tenant contention | Flood synthetic A while B remains eligible, include a worker crash | Isolated views, bounded progress and reconciled permits |

For each row persist case_id, fixture revision, precondition, seed, task, injection point, expected outcome, observed outcome, recovery action, elapsed time, assertions, evidence path and PASS/FAIL/BLOCKED/NOT_RUN. Add combinations lost ACK + worker crash, 429 + restart, revoked user + cached result and expired lease + delayed 200. Test the simulator itself. Timing alone does not prove the fault occurred.

### Demo Mode

One click creates a unique safe namespace and fictional booking, displays run ID and selects automatic or step control. Step only at controlled barriers in a private runner or navigate immutable recorded events. Pause playback without pretending a real lease timer stopped. For a live intentional pause, drain at a safe step and disclose active timers. Show pause, resume, next, previous for recorded history, speed and restart. Reset requires a run-scoped confirmation, drains owned workers and creates a fresh namespace. No global truncate. Export sanitized JSON and Markdown, and replay the same recording offline.

Record eleven visible facts: producer submission, committed acceptance, worker claim, committed booking, proxy drop, worker uncertainty, scheduled retry, duplicate recognition, original receipt response, fenced success and independent count of one reservation. Present separate sender and receiver tracks, database deltas, attempt numbers, generation, worker, relative times, next delay, receipt and final count. During uncertainty display unknown on sender and independently observed receiver facts. Compare naive and candidate side by side with the same fault. A naive fixture should show duplicate reservations when its reply is lost and repeated. Never hard-code counts or success banners. A failing demonstration must show the failure.

Build public-safe static replay from a real completed run with schema version, provenance, sanitized references, digest and label “Recorded synthetic run”. No login, tokens, remote endpoints, background requests or write controls. Bundle local assets for a static server, include a documented local preview and test offline. Publishing requires separate permission even if code remains private.

Write and rehearse four demo scripts in docs/demonstrations. 30 s problem, dropped reply, one booking and limitation. 2 min show both lanes, retry and count. 5 min inspect lease, receipt, dead letter and metrics. 15 min draw transaction boundaries, force a stale acknowledgment, review benchmarks and discuss stronger assumptions. Give exact clicks, expected screen, recovery if the run fails, and recording fallback.

### Telemetry

Use JSON logs with timestamp, level, component, tenant pseudonym, trace and request IDs, event, job, attempt, generation, bounded outcome, duration and error code. Propagate trace links over retries with fresh spans. Distinguish observed timestamps from causal order. Show producer, API, queue and receiver evidence without trusting wall clocks alone. Avoid payloads, cookies, secrets, unbounded labels and raw exceptions in public output. Keep restricted rotated logs, e.g. five 10 MB files. Provide redaction tests.

Expose scoped queue gauges, due/leased/dead counts, oldest ready age, successful/error/retry counters, latency distributions, health probe duration, DB pool waits, lease expiry, stale writes rejected, heartbeat, CPU, RAM and run history. Heartbeat every 5 s, flag stale after 15 s as an initial policy. Expose collection timestamp and empty or stale states. Separate cumulative counters from gauges. Use 2 s bounded cursor polling with visibility pause, cancellation, backoff and deduplication. Store minute rollups with UTC bucket boundaries. Validate totals against raw fixtures. Never average percentiles across windows. Include runbooks for backlog, DB unavailable, receiver outage, worker death, signing key rotation and suspected unauthorized access.

## 7. Console acceptance specification

Original RelayLedger visual system with a custom SVG mark evoking two receipt lines and a return path. Use precise neutral surfaces, a restrained accent, text-labelled state icons and monospace identifiers. Define spacing, type, border, focus, elevation, density and motion tokens. Respect reduced motion and system theme with override. Design for 360, 768 and 1440 CSS px. Keyboard-only operation, skip link, landmark labels, visible focus, modal focus return, no color-only information, WCAG 2.2 AA target and accessible alternatives to every chart. No external fonts or runtime CDN. Support readable overflow and copying IDs. Each route gets loading, empty, error, denied, stale and success behavior as applicable. Every enabled interaction must call the real contract or alter actual local view state. Remove placeholders at release.

| Route | Required user journey and browser assertion |
|---|---|
| / | Explain lost reply in one sentence, original mark, architecture preview, open actual demo or recorded replay and documentation. No invented counters |
| /login | Sign in, show safe errors, support keyboard, route to authorized tenant and invalidate session on logout |
| /overview | Choose time range, inspect measured KPIs with denominators, drill chart point into filtered events |
| /events | Search, filter, page, copy ID, pause feed, preserve URL state and scroll during incoming records |
| /events/:id | Inspect sanitized event summary, routes, hash, receiver evidence and uncertainty. Cross-tenant deep links denied |
| /events/:id/attempts | Expand timeline and individual attempts, timings, ownership, error and next due date, provide table fallback |
| /workers | Show health, freshness, claims, in-flight work and recovery. Hide global identifiers from ordinary tenants |
| /queues | Explain ready versus delayed and leased, filter by route, drill into oldest work, flag stale snapshots |
| /dead-letters | View quarantine reason and receipt ambiguity, require reason and confirmation, protect double submit, link to audit |
| /lab | Choose scenario, initialize, step, pause, resume, reset owned run and export evidence. Clearly distinguish live from recorded |
| /benchmarks | Validate safe presets, start or inspect run, show progress, exclusions, missing data and download reports |
| /compare | Require compatible workload hashes, aligned failure schedule and configuration. Display paired deltas and limitations |
| /tenants | Scoped tenant creation, membership, roles, credential lifecycle and quota editing. Confirm irreversible actions |
| /audit | Filter by actor, reason, target and date, open redacted action detail, reject unauthorized exports |
| /api-docs | Render actual OpenAPI, copy synthetic request, show signing examples and status semantics without exposing keys |
| /settings | Persist theme and permitted settings, validate values, show unsaved changes, route versions and rotation consequences |

Capture real Playwright screenshots at target widths in both themes, inspect clipping, contrast and spacing manually. Test keyboard, navigation back, browser refresh, expired sessions, disconnected API, stale responses arriving out of order, chart alternatives, reset and interrupted exports. Record design review findings. Do not claim an accessibility certification from automated checks alone.

## 8. Evaluation protocol

### Controlled experiment

Build a naive isolated receiver with no event or business uniqueness. Keep the same sender, retry policy, HTTP client, producer deduplication, payloads and timeout budgets to isolate the effect of receiver deduplication. Clearly name it “same sender + naive receiver”. Keep unsafe logic exclusively in lab fixtures, with no runtime switch in the real sink. A separate end-to-end naive sender experiment is optional and separately attributed. Do not credit sender behavior to the receiver comparison.

Reference v1 means **10,000 total submissions**, comprising 9,000 distinct valid events plus 1,000 re-signed exact repeats sampled without replacement. One destination per identity and distinct booking_ref per unique identity in this workload. Publish the alternate convention separately if desired. Generate an immutable manifest before launch. Seed defaults 41, 42, 43. Precompute shuffled submissions and a Bernoulli 0.05 lost-response flag per unique identity for first committed receiver response only. Persist the resulting count, no assumption of exactly 450. Use fresh transport credentials and nonces per run, never include them in manifest. Trigger by identity, not wall time or worker ordering. Track assigned versus actually injected faults. First response loss only, healthy retries and no unrelated faults for the primary comparison. Use separate outage and mixture suites.

Default 2 workers × 2 slots, 20 ms controlled receiver delay outside transactions, 20 submission requests/s initial pacing, bounded client concurrency 8. Document actual schedule drift. Make rates, latency distribution, workers and failure rates configurable with safe bounds. Respect quota settings and record any rejections without silently shrinking denominators. Provide smoke 100 total with 10 repeats and an explicit guaranteed lost reply, reference 10,000, optional larger batches under resource guard. Run isolated warmup outside measured namespaces. Use a monotonic start at first scheduled send, record end of submission and drain separately. Default drain deadline 180 s after last submission, configurable before run. At deadline retain pending jobs and mark incomplete. Capture a consistent stopped snapshot using quiescence or labelled snapshot boundaries. Verify reconciliation independently using the manifest and actual sink rows. Preserve failed and partial runs.

Run at least three paired reference repetitions with alternate order, same seed within pairs, reset both environments each time. No heavy test suites alongside. For optimization comparisons change one variable, use a matched prior build and execute repeated paired runs. Report per-run data, median, range and paired deltas, no significance or generalization claim from small samples. Include load generator CPU, host interference and thermal/power mode. Baseline anomalies invalidate attribution and must be investigated. A healthy reference candidate should have all 9,000 identities accepted and reconciled, zero extra effects, no unexpected DLQ and no pending jobs. A clean baseline under only the specified lost replies should show one extra effect per successfully repeated lost-response identity. Investigate mismatches rather than modifying measurements.

### Metric dictionary

Let U be unique expected (tenant, producer, event, consumer) identities. A is committed expected identities, J is accepted jobs, D is jobs with valid recorded success, N(i) is independent sink rows per expected identity, C is claim attempts and T is measured wall seconds. Use durable IDs, never infer N from sender status. Report unexpected identities separately. A zero denominator yields null with reason, never fabricated zero. For performance metrics the gate is valid measurement and predeclared regression comparison, not a promised speed. Unless a stronger product SLO is justified before a run, flag a paired median deterioration above 15% on matched nonzero baselines for investigation and require documented disposition. This is a review threshold, not a measured result.

| Metric and units | Definition and evidence | Expected behavior and gate | Limitation |
|---|---|---|---|
| Duplicate business effects, rows | Sum max(N(i)−1,0) over U from sink. Also count affected identities | Candidate zero. Baseline demonstrates forced repeat | Requires retained independent sink history |
| Missing unique events, IDs | Count N(i)=0 over U. Break out U minus A and accepted missing | Zero after healthy drain. Explain injected permanent loss | Pending work at cutoff is censored |
| Delivery success, % | 100 × D/J from jobs, additionally report identities with effect/U | 100% in healthy reference. Match state reconciliation | A lost ACK can hide real success |
| P50, P95, P99, ms | For each successful identity sort elapsed from acceptance marker to sender completion. Nearest rank ceil(p × n). Record API and receiver latencies separately | All three finite, ordered and sample count supplied. Review tail changes | Precommit marker approximates durable time. Include pending, censored and failed counts separately |
| Throughput, unique jobs/s | D/T from first scheduled send through drain or cutoff. Also log offered requests/s | Recompute from independent count and time. Review decrease | Throttled input can cap observed rate |
| Retry amplification, attempts/job | C/J and excess (C−J)/J after all claimed. Log actual proxy observations separately | Healthy no-fault run near one. Explain every extra claim | A claim is not proof a request left |
| Queue depth, jobs | Sample ready, delayed, leased and dead each second. Peak active backlog excludes dead | Nonnegative, state totals reconcile, active returns to zero after healthy drain | Sampling misses spikes |
| Backlog recovery, s | From recorded restoration until active backlog returns to pre-outage level for three samples with input protocol recorded | Bounded within scenario deadline or fail | Mark N/A without outage, steady load matters |
| Worker recovery, s | From killed child marker to replacement claim on affected job. Also measure eventual terminal result | Reclaim after expiry within configured lease + poll + documented scheduler allowance in isolated case | Ineligible job or unrelated saturation skews result |
| Dead-letter rate, % | 100 × final dead/J and separate number of entries across cycles | Zero reference. Exhaustion fixture exact | Replay changes current state |
| CPU, % host | Process tree CPU seconds delta / (elapsed × logical cores) × 100 plus host samples via psutil | Valid samples with role breakdown. Explain saturation | Child exit and unrelated work distort attribution |
| RAM, MiB | Sample process RSS sum and host available memory each second, report peak | Stop safely before sustained swap pressure, investigate >6 GiB application use | Shared pages can be double-counted |
| DB contention, waits and ms | Sample pg_stat_activity lock waits, blocked PID counts and measured claim duration p95. Separate pool waits | No persistent unexplained blockers or deadlocks. Compare with single worker | SKIP LOCKED bypasses locks. Samples do not measure all wait time |
| Coverage, % | Executed eligible lines or branches divided by total instrumented, backend and frontend separately | Publish actual reports and require tests of every named critical branch | Coverage alone cannot prove correctness |
| Tenant fairness, 0–1 | Jain index (sum x)^2 / (n × sum x²), x per tenant successful claims per weight over common saturated interval | Target ≥0.90 in equal-weight, equal-cost sustained fixture with no starvation. Report maximum wait | Undefined if all zero. Do not use idle tenants to inflate or depress score |

Also report identity conflicts, ingress rejects, transient status distribution, orphan rows, stale acknowledgments accepted (must be zero), leaked permits and cross-tenant disclosures (must be zero). Define explicit per-scenario deadlines and record retries that occur later than requested. A healthy reference success cannot excuse a failed fault case.

### Output contract

Per run write an immutable local runs/<run-id>/ directory with manifest.json, results.json, submissions.csv, attempts.csv, effects.csv, samples.csv, correctness.csv, recovery.csv, comparison.md, regression.json and sanitized static replay assets. Include schema version, input digest, git commit and dirty status, lockfile hashes, DB revision, OS/build, CPU and logical threads, RAM, runtime and library versions, DB settings affecting safety, worker/pool parameters, workload and fault plan, seeds, start/end UTC, warmup, exclusions and status. Do not include usernames, local paths with personal names, machine IDs or secrets. Write atomically with partial status on interruption. Hash reports for integrity. Keep raw data ignored. Commit only reviewed, compact reproducible summaries.

Build a report validator that recomputes key totals and percentiles from raw rows, detects missing or duplicate observations, refuses incompatible comparisons, flags dirty builds and makes unavailable fields explicit. Test using hand-counted examples including U of three with effect counts [2,1,0] yielding one extra and one missing even though totals match. Confirm dashboard, Markdown, JSON and CSV agree. For new runs with no comparator display “no comparable baseline”. Keep regression versus a prior release distinct from naive versus candidate. Publish a local interactive dashboard and a static read-only export. A failed comparator must remain visible.

## 9. Release and quality gates

Map each requirement to a task, automated test ID or manual witness, artifact and verdict. Include unit, real PostgreSQL integration, OpenAPI contract and drift, migrations, race barriers with separate connections, restart, tenant and auth, component, browser, accessibility, saturation, stress stop, clean install and regression suites. Reject skipped required tests. Mock time for policy units and verify actual PostgreSQL time for fencing. Add deterministic boundaries and repeated race schedules. Verify sender and receiver with independently observable stores. No production data in tests. Regression tests must fail on the prior bug where practical.

Prepare a reproducible local distribution with locked dependencies, versioned static build, API, worker and receiver launchers, preflight, seed, health, smoke, stop, backup, restore and rollback commands. No host enrollment or automatic cloud deployment. Rehearse install without the developer's caches or private notes, re-run offline after initial dependencies, run full demo, sign out, restart, restore and verify. Backup before migration and test restore in a disposable target. Document write freeze, recovery point, service order, degraded mode, downgrade limitations, monitoring and restart. Require explicit authorization to replace valued state.

README starts with logo, one-sentence outcome, actual screenshot or GIF, quick demo and guarantee boundary. Use verified badges only. Include problem, replay, architecture, sequence, ER diagram, stack, installation, configuration, API signing, tests, load commands, repo map, security, recovery examples, actual benchmark comparison with host and caveats, decisions, known issues, future work and license status. Do not assign a license without owner choice. Check links and sample commands. Prepare contribution, security disclosure and private release notes.

Final gates stay separate: implemented, automation verified, human accepted and full interview material complete. Require every mandatory roadmap acceptance check, complete app and 16 routes, working private Git synchronization and verified CI where available. Record external blockers distinctly. No readiness declaration for failed security, missing evidence or unverified local operation.

### References for maintainers

Check installed-version documentation when implementing. [PostgreSQL locking and SELECT](https://www.postgresql.org/docs/current/sql-select.html), [row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html), [isolation](https://www.postgresql.org/docs/current/transaction-iso.html), [SQLAlchemy asyncio](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html), [HTTPX timeouts](https://www.python-httpx.org/advanced/timeouts/), [OWASP authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html), [SSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html), [HTTP semantics](https://www.rfc-editor.org/rfc/rfc9110.html), [WCAG 2.2](https://www.w3.org/TR/WCAG22/).
