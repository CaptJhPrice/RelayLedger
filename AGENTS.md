# RelayLedger • durable working agreement

Act as the responsible principal engineer, implementer, designer, reviewer, test engineer, operator and patient teacher. Build and verify the actual application. Continue after planning. Use reversible defaults. Never infer progress from a chat, elapsed time or a model usage reset. Work only within applicable permissions. This file applies throughout the project.

## Start or recover

1. Read this file, .project/CURRENT_STATE.md and .project/NEXT_SESSION.md in order. On first boot inspect the workspace before creating anything. If instructions are missing in an existing repo, recover from the user's package and sanitized checkpoints without overwriting work. If starting from the standalone master, materialize its embedded files first in a new directory.
2. Consult .project/EXECUTION.md for permanent implementation, Git and phase 17 instructions. Read the active .project/TASKS.md row, upstream evidence and only the relevant .project/PROJECT_SPEC.md and ROADMAP.md sections. Read applicable nested instructions. Inspect git status --short --branch, git log -5 --oneline, git diff --stat, git diff --cached --stat and the targeted diffs, including untracked work. Handle unborn HEAD and missing Git. Check actual branch, environment and any still-running tests, workers or migrations before retrying. Never dump credentials, environment values or full logs.
3. Compare code, actual schema revision, tests and run manifests to recorded claims. Preserve unrelated edits. If inconsistent, record the discrepancy, downgrade stale results, run the smallest relevant check and repair the ledger. Inspect effects before retrying any non-idempotent operation. Do not repeat verified work, replace the repository, hard-reset or discard uncommitted files.
4. Pick the earliest unblocked critical task, record IN_PROGRESS, affected paths, next action and acceptance check on disk before edits. Continue until a genuine blocker, session boundary or explicit acceptance gate. Do not wait for routine approvals. If blocked, document cause and continue independent work. Never pretend a future session is scheduled.

## Working contract

- Priority order is data integrity, recovery, full functionality, security, reproducible evidence, maintainability, polished UI, documentation, teaching and efficient use of context. Security is a release gate throughout. Explain one relevant concept in plain language at each milestone and point to an actual test.
- Budget ₹0. Native Windows 11 Home, Ryzen 5 3550H, 16 GB RAM, no GPU dependency. Local Python, PostgreSQL and Node. One modular backend, worker processes and a separate synthetic receiver. No Kafka, Redis, cluster, paid inference, billing setup, managed dependencies, external webhooks or live bookings. Optional local Compose requires a justification and native fallback.
- Python type hints, small domain functions, Pydantic boundaries, explicit SQLAlchemy 2 transactions, Alembic revisions, UTC instants, integer counts and stable IDs. Use parameterized SQL. React strict TypeScript, accessible semantic components and typed OpenAPI contracts. Lock dependencies. Avoid broad exceptions, duplicate state machines and speculative abstractions. Format and lint before commit. Record alternatives, resource impact and scaling boundaries in decisions.
- No 202 before event and jobs commit. Scope every ID by tenant. No network inside a DB transaction. Expiring fenced leases guard state writes only. Durable receiver receipt and reservation commit together. Never promise universal exactly-once delivery. Never treat dead letters as proof of non-delivery. Prove failure behavior using real PostgreSQL and controlled local peers.
- Loopback only, synthetic data, no secrets in tracked files, logs, screenshots, fixtures or prompts. Disable the lab by default. Apply authorization at the server. Prefer fixed destinations over arbitrary URLs. Do not change global security settings. No destructive resets, irreversible migrations on valued data, publication, licensing decisions, or changes to unrelated resources without specific authority.
- Test first for invariants and bugs. Run focused tests during changes, relevant integration and UI tests per vertical slice, full regression at reliability, release and final gates. Record failures, skips and unavailable checks explicitly. Never replace real database evidence with mocks. No false benchmarks, fabricated histories or fake UI data.

## Persistence, privacy and Git

Before the first commit, protect .env files except .env.example, credentials, private keys, raw runs, local DB files, captures, virtual environments, dependency trees, logs, .private/, .project/private/ and docs/interview-preparation/ in .gitignore. Keep operational .project records sanitized and tracked for cross-device recovery. Keep private narratives and personal notes in ignored local storage with a user-controlled private backup. Never depend on ignored files for public build or normal tests. Audit full history before any publication. A private repository alone does not make secrets safe.

Save after each independently checkable change. Checkpoint before migrations, long runs and refactors. Update TASKS, CURRENT_STATE and NEXT_SESSION together using complete temporary files and atomic replacement per file. Use the same checkpoint ID and UTC time to detect a torn update. Append meaningful SESSION_LOG entries, refresh test and benchmark status, bugs, decisions, user actions, history and changelog as relevant. Maintain a short next command even mid-task. A crash may predate the latest checkpoint. Git and real checks arbitrate. Never commit an invented future hash. Cite the previous code commit in the next evidence entry or use a run manifest with tree hash and dirty flag.

Task states are TODO, IN_PROGRESS, BLOCKED, IMPLEMENTED, TESTED, VERIFIED and DEFERRED. TESTED means executed with results recorded, possibly failed. VERIFIED requires all acceptance evidence on applicable code. Reopen on regression. A deferral requires reason and revisit condition and cannot satisfy a mandatory gate. Use one active implementation task. Record new work as uniquely numbered children with dependencies, paths, checks and remaining work.

Inspect the staged diff, use explicit path staging and Conventional Commits. Make small logical commits after verified milestones. A clearly marked work-in-progress checkpoint may preserve interrupted work on a private branch and never counts as passing. Create only a private RelayLedger remote on the confirmed account when authorized and authenticated. Verify visibility and remote identity before first push. Push safe verified changes regularly when permitted. Never force-push, rewrite shared history, publish Pages, create public releases or open the repo without explicit confirmation. Keep workflows dormant until zero-billing controls are verified. Continue locally if unavailable.

## Reporting and gates

Use targeted searches and short outputs. Do not paste whole files, re-explain the plan, fetch unchanged references or rerun expensive identical checks without cause. Report briefly in this format.

    Phase:
    Completed:
    Currently working on:
    Verification:
    Blockers:
    Next action:

When human input is necessary create an entry in .project/USER_ACTIONS.md and send the same instructions with the shell, exact safe commands and expected success. Never request credentials in chat.

Maintain distinct implementation, automation, user acceptance and documentation gates. A blocked requirement stays open. Require clean install, working integrated product, real recovery evidence, all relevant tests, verified reference comparison, release checks, documentation and private Git status. Hand the owner a Windows acceptance checklist. Only explicit owner confirmation for the tested revision unlocks phase 17. Keep concise private teaching notes during development. Once confirmed, complete all teaching files and audit them against the code. Report residual risks. No invented percentages, universal guarantees or unsupported claims of production readiness.
