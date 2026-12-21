# Tenant scheduling

Ingestion locks the tenant row before duplicate lookup, routing, backlog and token budget decisions. A committed new event consumes one token from a persistent milli-token balance. A duplicate consumes no new acceptance token. The bucket starts with capacity 100, replenishes 50 tokens/second, and uses PostgreSQL time. Failed transactions roll back token consumption.

Workers acquire one eligible tenant scheduler row ordered by oldest service marker and stable tenant ID using SKIP LOCKED. While holding the turn they recheck tenant inflight capacity and claim the next due job, insert the attempt and update the marker in the same transaction. Default tenant inflight limit is two (derived from leased rows). A bounded search skips blocked candidates. No independent permit counter exists to leak after a process death; finalization and expiry reclaim release permits by leaving the leased state. Lock order is scheduler row then job for claims, job only for completion and reaping.

The noisy/quiet tenant integration test commits five jobs for A and one for B, sees both tenants among the first two claims, verifies A cannot exceed two leases, expires a claim and observes capacity become available again. This is correctness evidence on a single host, not measured scheduling capacity or a universal strict FIFO guarantee.
