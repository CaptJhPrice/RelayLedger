# Bug register

## BUG-<number> • <symptom>

- Reported UTC, severity, status, task, affected revision and scope
- Expected vs actual, minimal safe reproduction, seed and environment
- First failing test and data, hypotheses tested, cause and contributing conditions
- Containment, fix, alternatives considered and regression test
- Verified revision, commands, evidence, remaining risk and close date

- BUG-001 RL-02-03 RESOLVED: SQLAlchemy async import required greenlet; requirements lock includes asyncio extra and greenlet. Actual health test passed.
- BUG-002 RL-02-03 RESOLVED: Windows default Proactor loop rejected by psycopg. Explicit selector loop for app and pytest. API launch and actual readiness tested.

- BUG-003 RL-07-03: whole-suite collection imported two test_auth.py modules by basename. Switched pytest to importlib mode; rerun required.

- BUG-003 RESOLVED: importlib pytest mode; full suite collection and 101 tests passed.

- BUG-004 RL-09-03 RESOLVED: Windows virtualenv launcher and actual interpreter use different process IDs. Verified descendant snapshot and identity before owned teardown; monitored heartbeat by owned process tree. Actual stale and teardown regressions passed.

- BUG-005 RL-10-05 RESOLVED: direct /api-docs refresh was intercepted by broad Vite /api proxy. Narrowed to /api/ and verified real navigation and 78-view matrix.

- BUG-006 RL-10-05 RESOLVED: undersized event copy/link targets and inaccessible scrollable code regions detected by axe. Added target dimensions and keyboard focus; final 78 axe checks clean.

- BUG-007 RL-10-05 RESOLVED: event feed labelled loading as observed before first snapshot. Added awaiting/unavailable states; actual Chromium stale and refresh/expiry journey passed.

- BUG-008 RL-13-02 RESOLVED: Landing gained a second legitimate API reference link; unscoped shell test failed Playwright strict mode. Scoped the locator to Public navigation. Focused retry passed (12.1s), other six normal contracts passed.

- BUG-009 RL-13-02 RESOLVED: axe found the populated Compare metric table scrolling region lacked a keyboard focus target at 360px. Labelled it as a focusable region; ArrowRight and all six populated Compare axe/overflow configurations passed.

- BUG-010 RL-13-04 RESOLVED: default Vitest collected the Playwright specs and executed no component tests. Scoped Vitest to src and introduced three component tests; focused retry passed. A synthetic assertion literal encoding issue was corrected independently.

- BUG-011 RL-14-01 RESOLVED (focused matrix): Chromium renderer crashed after 70/96 configurations during combined CI. Shortened browser context lifetime to one width/theme, retained unique evidence directories and reran all 96 configurations successfully (3.1m). Initial partial findings kept as runs/P14-review-interrupted-findings.json.

- BUG-012 RL-14-02 RESOLVED: pg_dump under restricted migrator rejected FORCE RLS. Guarded workspace bootstrap maintenance retains RLS and captures all tenant rows; actual transactional restore passed. Windows CRLF versus Git-archive LF lock comparison and direct tools script module shadowing were repaired; repeated versioned rollback and packaged Chromium/stop passed.

- BUG-013 RL-14-03 RESOLVED: native PostgreSQL clean shutdown took 37 seconds on the laptop, exceeding the initial 30-second command allowance. Confirmed final stop and raised bounded wait to 90 seconds, with status recheck on timeout; actual subsequent stop and original cluster restart passed.
