# Relational design

## Core relationship diagram

```mermaid
erDiagram
  TENANTS ||--o{ CREDENTIALS : authorizes
  TENANTS ||--o{ EVENTS : owns
  TENANTS ||--o{ DESTINATIONS : owns
  TENANTS ||--o{ SUBSCRIPTIONS : owns
  DESTINATIONS ||--o{ SUBSCRIPTIONS : routes_to
  EVENTS ||--o{ JOBS : creates
  DESTINATIONS ||--o{ JOBS : versioned_target
  JOBS ||--o{ ATTEMPTS : claims
  JOBS ||--o{ TRANSITIONS : records
  RECEIPTS ||--|| RESERVATIONS : commits_with
```

The first group of entities belongs to the sender schema. Receipts and reservations belong to the independent sink schema, with no cross-schema business commit. The signed logical identity correlates sender delivery and sink reconciliation. Tenant-scoped composite keys and uniqueness constraints are defined in the migrations.

Separate schemas and login roles under an isolated project database. Sender roles cannot query receiver receipts. Receiver runtime cannot query sender. Evaluator is read-only and never modifies operational state. Migration owner is separate and ordinary roles are non-owner without BYPASSRLS. Per-transaction tenant context is set with set_config(..., true); missing context denies access. Composite unique tenant/id keys and child FKs prevent mismatched parents.

| Domain | Relations and keys | Main query and guard |
|---|---|---|
| Identity | tenants(slug), principals(login), memberships(tenant,principal), sessions(token_hash), credentials(tenant,producer,direction,version) | Membership and current role; unique normalized login; rotated version and validity |
| Ingest | signed_requests(credential,nonce), destinations(tenant,id,version), subscriptions(tenant,producer,type,consumer), events(tenant,producer,external_event_id) | Exact byte digest; immutable routing snapshot and active uniqueness |
| Queue | jobs(tenant,event_id,consumer_id), attempts(tenant,job_id,generation), transitions(tenant,id) | Due order available_at,id for ready/retry_wait; lease_until,id for leased; unique generation |
| Operations | audit(tenant,id), replay command(tenant,command_id), workers(boot_id), scheduler/limits(tenant), samples(tenant,bucket), runs(tenant,id) | Append transitions in mutation transaction; unique command digest, bounded counters, scoped cursor |
| Receiver | sink.signed_requests(credential,nonce), sink.receipts(tenant,consumer,producer,event_external_id), sink.reservations(tenant,consumer,booking_ref) | Unique independent identity and distinct business reference; receipt and booking commit together |
| Lab | lab.control(run_id), lab.observations(run_id,ordinal) | Owned disposable run only, append journal, no ordinary roles |

IDs UUID, operational timestamps timestamptz, positive/count CHECK constraints, restrictive deletes. Lease owner and expiry occur together only on leased rows. Index recent events on tenant,accepted_at DESC,id DESC and attempts on tenant,job,generation. Index FK references and scoped audit order; partial indexes use static states, not now().

Use READ COMMITTED. Unique insert conflict followed by a separate statement SELECT observes a committed winner. Use database clock_timestamp() for fence checks after lock waits. For the fair scheduler, acquire tenant scheduler/limit lock before any event/job lock, then job, attempt, audit; no operation holds job and then requests tenant lock. Within same relation use stable ID order. Receiver acquires nonce, receipt identity, then business uniqueness; any conflicting business insertion rolls back new receipt. Retry a short DB-only transaction on bounded deadlock or serialization failure; inspect identity for ambiguous commit. Network operations never occur in DB transactions.

Retention preserves keys and receipts throughout permitted retry and replay; only owned finished disposable namespaces can be purged. Review migrations on disposable databases and test grants and RLS explicitly.
