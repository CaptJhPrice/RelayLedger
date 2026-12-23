# Native Windows installation and restart

Use Windows 11 with Python 3.13, Node/npm, Git, PowerShell and the PostgreSQL 18.7 Windows ZIP. From a fresh checkout, supply the publisher archive explicitly. The setup validates its reviewed SHA-256 `C9BF7CEC5FC3943BD89A3212DB22D23394B1B14FA021432395BD1CBD05E77347` before extraction. The publisher download page is linked in [database foundation](database.md). No paid dependency, global database or Docker is required. Port 55432 must be free. If another workspace owns that port, stop only its verified native cluster first.

```powershell
.\tools\setup_native.ps1 -PostgresArchive 'C:\Downloads\postgresql-18.7-windows-x64-binaries.zip'
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Resolve-Path .private).Path 'playwright'
.\.venv\Scripts\python.exe tools/rl.py doctor
npm.cmd --prefix web run build
.\.venv\Scripts\python.exe tools/rl.py start --profile demo --stack
```

Open http://127.0.0.1:8000. The locally generated demo login material is in `.private/profiles/demo.console.json`; use the `demo-a-admin` entry locally and do not copy the credentials into a chat or repository. In a second PowerShell terminal at the same checkout, submit a booking and verify readiness.

```powershell
.\.venv\Scripts\python.exe -m tools.producer --profile demo --event-id demo-first
.\.venv\Scripts\python.exe tools/rl.py status --profile demo
.\.venv\Scripts\python.exe tools/rl.py stop --profile demo
.\.venv\Scripts\python.exe tools/rl.py demo lost-ack
.\.venv\Scripts\python.exe tools/rl.py release backup --profile demo
.\tools\stop_native_db.ps1
```

The lab demonstration is independent of the ordinary demo stack. It exercises a real synthetic receiver and a controlled lost reply. The saved backup location is printed by the command. To restore, explicitly authorize the intended profile and use the exact workspace-owned backup directory. See [deployment and recovery](deployment.md) for write freeze, profile and revision verification. Replacing existing owner data requires explicit confirmation; only the fresh disposable installation is used for the rehearsal.

## Offline restart

After the initial package installation no package fetch is needed. From the same checkout:

```powershell
.\tools\start_native_db.ps1
.\.venv\Scripts\python.exe tools/rl.py start --profile demo --stack
```

The prebuilt console and existing dependencies are reused. The API, worker and receiver bind to loopback. Open the console and recorded replay from the same origin. The replay also works after setting the browser context offline once loaded. Stop the stack and native database with the commands above. Never stop or replace an unrelated PostgreSQL instance.

If initial setup is interrupted, inspect the exact workspace's `pg_ctl status -D .private/postgres/data`, existing `.venv`, `web/node_modules`, browser cache and profile migration markers. Preserve initialized cluster files and generated credentials; resume only unfinished installation/provisioning steps. Bootstrap is marker-checked and upgrade is idempotent, but the initial setup script intentionally refuses to recreate an existing `.private` directory.

## Observed clean installation P14-014

The fresh local clone of 856e5f5 had no .private, .venv, node_modules or browser cache. PostgreSQL 18.7 archive SHA matched before initialization. After interruption, the already initialized cluster was recovered without rebuilding it; pip used no cache, npm and Chromium downloaded into fresh project-local caches. All eight profiles independently reached 0018_naive_fixture. Clean release 0.1.0-856e5f5f31a4 verified, package SHA256 1b6f86a4f5c0c3de01eb86d9cf6e0aa82fc4e8a0beafc56b1affc6d48fec129c. Live lost_ack run eae2beab-7937-41b3-8819-a6386f0a7f88 completed. Two demo bookings were delivered; restoring the snapshot retained the first and removed the post-backup booking, with exact observed durable row digests and one event/job/attempt/receipt/reservation. Native shutdown initially exceeded 30 seconds, completed at 37 seconds; the revised 90-second bounded stop passed. After native restart, package installation was disabled and browser rehearsal blocked every external HTTP request, logged in and navigated on loopback, signed out and advanced the recorded replay with the browser context offline (1 passed, 4.3s). No system-wide network change was made. Clean cluster stopped and the original cluster restarted with eight profile markers verified. Retained evidence manifest SHA256 38408cf83633da3362745d2c490250192e2a5d404e9aeed0f729388f4225b9ec.
