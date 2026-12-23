# Limitations and release exceptions

The private local release candidate has verified implementation and native recovery evidence. Owner acceptance and final frozen-candidate verification remain open.

| ID | Affected guarantee or feature | Observed limitation | Scope and severity | Workaround | Evidence | Owner | Revisit trigger | Blocks gate |
|---|---|---|---|---|---|---|---|---|
| L-01 | Delivery and ordering | Bounded retry budget, unordered work, a dead letter can still have an independent effect, identity and receipt retention required | Design boundary | Inspect receiver evidence and use authorized replay | [State model](../docs/architecture/states.md) | Maintainer | Contract changes | No |
| L-02 | Capacity and latency | Reference candidate paired median P95 +24.52%; stress driver missed requested arrival rate | Measured, moderate | Retain timing caveats, rerun matched workloads before performance claims | [Analysis](../docs/benchmarks/analysis.md) | Maintainer | Hot-path changes or target capacity change | No |
| L-03 | Availability | Sender and receiver use one local host with separate roles and schema commits | Design boundary | Local backup, lease recovery and native restart | [Deployment](../docs/development/deployment.md) | Maintainer | New deployment architecture | No |
| L-04 | Release rollback | Rehearsed transactional restoration at the same schema head; incompatible future migrations need their own restore rehearsal | Operational boundary | Back up, restore to disposable target and validate before replacing owner state | [Recovery](../docs/development/deployment.md) | Maintainer | Schema or locked runtime changes | No |
| L-05 | Remote CI | Manual workflow is recognized but both jobs are deliberately dormant, no runner enrolled and no remote runs | Budget constraint | Equivalent local pipeline and private Git sync | [CI](../docs/development/ci.md) | Owner | Explicit zero-cost runner authorization | No, local gate applies |
| L-06 | Git metadata | One distinct non-noreply commit author address in reachable private history | Privacy review before future publication | Keep repository private, review metadata before publication | RL-15-03 history audit | Owner | Explicit future publication decision | No |
| L-07 | Release acceptance | Owner walkthrough has not yet been explicitly accepted | Required owner gate | Run the Phase 16 acceptance checklist | RL-16-02 and RL-16-03 | Owner | Explicit confirmation for frozen revision | Yes, owner acceptance |
