# Native toolchain

From repository root in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m pip install --no-deps --no-build-isolation -e .
npm.cmd --prefix web ci
.\.venv\Scripts\python.exe tools/rl.py doctor
.\.venv\Scripts\python.exe tools/rl.py check RL-02-01
```

The CLI currently runs dependency, formatter, linter, type and toolchain checks. Unknown task IDs exit 2. Use the [native installation](windows.md) and [versioned deployment](deployment.md) guides for the complete stack.

## Local API readiness

```powershell
.\.venv\Scripts\python.exe tools/rl.py db upgrade --profile demo
.\.venv\Scripts\python.exe tools/rl.py start --profile demo
```

The sender API runs in the foreground on 127.0.0.1:8000. In a second terminal run:

```powershell
.\.venv\Scripts\python.exe tools/rl.py status --profile demo
```

Expected HTTP 200 for a marked available demo database. Ctrl+C in the API terminal shuts down the server. The health endpoints are /health/live and /health/ready; availability errors expose no database details. Local offline API reference is /docs and schema /openapi.json. The integrated stack can also launch the worker, receiver and compiled console. The Windows selector event loop is explicitly selected for psycopg asynchronous I/O.

## Local vertical slice

Run three separate PowerShell terminals from repository root after the demo database is upgraded and seeded.

```powershell
.\.venv\Scripts\python.exe tools/rl.py db upgrade --profile demo
.\.venv\Scripts\python.exe tools/rl.py seed --profile demo
.\.venv\Scripts\python.exe -m tools.receiver --profile demo
```

```powershell
.\.venv\Scripts\python.exe tools/rl.py start --profile demo
```

```powershell
.\.venv\Scripts\python.exe -m tools.worker --profile demo --concurrency 2
```

Use a fourth terminal for the signed producer from docs/api/contracts.md. Ctrl+C in the worker terminal requests drain, then stop the API and receiver via their foreground terminals. Delivery checks use real database claims and receipt matching; expired-lease reclamation is verified in the reliability suite.
