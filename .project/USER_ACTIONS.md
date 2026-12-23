# Owner actions

WAITING — 2026-12-23 UTC. Owner acceptance (RL-16-03) for frozen candidate `fdffe5dc41c74d1bbd5f718306417a5bad4a4690`. Phase 17 remains locked. Use sanitized records and record acceptance separately by revision and date.

## USER ACTION REQUIRED — owner acceptance

**Task:** RL-16-03. Run the [exact Windows acceptance walkthrough](../docs/development/acceptance.md) and explicitly accept or reject the frozen candidate.

**Why it is required:** Automated implementation and release verification passed. Human acceptance must independently confirm the installation, live demonstration, matched evaluation and recovery. Silence or a request to resume cannot unlock Phase 17.

**Estimated time:** 10–20 minutes using the verified installation, longer if repeating the optional fresh native setup.

**Prerequisites:** Existing native workspace, private provisioned synthetic demo account, and isolated PostgreSQL on 55432. No real bookings, paid services or publication.

**Shell and working directory:** PowerShell, `D:\RelayLedger_P\RelayLedger`.

**Step-by-step instructions:**

1. Verify the installed environment and frozen release using the commands below.
2. Follow steps 2–4 of the [acceptance walkthrough](../docs/development/acceptance.md), including actual console login, signed duplicate submission, recorded and live demonstrations, smoke comparison, and deliberately failed release rollback in the disposable profile.
3. Confirm the results or report any defects and the step where they occurred.

**Exact commands to begin:**

```powershell
Set-Location 'D:\RelayLedger_P\RelayLedger'
.\tools\start_native_db.ps1
.\.venv\Scripts\python.exe tools/rl.py doctor
.\.venv\Scripts\python.exe tools/rl.py check RL-14-03
.\.venv\Scripts\python.exe tools/rl.py check RL-14-02
```

The linked walkthrough contains the exact remaining PowerShell commands, local browser locations and expected observations.

**Expected output:** Native toolchain and clean setup evidence pass, the frozen release package and snapshot verify, the live run completes, the smoke pair reports `verified=True`, and the controlled failed candidate restores the prior package and durable snapshot.

**How to verify success:** Use the checklist of expected output and UI observations in the [acceptance walkthrough](../docs/development/acceptance.md).

**Common errors and solutions:** If ports are occupied, inspect the owning workspace before stopping its managed process. Keep the existing cluster and credentials intact. For a failed verification, save the concise sanitized error and report that step. An incomplete or failed acceptance stays waiting.

**What I need to report back:** Reply `Accepted candidate fdffe5dc41c74d1bbd5f718306417a5bad4a4690 — installation verified, live demo and evaluation observed, recovery checked, no unresolved rejection.` Alternatively report `Not accepted` and the failed/incomplete step. Do not provide any credentials.

**Independent work continuing:** None that crosses the owner gate. The completed product, evidence, private sync and recovery instructions are retained.

**Resolution and evidence:** WAITING for explicit owner confirmation associated with the tested revision and date.

## USER ACTION REQUIRED

Task:
Why it is required:
Estimated time:
Prerequisites:
Shell and working directory:

Step-by-step instructions:
1. Describe the first safe action.
2. Describe the next action including any local prompt.
3. Verify the outcome.

Exact commands:
Expected output:
How to verify success:
Common errors and solutions:
What I need to report back:
Independent work continuing:
Resolution and evidence:

Never request a password, token, private key, secret-bearing screenshot or full environment dump.
