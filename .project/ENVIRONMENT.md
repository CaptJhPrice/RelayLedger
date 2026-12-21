# Environment inventory

Verified on target Windows host (native PowerShell), 2026-12-21 UTC.

| Tool or service | Result |
|---|---|
| OS / CPU | Windows 11 Home Single Language 10.0.26300; Ryzen 5 3550H, 4 cores / 8 threads |
| RAM / disk | 14,554,448 KiB visible RAM; D: 124.59 GB free; target aggregate workload <6 GB |
| PowerShell | 7.6.9 |
| Git | 2.56.1.windows.2; author name and email configured; initial project has no Git worktree |
| Python | Launcher available, 3.13.5 selected explicitly. Bare python resolves to 3.10.11 |
| Node / npm | 25.1.0 / 11.6.2; native |
| PostgreSQL | 19.0 client under Program Files, not on PATH; existing postgresql-x64-19 service running, port 5432 listens on IPv4/IPv6 wildcard. Ownership and DB identities not verified. Do not alter that service. Spec targets 17/18; isolate a supported separate cluster before DB verification. |
| HTTP ports | 8000, 8001, 8002, 5173 not listening at observation |
| GitHub CLI | 2.96.0 authenticated; owner explicitly confirmed intended account. Repository lookup reports absent. Private remote pending RL-02-04. |
| Codex | codex.exe present, codex.cmd absent |
| Browsers | Chrome and Edge executable present; Playwright Chromium not checked |
| CI | No execution authorized until zero-billing verified |
| Database schemas / lockfiles | None created |

Detection: Get-Command, py -0p, py -3.13 --version, git --version, node --version, npm.cmd --version, psql --version (explicit installed path), Get-Service, Get-NetTCPConnection, Get-CimInstance, Get-PSDrive, gh auth status (filtered), gh api user and gh repo view (private account confirmation). Use native Windows tooling, no GPU or elevation.

- PostgreSQL 18.7 EDB native binaries downloaded from official vendor archive, SHA256 matched publisher checksum, extracted under ignored project storage. Created isolated SCRAM-authenticated cluster; pg_isready reports accepting connections on 127.0.0.1:55432. Unrelated PostgreSQL 19 service untouched. Source: https://www.enterprisedb.com/download-postgresql-binaries

- Local profiles demo and migration bootstrapped with marked DBs and five separate restricted service logins each. Demo head 0002_identity; migration profile dedicated to rollback checks. Bootstrap and role credentials under ignored local storage.

- Confirmed owner-approved named GitHub repository PRIVATE. origin main matched local commit 24005b2 after first push. No workflows or deployment configured.

- Demo/test migration 0005_receiver, receiver role and independent receipt/booking schemas. Existing signing material copied into distinct ignored ingest and delivery stores; prior ignored signing file preserved for recovery.

- Private project-local ACLs restricted to current owner and SYSTEM (no global changes); profile console credential file verified inherited only two allow grants. Demo/test/queue synthetic console accounts seeded; secrets ignored and never printed.

- Dedicated lab profile with separate lab-only runtime role, independently marked database, synthetic accounts/keys, routes select fixed fault_proxy alias. Ordinary profiles disabled by default. Lab schema 0015.

- Ignored runs/ ACL now restricted to local owner and SYSTEM; project-local only. Demo/test/queue/lab head 0016_worker_health. Pinned psutil type stubs for strict mypy.

- Playwright Chromium 161.0.8219.4 installed locally; frontend typed OpenAPI generator and router/icon packages pinned. Fresh npm ci and production build verified.
