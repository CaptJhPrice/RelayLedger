# Capacity and contention review

## Bounded stress on the native host (RL-13-03)

Seed 71, smoke preset, 100 submissions (90 unique, 10 repeats), 7 assigned and realized reply losses, requested 50 submissions/s, fixed 100 ms proxy delay, 60 s drain ceiling, 2 slots per worker. One then two workers, sequential pairs. Source revision f4ec37e with only fairness test/tracking changes. All lanes independently recomputed from raw evidence and real DB snapshots: 90 delivered, no missing/dead/pending, 97 claims; baseline 7 extra effects and candidate zero. These are short deliberately saturated runs on the same Ryzen laptop, with no comparable capacity guarantee.

| Workers | Lane | Observed offered/s | Delivered/s | Delivery P95 ms | Receiver HTTP P95 ms | Claim P95 ms | Pool P95 ms | Peak due / leased | Peak blocked | Host CPU % |
|---:|---|---:|---:|---:|---:|---:|---:|---|---:|---:|
| 1 | Baseline | 40.46 | 9.76 | 6398.01 | 52.59 | 37 | 1 | 63 / 2 | 3 | 26.95 |
| 1 | Candidate | 37.48 | 8.56 | 8562.92 | 56.84 | 50 | 1 | 69 / 2 | 3 | 32.86 |
| 2 | Baseline | 36.16 | 13.82 | 3945.16 | 38.17 | 65 | 2 | 53 / 4 | 3 | 36.76 |
| 2 | Candidate | 31.37 | 12.96 | 3807.18 | 73.11 | 77 | 1 | 57 / 4 | 2 | 48.80 |

Total measured elapsed time was 9.22/10.52 s (one worker baseline/candidate) and 6.51/6.95 s (two); post-submission drain took 6.75/7.85 s and 3.75/3.76 s respectively. Two workers raised observed delivered throughput in both variants, with more claim contention and host load. Candidate peak RSS 384/480 MiB. Blocked samples 3/2 and 2/2 for baseline/candidate at one/two workers; no incomplete lane or persistent blocking. The driver could not achieve the requested arrival rate: candidate schedule drift P95 499/955 ms. The nominal rate is not measured sustained capacity. The workload's delay and four-slot ceiling bound concurrency; receiver transport timing includes commit, excludes injected proxy delay. Pool checkout remains 1–2 ms. No universal performance claim is supported.

Pair IDs and report SHA-256:

- One worker `88308c78-6dc4-4723-b389-072c15c78524`, `4a5a8afcc058927b0949d1802fc77d6a69fa22fc257ce0686b4d1f1afcc8549b`.
- Two workers `2661ab4f-75ec-40c0-ae30-b2e9fa1a432c`, `d9c7fc3e8974d6dee999548498bfe3f63034a188e1f9eb8b2f17899daf46362a`.

## Equal-weight queue fairness and plans

`tests/tenancy/test_fairness.py::test_saturated_equal_cost_claim_fairness` admits 60 jobs per tenant through the real acceptance transaction. One or two claim/finalize loops terminate 80 equal-cost jobs with a controlled permanent outcome and 10 ms simulated service. Both tenants stay eligible and backlogged throughout; no HTTP effect correctness is inferred from this queue-only fixture. The maximum inter-claim gap includes both endpoints of the common saturated interval.

| Workers | Claims A/B | Jain index | Maximum gap (s) | Claim P95 (ms) | Elapsed (s) | Empty claims | Remaining ready A/B |
|---:|---|---:|---:|---:|---:|---:|---|
| 1 | 40/40 | 1.0 | 0.204 | 20.87 | 3.09 | 0 | 20/20 |
| 2 | 40/40 | 1.0 | 0.222 | 41.72 | 2.34 | 0 | 20/20 |

The fixture records the actual SQL submitted by the claim entry point and applies `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` after the interval, while 40 ready jobs remain. Both plans took the same shape at the two measured contention levels. The scheduler uses a two-row sequential scan, nested loop, small sort and `LockRows`, and the due-job query uses the `jobs_due` partial index plus `LockRows`. The count of leases chose a sequential scan over 120 rows; the small synthetic table and low execution time do not justify adding an index. Existing `jobs_tenant_due` is available for tenant-scoped due selection. Observed execution times and shared buffer hits: tenant turn 0.207 ms/18 and 0.340 ms/26, due job 0.137 ms/8 and 0.433 ms/10; all had zero shared reads. These are warmed single-plan measurements after consumption, not concurrent query timings or evidence of behavior at millions of rows. End-to-end claim timing above includes transaction/pool and contention. Retain raw plan JSON locally in `runs/P13-fairness-plans.log`, SHA-256 `6EFA75B31624294AF6CBE3C467A85DB525A1E91FEB5A1DBF4E09FABBE57AF75F`.

## Guarded stress stop

A reference-sized run (10,000 scheduled inputs, 50/s, seed 73) was cancelled by its scoped marker after 198 submission observations. Pair `826fbe62-8170-41a1-9d9f-8d38b19aeb04`; lane `12f8e8ca-a36d-434b-a1af-65d6d01812c2`. It exited 1, incomplete/unverified, `cancel_requested`, after 6.85 s of measured time and 238 submission observations. Retained DB snapshot 237 committed events, 76 delivered, 158 ready, one retry-wait and two leases. The tenant was independently confirmed disabled, evaluation lock available, and no owned benchmark API/receiver/controller processes remained. Pending jobs and leases remain inspectable in the disabled synthetic namespace. No comparator was started and no aborted-run metrics are presented as a verified comparison.

## Reference latency disposition

Phase 12 median paired P95 deterioration +24.52% exceeds the declared 15% investigation threshold; see [reference results](reference-results.md). Receiver HTTP P95 baseline/candidate was 53.11/57.72, 45.44/51.64, 41.86/53.73 ms in seeds 41–43; claim P95 33/31, 29/28, 28/29 ms; pool P95 1 ms throughout. The candidate receiver performs idempotent durable receipt and reservation work, while the naive fixture deliberately does not deduplicate. These timing differences and changed host CPU and drift suggest receiver work and scheduler/host variability. The two saturated pairs had candidate-relative P95 directions +33.84% and -3.50%, despite higher candidate HTTP P95 in both. The available evidence cannot identify a causal defect or statistically significant regression. Preserve transactional correctness, retain the warning and compare future matched release workloads on this host. No speculative SQL or transaction optimization is justified by these measurements.
