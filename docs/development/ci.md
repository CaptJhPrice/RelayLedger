# Private CI and native pipeline

The repository workflow is manual-only, explicitly read-only, constrained to a named dedicated self-hosted Windows runner, and both jobs have a literal false condition. It installs the native PostgreSQL service into the fresh checkout using the reviewed 18.7 archive SHA-256, creates restricted synthetic profiles, verifies health through actual tests and stops the owned service. No GitHub-hosted runner, paid service, remote cache, secrets or uploaded test artifact is configured. The pinned checkout commit was verified against the v4.2.2 tag. No runner has been enrolled.

Local equivalent in PowerShell from repository root with the initialized workspace and dependencies:

```powershell
node tools/check_ci.cjs
.\.venv\Scripts\python.exe tools/rl.py verify --suite full
```

`check RL-14-01` combines these steps. The workflow's separate Python and browser jobs cover the same local checks on a fresh native DB. The local command includes locked dependency integrity, backend format/lint/typecheck, 128-test regression, generated OpenAPI drift, component tests, production build and separate normal, live lab and offline browser configurations. The exact test count may grow as the release evolves.

Verified remote status before the workflow addition: `CaptJhPrice/RelayLedger` PRIVATE, Actions enabled, allowed actions all, registered runners 0, run list empty. Private billing allowance has not been independently established. Remote execution is blocked by the zero-cost requirement, and the dormant workflow must stay that way until the owner explicitly authorizes a suitable zero-cost runner and controls. Local validation and Git synchronization can proceed without remote execution. Native provisioning and release rehearsal are covered by the following release tasks.

Local pipeline verdict P14-004: backend 128 passed, component 3 passed, generated contract/build/static checks passed. Initial normal matrix Chromium target crash after 70 configurations was repaired with per-width/theme contexts and separate evidence directories. Seven other normal contracts passed, focused full matrix 96/96 passed, lab 4 passed, offline replay 1 passed. Follow-up static/typecheck passed. Private GitHub recognizes the manual workflow as active configuration; neither job can execute because of its literal false guard. Remote run list remains empty. No dispatch was attempted.
