# Threat model

The producer/API, browser/API, worker/receiver, actor/database and evaluator/report interfaces are separate trust boundaries. Assume clients, payloads, route parameters and browser state are untrusted. The local OS owner and provisioned service identities are trusted within this exercise.

| Abuse or failure | Required control | Planned check |
|---|---|---|
| Tampered, stale, replayed signed request | HMAC over purpose, method, path, key, time, nonce, raw digest; constant-time verify; atomic nonce | RL-03-01, RL-04-01 |
| Payload bombs and confusing JSON | streamed byte limit, strict media/type/schema, unique keys | RL-03-01 |
| Cross-tenant IDs, guessed receipts, writes | composite keys and scoped lookups, non-owner RLS roles, server authorization | RL-02-02, RL-07-02 |
| Browser session theft, CSRF, escalation | hashed session, expiry, origin/host checks, CSRF, role recheck, revoke | RL-07-01 |
| SSRF and redirect escape | literal loopback allowlist, no redirect, proxy, DNS or arbitrary target | RL-07-02 |
| Worker stale write, duplicate request | expiring fence on authoritative update and independent unique receipt/business effect | RL-04-02, RL-05-03 |
| Exhausted capacity, noisy neighbor | bounded request/queue limits, fair tenant scheduling, no silent loss | RL-06-01, RL-07-03 |
| Lab privilege abuse | disabled default, isolated namespaces, bounded scenario IDs and managed child identity | RL-08-01 |
| Sensitive logs or stored secrets | references, runtime secrets in ignored local storage, redacted telemetry, scoped exports | RL-09-01, RL-15-03 |
| XSS and CSV formula injection | escaped text, restrictive CSP and safe export encoding | RL-07-02, RL-13-02 |

Residual risks include malicious local administrator, catastrophic DB loss, restored older receiver receipts, unavailable downstream and bounded retries. HTTP is exclusively loopback; future remote deployment requires separate TLS and threat review.
