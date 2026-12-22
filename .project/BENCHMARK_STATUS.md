# Benchmark evidence

No runs yet. A configuration is not a result. Record interrupted, invalid and failed pairs too.

## Pair <ID>

- UTC, task, benchmark version, host summary, tool versions, revision and tree state
- Profiles and schema versions, seed, input and schedule digests, actual order, workers, pacing and deadlines
- Baseline and candidate run IDs, planned and realized counts, acceptance, pending and unexpected identities
- Correctness reconciliation, performance distribution, variability, resource peaks and fairness
- Raw evidence private paths, sanitized report link, digests, validator command and exit
- Comparability, outliers, exclusions, regressions and disposition
- Verdict, limitations and exact next invocation

- P12-005 smoke evidence: initial pair 1a9fcf8b-ac63-4f40-9cad-8d6ad77598a6 failed setup with InsufficientPrivilege before measured submission; raw partial retained. Repaired provenance read. Pair a53a11b2-8d75-441c-80e7-faeff15207d5 completed both; after adding timing instrumentation, matched pair 883b1a2c-0880-4fdf-a690-e18d55dfcf2e completed baseline c860a71f-4383-4cfc-960a-d2419edff8ce, candidate bde8a219-00ce-4d12-bb25-1ca9701c4571. Actual independent snapshots: 90 accepted, 94 claims, 4 injected losses per lane, 94 baseline effects versus 90 candidate. Metric validation pending RL-12-02. Raw runs/evaluation/ only. No reference run yet.

- P12-010 reference PREPARED, no measured reference results: seeds 41/42/43, planned assigned losses 489/413/422, workload digests d8383ca4b5d7d62f0aded37045dc88fff1bbcd31e5326899381f173348e1f59e / 6f1e6aa1dc96fd6a0c1c56ac93470ed575a0396c561f2e778071436c41f631d3 / 0024f4b8ccbf37711f57931e7f677e9d65c2f261d99f30909ce37c8fe42efb2f. Config 10000 submissions, 9000 unique, 2x2 workers, 20/s nominal, 8 producer concurrency, 20ms delay, 180s drain. Order baseline-candidate, candidate-baseline, baseline-candidate. Raw runs/evaluation/pairs and per-run files; exact invocation tools/rl.py bench --preset reference --paired --seeds 41 42 43. Do not run concurrent heavy suites. Preserve failed lanes and actual fault counts.
