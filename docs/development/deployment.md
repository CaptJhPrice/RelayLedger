# Native versioned release and recovery

From the repository root, working only with the workspace-owned PostgreSQL and synthetic profiles. The static console is served on the same origin as the sender API by the managed stack. The receiver remains a separate loopback process. The API and worker continue to use their restricted database roles; explicit backup and restore operations use the workspace bootstrap account after checking the database marker and actual local cluster directory, preserving FORCE RLS.

## Package and start

```powershell
.\.venv\Scripts\python.exe tools/rl.py release build
.\.venv\Scripts\python.exe tools/rl.py release activate <release-id>
.\.venv\Scripts\python.exe tools/rl.py start --profile demo --stack
```

The build requires a clean committed tree, compiles the locked frontend, archives the Git revision and versioned static assets, and records per-file SHA-256 and archive SHA-256 under ignored `runs/releases`. Activation validates the package and exercises signed first submission, exact retry, terminal sender delivery and independently reconciled receiver effect using the dedicated `release` profile. The selected release pointer is changed atomically only after the smoke passes. The stack uses the existing locked Python environment, which must match the package dependencies. It binds only loopback. Start in a PowerShell terminal and open http://127.0.0.1:8000; use the local provisioned demo account. In a separate PowerShell terminal stop it with:

```powershell
.\.venv\Scripts\python.exe tools/rl.py stop --profile demo
```

Stop freezes ingress, requests worker drain, waits up to 20 seconds for the worker, then stops the owned receiver. A worker forcibly stopped after the deadline leaves fenced leases recoverable on restart. The supervisor uses an owned run marker; it cannot signal unrelated processes. The API-only foreground command remains available and the lab is disabled by default.

## Snapshot and restore

Stop the selected profile and confirm no other sessions before backup or restore.

```powershell
.\.venv\Scripts\python.exe tools/rl.py release backup --profile demo
```

The owner-only `.private/release-backups` path contains the custom-format dump, matching protected credential material and manifest of the schema revision, counts, durable row digests and SHA-256. Preserve this directory separately with its ACL; never push it. The explicit restore command below replaces only the indicated marked profile after hash and credential verification. Use it for the disposable release profile during rehearsal. Replacing valued demo state requires the owner's explicit confirmation and manually supplied backup path. Restore is transactional and verifies the marker, revision and independently selected durable rows. Current rehearsal applies to the same migration head and local role registry. Backups made across schema or dependency changes need a separately rehearsed migration and matching package before replacing data. Do not downgrade incompatible migrations in place. Provision a disposable target and validate first.

```powershell
.\.venv\Scripts\python.exe tools/rl.py release restore --profile release --backup <workspace-backup-directory> --confirm-profile release
```

A deliberately failed candidate is tested exclusively in the dedicated release namespace with the actual booking smoke. The previous verified source and snapshot are restored and readiness checked. This rehearsal does not replace any existing demo data.
