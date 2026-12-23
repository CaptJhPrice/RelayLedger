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

- P12-011 initial reference pairs: seed 42 and 43 verified; seed 41 pair 5a228cfd-d25f-4a4d-b90a-5e9b98e06293 failed baseline with one producer HTTP ReadError at ordinal 3410, 8999 accepted, 1 missing, 488 realized of 489 assigned; candidate passed. Preserve raw evidence, repeat fresh matched pair. No inference on cause beyond observed ReadError.

- P12-012: verified three complete pairs, replacement seed 41 plus seeds 42/43. 27,000 accepted and delivered each variant, realized drops 489/413/422; baseline 1,324 extra effects, candidate zero; zero missing and pending. Pair IDs and digests, per-run metrics, medians/ranges and latency review in docs/benchmarks/reference-results.md. All three independent verifier invocations exit 0. Initial failed seed 41 retained; P95 paired median +24.52% flagged for RL-13-03 investigation.

- P13-008: one/two-worker bounded stress pairs 88308c78-6dc4-4723-b389-072c15c78524 and 2661ab4f-75ec-40c0-ae30-b2e9fa1a432c independently verified, 90 delivered each, 7 extra baseline and 0 candidate, no missing/pending. Controlled cancellation 826fbe62-8170-41a1-9d9f-8d38b19aeb04 incomplete/unverified, isolated disabled tenant, lock released. Measured fairness, plans, variability and limit disposition in docs/benchmarks/analysis.md.

- P16-002 frozen candidate fdffe5d: 3 reference pairs and 2 stress pairs independently recomputed and verified again by the final single-invocation check. Captured source revisions and results retained. No changed workload, receiver/sender hot path or metric semantics affecting reference correctness evidence; measured latency limitation remains recorded.
