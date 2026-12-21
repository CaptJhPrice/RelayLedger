# Verification ledger

Initial state NOT_RUN. Distinguish PASS, FAIL, SKIPPED, BLOCKED and NOT_RUN. A skipped mandatory case leaves its gate open. Index compact summaries here and keep raw artifacts ignored.

| UTC | Task/check | Code SHA and dirty flag | Environment/schema | Exact command | Exit | Passed/failed/skipped | Verdict | Evidence digest/path | Next check |
|---|---|---|---|---|---|---|---|---|---|

## Reliability matrix

| Case | Preconditions and seed | Injection and barrier | Expected | Observed | Recovery | Duration | Verdict | Test ID and report |
|---|---|---|---|---|---|---|---|---|

Populate every specification section 6 scenario and compound case. Track manual reviews, flaky repeats, reopened checks and reason a prior result remains applicable after docs-only commits.

- P00-004 — git check-ignore verified secret/private paths and allowed sample env. PASS. No application tests yet.
- P00-005 — Recovery rehearsal detected partial note with matching checkpoint and preserved it while appending resolution. PASS.
