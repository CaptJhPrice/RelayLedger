# ![RelayLedger mark](docs/assets/relayledger-mark.svg) RelayLedger

A durable local webhook delivery platform that makes ambiguous retries, crash recovery and independently reconciled booking effects visible to operators.

![Actual RelayLedger console showing synthetic delivered and quarantined events](docs/assets/overview.png)

*Actual Chromium capture of a controlled two-event fixture. One job deliberately failed, so the displayed 50% reflects fixture behavior. The reference evaluation below measures a separate workload.*

## Try the demonstration

After [native setup](docs/development/windows.md), launch the packaged console and open `http://127.0.0.1:8000`.

```powershell
npm.cmd --prefix web run build
.\.venv\Scripts\python.exe tools/rl.py start --profile demo --stack
```

Open `/replay.html` and choose the paired evidence view. It shows a recorded lost response after the receiver committed, followed by a retry that returns the original receipt. The [live laboratory](docs/demonstrations/recorded-replay.md) performs the failure with real processes and PostgreSQL, and the same guide provides a standalone static replay. [Case study](docs/demonstrations/case-study.md) · [Actual live timeline](docs/assets/lost-ack.png) · [Actual smoke comparison](docs/assets/compare.png).

**Guarantee boundary.** Accepted events and jobs commit atomically. Delivery uses bounded retries with fenced sender state and receiver-enforced idempotency for the retained identity. A timeout or dead letter leaves delivery potentially uncertain. Exactly-once transport and arbitrary remote receiver effects cannot be guaranteed.

## Measured evidence

Three matched reference pairs (seeds 41–43), each with 10,000 submissions and 9,000 distinct identities per lane, used the same sender and fault schedule with two receiver variants. AMD Ryzen 5 3550H, 8 logical threads, native Windows, PostgreSQL 18.7, two workers and two slots each.

| Observed across three reference pairs | Naive receiver | RelayLedger receiver |
|---|---:|---:|
| Accepted and delivered identities | 27,000 | 27,000 |
| Realized lost replies | 1,324 | 1,324 |
| Extra receiver effects | 1,324 | 0 |
| Missing identities / dead / pending | 0 / 0 / 0 | 0 / 0 / 0 |
| Median throughput (jobs/s) | 17.98 | 17.98 |
| Median P95 delivery latency (ms) | 377.67 | 595.95 |

Paired median P95 change was +24.52%, above the investigation threshold. Receiver HTTP latency and host variability are documented. These observations establish the measured correctness difference, with performance limits retained. [Reference results and provenance](docs/benchmarks/reference-results.md) · [Contention, fairness and cancellation](docs/benchmarks/analysis.md) · [Regression disposition](docs/benchmarks/regression.md).

## How it works

```mermaid
flowchart LR
  P[Signed producer] --> A[Sender API]
  C[React console] --> A
  A --> S[(Sender PostgreSQL schema)]
  S --> W[Fenced worker]
  W -->|Signed HTTP| R[Independent receiver]
  R --> B[(Sink PostgreSQL schema)]
  S --> E[Read-only evaluator]
  B --> E
```

The sender stores immutable events, destination versions, jobs and attempt journals. Workers claim with `SKIP LOCKED`, use expiring leases and finalize only a matching generation. The booking receiver commits its receipt and reservation together, then returns the durable receipt again on duplicate delivery. The evaluator reads both stores independently.

- [Architecture and transaction sequence](docs/architecture/context.md)
- [Entity relationships](docs/architecture/schema.md)
- [Scheduler](docs/architecture/scheduler.md) and [state transitions](docs/architecture/states.md)

**Stack.** Python 3.13, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 18.7, React, TypeScript, Vite, Playwright, pytest and Git. They run natively on a single laptop. No Redis, Kafka, paid cloud, real bookings or external webhooks.

## Installation, configuration and API

Follow the [Windows guide](docs/development/windows.md) for fresh locked dependency setup, native PostgreSQL, generated synthetic accounts, browser install, stop and offline restart. The [deployment guide](docs/development/deployment.md) covers versioned packages, guarded snapshots and transactional rollback.

| Local service | Default |
|---|---|
| Sender and compiled console | `127.0.0.1:8000` |
| Receiver | `127.0.0.1:8001` |
| Lab proxy | `127.0.0.1:8002` |
| Development web server | `127.0.0.1:5173` |
| Owned PostgreSQL | `127.0.0.1:55432` |
| Worker concurrency | 2 |

The lab is disabled by default. Explicit launcher flags or supported `RL_` process variables configure the services. Runtime secrets live in ignored `.private` storage. The demo login is generated locally during seed. See [API contract and signing](docs/api/contracts.md) for canonical fields. With the stack running in a separate terminal:

```powershell
.\.venv\Scripts\python.exe -m tools.producer --profile demo --event-id readme-example
.\.venv\Scripts\python.exe -m tools.producer --profile demo --event-id readme-example
.\.venv\Scripts\python.exe tools/rl.py stop --profile demo
```

For a new ID, expect HTTP 202 and committed jobs. An identical byte retry returns HTTP 200 and the original event reference. Use a fresh signed nonce for every attempt. The application exposes `/openapi.json` and local `/api-docs`.

## Verify and explore

```powershell
.\.venv\Scripts\python.exe tools/rl.py verify --suite full
.\.venv\Scripts\python.exe tools/rl.py demo lost-ack
.\.venv\Scripts\python.exe tools/rl.py bench --preset smoke --paired
```

The full local pipeline runs backend, contract, component and separate normal, live lab and offline Chromium suites. Reference evaluation is opt-in and takes longer. [Test evidence](.project/TEST_STATUS.md) · [Pipeline](docs/development/ci.md) · [Controlled failure matrix](docs/demonstrations/matrix.md).

| Directory | Responsibility |
|---|---|
| `src/relayledger` | API, auth, tenancy, queue, worker, analytics |
| `src/receiver` | Separate cooperative synthetic booking sink |
| `src/lab`, `src/evaluation` | Fault orchestration and independent comparison |
| `migrations`, `tests` | Schema history and real-DB reliability checks |
| `web` | Responsive console and static replay |
| `tools` | Native setup, producer, release and verification |
| `docs`, `.project` | Design, runbooks, measured evidence and checkpoints |

See [security](SECURITY.md), [engineering decisions](docs/architecture/decisions/001-native-monolith.md), [limitations and future work](.project/KNOWN_ISSUES.md), [contribution](CONTRIBUTING.md) and [changelog](CHANGELOG.md). The repository is private, hosted CI is dormant, and owner acceptance is pending. No external deployment or license has been approved.
