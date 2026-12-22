# Evaluation method

Each paired workload has an immutable SHA-256 over its deterministic identities, exact-body digests, shuffled submission schedule, first-response-loss flags and bounded configuration. Both receiver lanes use the same sender, HTTP transport, lease and retry policy. Only the baseline receiver's business-effect deduplication differs. Each lane has a fresh owned tenant and fresh local signing keys inside its dedicated baseline or candidate database. The warmup uses a separate tenant. Completed and failed namespaces are retained for verification and disabled after the run; historical rows may affect cache and index behavior across repetitions.

The default reference workload comprises 10,000 requests and 9,000 distinct identities, with 1,000 exact repeats. It uses two worker processes with two slots each, 20 requests per second initial pacing, concurrency eight, 20 ms controlled delay outside the receiver transaction and a bounded 180 s drain. Assigned drops and realized commit-aware drops are separate counts. Raw directories retain partial observations and failure status.

Metrics use independent receiver effect rows. Extra effects sum the excess above one per expected identity. Missing identities are counted individually even when the total effect count equals the number of expected identities. Sender delivery requires an actual matching receiver receipt. Timing percentiles use nearest rank and identify their sample counts. Throughput spans the first scheduled submission to drain or cutoff. Queue and process measurements are sampled, with driver CPU including the local proxy and sampler. Pool checkout and complete claim timings have separate observed samples. Host power mode, plugged state and runtime settings are recorded when available. Thermal readings are unavailable in the native sampler.

The report builder checks immutable workload and source hashes, raw observations and the independent retained database rows, and recomputes JSON, metrics CSV, Markdown and paired deltas. Incompatible workload/build/host configurations are refused. Dirty builds are flagged. The separate regression artifact reports missing prior-release comparison explicitly. Primary healthy evaluation does not establish outage, crash, cross-tenant or fairness behavior. Those are verified in separate test and lab tasks.

In PowerShell from the repository root:

    .\.venv\Scripts\python.exe tools/rl.py bench --preset smoke --paired
    .\.venv\Scripts\python.exe -m tools.evaluation_report verify --pair-id 883b1a2c-0880-4fdf-a690-e18d55dfcf2e

The verified instrumented smoke pair has 90 expected identities and four realized drops per lane. Baseline has 94 independent effects and four extra; candidate has 90 and zero extra. Both have zero missing identities and 94 claims. The small smoke run checks wiring and reconciliation. Repeated reference results are required before interpreting performance variability.

The Benchmarks page reads actual local pair metadata, progress samples and sealed reports. Authenticated workspaces may inspect the aggregate synthetic reports. Launch and cancellation require the explicit dedicated lab profile, operator role and an owned process. One local lock prevents overlapping evaluations. The Compare route refuses wrong receiver variants and unmatched pair provenance. JSON and Markdown downloads come from the verified report. The static replay includes a sanitized paired smoke recording with its own digest.
