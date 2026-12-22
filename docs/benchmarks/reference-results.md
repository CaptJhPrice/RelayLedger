# Reference evaluation results

Three independently verified matched pairs, seeds 41–43. Each lane submitted 10,000 requests containing 9,000 distinct identities. Every lane accepted and delivered all 9,000 jobs with zero missing identities, dead jobs, or pending jobs. The naive receiver produced 1,324 extra effects in total. RelayLedger produced zero extra effects across 27,000 expected identities.

| Seed | Lane | Realized drops | Extra effects | Claims | Elapsed (s) | Jobs/s | P50 (ms) | P95 (ms) | P99 (ms) | Peak backlog | Peak app RSS (MiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 41 | baseline | 489 | 489 | 9489 | 500.52 | 17.981 | 189.29 | 926.81 | 1324.04 | 28 | 503.3 |
| 41 | candidate | 489 | 0 | 9489 | 501.06 | 17.962 | 166.90 | 673.44 | 1013.13 | 22 | 508.4 |
| 42 | baseline | 413 | 413 | 9413 | 500.51 | 17.982 | 137.61 | 358.33 | 719.84 | 15 | 534.2 |
| 42 | candidate | 413 | 0 | 9413 | 500.52 | 17.981 | 141.43 | 446.19 | 836.65 | 23 | 536.3 |
| 43 | baseline | 422 | 422 | 9422 | 500.27 | 17.990 | 132.83 | 377.67 | 696.01 | 13 | 554.5 |
| 43 | candidate | 422 | 0 | 9422 | 500.27 | 17.990 | 146.80 | 595.95 | 1205.20 | 31 | 560.0 |

## Variability

| Metric | Baseline median (range) | Candidate median (range) |
|---|---:|---:|
| Throughput (jobs/s) | 17.98 (17.98–17.99) | 17.98 (17.96–17.99) |
| Delivery P50 (ms) | 137.61 (132.83–189.29) | 146.80 (141.43–166.90) |
| Delivery P95 (ms) | 377.67 (358.33–926.81) | 595.95 (446.19–673.44) |
| Delivery P99 (ms) | 719.84 (696.01–1324.04) | 1013.13 (836.65–1205.20) |

| Seed | Paired throughput change | Paired P95 change |
|---|---:|---:|
| 41 | -0.108% | -27.34% |
| 42 | -0.001% | +24.52% |
| 43 | -0.001% | +57.80% |

Median paired P95 change is +24.52%, above the 15% review threshold. The candidate has higher upstream HTTP P95 in every pair, while claim P95 and pool checkout P95 remain close. Seed 41 has greater host CPU load and reverses the P95 direction. These observations identify transport/receiver and host variability for RL-13-03 examination. They do not establish a causal performance regression or statistical significance.

## Provenance and retained evidence

- Seed 41, pair 89c04e26-8e32-47eb-874d-42dd6957df25, report SHA-256 f38d87b0d64133bfbafec7cabb4b09536c06f89b4551fa411e7f85b8e38c1a73.
  - baseline: run 442d67ee-983a-4e43-b682-28ffbb0831cd, host CPU 41.88%, driver CPU 4.63%, blocked sessions peak 3, power balanced, plugged in True.
  - candidate: run ba88298d-e376-40fb-b0ad-0171c0a76d12, host CPU 36.49%, driver CPU 4.43%, blocked sessions peak 4, power balanced, plugged in True.
- Seed 42, pair 25e03d4d-29d1-4954-8a01-599d4a88a6af, report SHA-256 104f32d49d10f86009bd156c7e09b98a87d3885d53f66e712fa7e954e08afaf4.
  - baseline: run c3a64619-8d75-4ceb-9aed-81afe4b03414, host CPU 27.81%, driver CPU 3.99%, blocked sessions peak 5, power balanced, plugged in True.
  - candidate: run 31f060fb-fdfd-4935-827c-be3a4cd53d25, host CPU 28.21%, driver CPU 4.00%, blocked sessions peak 4, power balanced, plugged in True.
- Seed 43, pair 0ada7f45-e7ea-4201-a04d-536c86cb0f88, report SHA-256 fad53f14e0aaa09447218cb4250d2ef21713d50d0c9cf7467dc348d824b50c8b.
  - baseline: run 42bb86d8-bb8b-4e1f-883d-d1106886b8f4, host CPU 26.53%, driver CPU 3.98%, blocked sessions peak 2, power balanced, plugged in True.
  - candidate: run f7fc8db2-8ce5-4d4e-9af6-2acef2e511f7, host CPU 30.26%, driver CPU 4.15%, blocked sessions peak 3, power balanced, plugged in True.

All runs report revision 0bfd465. Seeds 42 and 43 used the clean tree. Replacement seed 41 used that same code revision with only tracking documents dirty (P12-011). Thermal readings were unavailable. The first seed 41 pair 5a228cfd-d25f-4a4d-b90a-5e9b98e06293 is retained as failed: one baseline producer ReadError, one missing identity and 488 of 489 realized losses. No measurement was amended. The replacement repeated the original same-seed schedule with fresh isolated namespaces. The selected sequence preserves the declared lane orders.

Raw manifests, CSV snapshots, reports and hashes are retained locally in runs/evaluation. Independently recomputing and comparing each selected report against the database succeeded.
