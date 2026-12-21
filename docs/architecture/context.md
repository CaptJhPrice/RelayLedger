# Context and journeys

RelayLedger accepts signed synthetic booking events, persists jobs, and delivers to the independent booking receiver. The console observes and operates sender state. The evaluator reconciles separate commits.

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
