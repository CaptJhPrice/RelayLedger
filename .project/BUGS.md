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
