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
