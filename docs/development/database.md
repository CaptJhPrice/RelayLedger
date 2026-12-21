# Local database foundation

The existing Windows PostgreSQL service is unrelated. RelayLedger uses an independently initialized PostgreSQL 18.7 cluster in ignored project storage, SCRAM credentials and loopback port 55432.

Owner-only bootstrap uses an ignored generated bootstrap password and verifies the server data directory and major version before creating an allowlisted marked profile. Each profile has distinct migrator, API, worker, receiver and evaluator login roles. Ordinary migration tools use only the profile migrator, with no superuser privileges. Never pass a DSN from the frontend.

```powershell
.\.venv\Scripts\python.exe -m tools.db.bootstrap --profile demo
.\.venv\Scripts\python.exe -m tools.db.migrate upgrade --profile demo
.\.venv\Scripts\python.exe -m tools.db.migrate current --profile demo
.\.venv\Scripts\python.exe -m tools.db.bootstrap --profile migration
.\.venv\Scripts\python.exe tools/rl.py check RL-02-02
```

The migration profile is dedicated to destructive migration rehearsals. The check verifies marker, upgrades the prior revision, downgrades/updates only that profile, tests default-deny credentials RLS across transaction reuse, separate sender/receiver schema privileges, and read-only evaluation. It does not destroy or reset the demo database. Additional tables and access policies arrive in feature-specific migrations.

The official PostgreSQL 18.7 Windows binary ZIP was obtained from EDB and checked against its publisher SHA256. For a new host, obtain the supported architecture archive from https://www.enterprisedb.com/download-postgresql-binaries and provision a new loopback cluster (the portable setup command will be automated during tooling).
