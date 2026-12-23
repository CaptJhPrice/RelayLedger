# Context and journeys

RelayLedger accepts signed synthetic booking events, persists jobs, and delivers to the independent booking receiver. The console observes and operates sender state. The evaluator reconciles separate commits.

## Ambiguous acknowledgment sequence

```mermaid
sequenceDiagram
  participant P as Producer
  participant A as Sender API
  participant S as Sender DB
  participant W as Worker
  participant X as Controlled proxy
  participant R as Independent receiver
  participant B as Sink DB
  P->>A: Signed event and fresh nonce
  A->>S: Commit nonce, event, jobs, journal
  S-->>A: Commit succeeds
  A-->>P: 202 Accepted
  W->>S: Claim generation 1, commit attempt
  W->>X: Signed delivery outside transaction
  X->>R: Forward original bytes
  R->>B: Commit receipt and reservation
  B-->>R: Commit succeeds
  R-->>X: Valid receipt
  X--xW: Deliberately drop response
  W->>S: Fence and persist retry_wait
  W->>S: Claim generation 2
  W->>X: Same identity, fresh nonce
  X->>R: Forward retry
  R->>B: Lookup stored receipt by identity
  B-->>R: Original receipt and reservation
  R-->>W: Return original receipt
  W->>S: Fence and commit delivered
```

The proxy is present only in the controlled laboratory. The two database transactions are independently committed, and the reply can be lost between them.

```mermaid
flowchart LR
  P[Producer] -->|signed bytes| A[Sender API]
  C[Operator console] -->|session and CSRF| A
  A --> S[(Sender schema)]
  S --> W[Worker]
  W -->|signed delivery| R[Receiver]
  R --> B[(Receiver schema)]
  S --> E[Read-only evaluator]
  B --> E
```

1. Producer creates immutable event bytes for booking B-0001 and signs them with an ingest credential.
2. API validates, locks tenant/routing state and commits nonce, event, all jobs and journal together. After commit it returns 202.
3. Worker claims one due job, commits generation and attempt, then issues signed delivery outside the database transaction.
4. Receiver verifies its own credential, commits nonce, receipt, booking and response. A proxy can drop the response after this commit.
5. Sender observes a timeout. Neither timeout nor a dead letter proves non-delivery. Receiver independently has one reservation.
6. Worker retries original body with a fresh nonce and generation. Receiver returns the stored receipt; current worker finalizes with unexpired fence.
7. Console shows sender status and receiver facts separately. Operator may replay dead jobs with expected version and command identity. Evaluator counts actual reservations independently.

Tenant admin provisions scoped keys and immutable destination versions. Viewer inspects authorized summaries. Platform operator sees global health. Lab operator can start bounded synthetic runs only in a separate enabled profile.

Non-goals include live bookings, public networking, external effects such as payments, geo-replication and universal exactly-once delivery. Durable PostgreSQL, available workers, reachable local cooperative receiver and retained identities are premises of the bounded delivery guarantee.
