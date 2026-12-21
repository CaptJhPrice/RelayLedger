# Console analytics

Use the authenticated session and explicit tenant_id query parameter. The server rechecks the membership and establishes a transaction-local tenant context. Events use stable descending (accepted_at,id) keyset cursors and bounded date/facet filters. Event detail includes redacted booking reference, individual jobs, attempts and timeline, including late response evidence. No raw event bytes or credential material are exposed.

Queue summary counts due, ready, delayed, leased, dead and delivered jobs plus oldest due age. Summary metrics count accepted events, attempts, retries within a cycle, replay starts, acknowledged and uncertain attempt outcomes. Latency percentiles use only recorded dispatch attempts with actual duration. Empty distributions return null. Minute samples store actual gauges and cumulative attempt count at UTC bucket boundaries; they include observation instants and are not fabricated time series.

Worker health uses unique boot UUID, actual heartbeat and a stale threshold of 15 seconds. Tenant viewers see only workers with scoped historical attempts; process ID, resource samples and global visibility require platform administrator.
