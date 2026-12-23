# Owner acceptance — Phase 16

- **Candidate:** `0.1.0-fdffe5dc41c7`
- **Frozen source revision:** `fdffe5dc41c74d1bbd5f718306417a5bad4a4690`
- **Package SHA-256:** `22a6ef8b89e644f3bdae1712e0d615358f63efbc4e5d0082610cce9473053d42`

The automated gate passed on this candidate on 2026-12-23 UTC. Evidence includes 128 backend tests, 3 component tests, 13 browser contracts, another packaged browser contract, 114 reviewed configurations, 19 independently verified laboratory runs, 3 matched reference pairs, 2 bounded stress pairs, clean native setup and offline replay. Private repository history and visibility were checked. [Test evidence](../../.project/TEST_STATUS.md) · [Known limits](../../.project/KNOWN_ISSUES.md).

## 1. Verify the installation and candidate

Open PowerShell and use the existing checkout. The original isolated PostgreSQL is expected to be running. All commands are local and free.

```powershell
Set-Location 'D:\RelayLedger_P\RelayLedger'
git status --short --branch
.\tools\start_native_db.ps1
.\.venv\Scripts\python.exe tools/rl.py doctor
.\.venv\Scripts\python.exe tools/rl.py check RL-14-03
.\.venv\Scripts\python.exe tools/rl.py check RL-14-02
```

Expected: clean private main branch, ready local dependencies, `Clean installation, restored durable row evidence, offline browser and original cluster verified`, and `Rehearsal package integrity and restored database verified`. The installation evidence uses the independently initialized sibling checkout and fresh dependency caches. To repeat a new setup yourself, use [the native Windows setup](windows.md) with a new empty checkout and the reviewed PostgreSQL archive. Stop only the original owned cluster during that rehearsal, then stop the disposable cluster and restart the original. Do not run setup over an existing `.private` directory.

## 2. Inspect the actual console and submit a booking

In terminal A, from the same repository directory:

```powershell
.\.venv\Scripts\python.exe tools/rl.py start --profile demo --stack
```

Open `http://127.0.0.1:8000`. Sign in as `demo-a-admin` using the locally generated value in `.private/profiles/demo.console.json`. Keep it local. The landing, Overview, Events and navigation should appear. Check both themes and the mobile navigation if desired.

In terminal B, from the same repository directory:

```powershell
$event = 'owner-accept-' + ([guid]::NewGuid().ToString('N').Substring(0,16))
.\.venv\Scripts\python.exe -m tools.producer --profile demo --event-id $event
.\.venv\Scripts\python.exe -m tools.producer --profile demo --event-id $event
Write-Output $event
```

Expected: HTTP 202, followed by HTTP 200 with the same event reference and duplicate flag. Use the printed synthetic event ID in Events. Open its detail and inspect the delivery attempts and independent receipt evidence. The worker should complete the booking and one receiver reservation should be visible. A normal profile exposes the disabled live lab state.

Open `http://127.0.0.1:8000/replay.html`. Step through the eleven observations, including the committed booking, lost response, uncertainty, retry and original receipt. View the paired evidence showing two baseline business effects versus one candidate effect for the selected identity. These are recorded observations. Sign out of the console, then in terminal B:

```powershell
.\.venv\Scripts\python.exe tools/rl.py stop --profile demo
```

Expected: `Owned stack stopped`. Terminal A exits. No unrelated process is terminated.

## 3. Run a live demonstration and smoke comparison

From the same directory, with the ordinary stack stopped:

```powershell
.\.venv\Scripts\python.exe tools/rl.py demo lost-ack
.\.venv\Scripts\python.exe tools/rl.py bench --preset smoke --paired
```

Expected: the lost-ack run reports `completed`; the matched smoke pair reports `verified=True`. The candidate has zero extra effects and the naive lane includes the realized injected losses. The baseline and candidate reconcile the same 90 distinct expected identities for the smoke preset. The actual pair ID may be supplied to `tools.evaluation_report verify --pair-id` for a further check. The [reference results](../benchmarks/reference-results.md) cover the larger three-pair experiment, with the measured latency limitation retained.

## 4. Witness recovery in the disposable release profile

Keep the ordinary stack stopped. The following deliberately rejects a release candidate and restores the prior matching snapshot in the dedicated synthetic `release` profile. It never restores the existing demo profile.

```powershell
.\.venv\Scripts\python.exe tools/rl.py release rehearse '0.1.0-fdffe5dc41c7' '0.1.0-a289ec61612f'
.\.venv\Scripts\python.exe tools/rl.py check RL-14-02
```

Expected: the frozen package activates, the second smoke is deliberately failed, the prior package remains selected and rollback verifies matching durable counts and row digests. To verify the static bundle offline with no external requests, run:

```powershell
.\.venv\Scripts\python.exe -m tools.export_replay verify
npm.cmd --prefix web run test:e2e -- --config playwright.bundle.config.ts
```

Expected: one passing browser test. If you want to witness restart, stop and start the owned database with `tools/stop_native_db.ps1` and `tools/start_native_db.ps1` after all managed stacks have stopped, relaunch the demo stack and inspect the previously delivered synthetic event. Stop the stack when finished. Leave the isolated database running for future sessions.

## 5. Report acceptance or defects

Estimate 10–20 minutes using the verified installation, longer for an optional new clean installation. If port 8000, 8001, 5174 or 55432 is occupied, inspect the owning workspace first and never stop an unrelated service. If a check fails, report the step, concise sanitized error and observed behavior; keep the gate open while the affected evidence is repaired. Do not send a password, token, signing key, secret-bearing screenshot or full environment dump.

After completing the checklist, explicitly reply with one of the following outcomes:

- **Accepted candidate `fdffe5dc41c74d1bbd5f718306417a5bad4a4690`** — installation verified, live demo and evaluation observed, recovery checked, no unresolved rejection.
- **Not accepted** — identify the failed or incomplete steps and expected/observed behavior.

The owner gate remains waiting until that explicit revision-specific response. Phase 17 remains locked.
