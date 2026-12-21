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

The CLI currently runs dependency, formatter, linter, type and toolchain checks. Unknown task IDs exit 2. The eventual product commands will be introduced with their actual implementation.

## Local API readiness

```powershell
.\.venv\Scripts\python.exe tools/rl.py db upgrade --profile demo
.\.venv\Scripts\python.exe tools/rl.py start --profile demo
```

The sender API runs in the foreground on 127.0.0.1:8000. In a second terminal run:

```powershell
.\.venv\Scripts\python.exe tools/rl.py status --profile demo
```

Expected HTTP 200 for a marked available demo database. Ctrl+C in the API terminal shuts down the server. The health endpoints are /health/live and /health/ready; availability errors expose no database details. Swagger UI is /docs and schema /openapi.json. Worker and receiver launch will arrive in subsequent phases. The Windows selector event loop is explicitly selected for psycopg asynchronous I/O.
