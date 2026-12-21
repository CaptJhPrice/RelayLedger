# Controlled fault matrix

All cases use the dedicated marked local lab profile with synthetic events, fixed loopback ports and owned child process handles. The fixture revision was cc0b41c78f93d8317777e073220b8fb353710fc6 with in-progress authored runner changes (manifest dirty=true). Report and manifest hashes are verified against the independent database. Durations span producer submission through reconciliation, excluding process startup and cleanup.

| Case / seed | Controlled injection and recovery | Claims | Independent reservations | Observed seconds | Run and result |
|---|---|---:|---:|---:|---|
| atomicity / 41 | Injected post-event and post-receipt exceptions; no partial effect, then normal delivery | 1 | 1 | 3.79 | be1103fe-0f26-4393-80cb-a76c403d8087 PASS |
| conflicting_id / 41 | Changed original bytes under same ID rejected, immutable original delivered | 1 | 1 | 4.01 | 598475fe-f811-45c9-bb87-333262bfffbc PASS |
| crash_after_claim / 41 | Owned worker exit after claim, reaper then replacement | 2 | 1 | 6.96 | 0ba400f8-716f-4c3a-a2c4-5167e696b7eb PASS |
| crash_after_commit / 41 | Owned worker exit after committed receiver response, same receipt on replacement | 2 | 1 | 6.29 | 58f09225-797c-4875-af57-538b65de528e PASS |
| duplicates / 41 | Two concurrent signed submissions, one event and job | 1 | 1 | 3.61 | 45fdf175-15c3-4e94-aa11-0efb34b8f66e PASS |
| invalid_signature / 41 | Tampered body returned 401 before valid event | 1 | 1 | 3.37 | c438c9e1-7909-48b6-9e7d-67437a321fa8 PASS |
| lease_expiry / 41 | Actual receipt delayed past lease; newer claim delivered and stale finalize rejected | 2 | 1 | 5.03 | 4666cb2d-27bd-4f10-b07b-76a96b1d915d PASS |
| lost_ack / 41 | Proxy confirmed receiver commit then discarded first response; retry recovered same receipt | 2 | 1 | 3.91 | 42dc6c9b-4fd8-484e-8902-362d9c71e5de PASS |
| lost_ack_crash / 41 | Committed response discarded and worker exited; reaper/duplicate receipt recovered | 2 | 1 | 7.53 | b350719f-4bcd-4035-8e68-6c1c022dac34 PASS |
| network_timeout / 41 | Proxy held first request before forwarding; replacement delivered | 2 | 1 | 6.64 | be90fafb-9d06-44bf-9904-a81d5cf173e6 PASS |
| outage / 41 | Owned listener stopped and restarted, queued work recovered | 4 | 1 | 7.49 | 5467a85d-277d-462b-a596-be4d5e3be684 PASS |
| rate_limit / 41 | Actual HTTP 429, no early retry | 2 | 1 | 5.79 | ad39d870-bc17-419f-99bf-5eee08bd8155 PASS |
| rate_limit_restart / 41 | 429 retry due persisted across sender and worker restart | 2 | 1 | 9.28 | 959d93bc-1eca-4c13-b815-1c982a592f3b PASS |
| replay_race / 41 | Five actual 503 responses exhausted cycle; two operator commands produced one audited replay | 6 | 1 | 7.83 | 4f0ebc35-ccad-4645-8b21-b26d7f987715 PASS |
| restart / 41 | Managed sender stopped and relaunched after durable acceptance | 1 | 1 | 6.58 | 7298b985-c8f4-4435-9292-da1b5ab6a2e5 PASS |
| server_error / 41 | Actual 500 then 503 sequence, eventual valid receipt | 3 | 1 | 4.42 | 484e6acf-4453-4285-a15d-ed0078e61178 PASS |
| slow_reply_even / 40 | Below read deadline, one successful delivery | 1 | 1 | 4.33 | 93fbcf25-7c12-450d-a86d-cdc829503cd7 PASS |
| slow_reply_odd / 41 | Above read deadline, retry with same receiver identity | 2 | 1 | 6.97 | 2a80f89c-e0a3-4e23-8229-e03596e23696 PASS |
| tenant_contention / 41 | Five noisy jobs plus one quiet job and actual crash; quiet tenant progressed in first three claims | 7 | 6 | 7.29 | f9626db1-44e5-4e02-996a-abaf561c2160 PASS |

## Additional compound and negative checks

- Revoked user and cached event result: tests/security/test_isolation.py::test_revoked_membership_cannot_reuse_cached_event returned no-store on the first actual event read, then revoked the membership and rejected the old session and new unscoped session.
- Dependency outage and restoration: tests/contract/test_events.py::test_ingestion_dependency_outage_no_false_acceptance_and_recovery got 503 from a real unavailable database connection, independently counted zero events, then restored the dedicated DB connection and accepted original identity with 202.
- Invalid nonce and skew, receipt race and business rollback, reaper race, early retry and command conflict are verified in the focused signing, receiver and worker tests.
- Occupied local port failure: tests/lab/test_scope.py::test_failed_owned_start_records_failure_and_tears_down marks the run failed and records failure_code, and verifies the owned receiver port is closed.

Matrix verification: .\.venv\Scripts\python.exe -m tools.lab_matrix verify. The raw JSON reports, manifest and checksums are under ignored runs/lab storage; index SHA256 is recorded in TEST_STATUS. The matrix establishes deterministic single-host failure behavior, not benchmark capacity, multi-host availability, or owner acceptance.
