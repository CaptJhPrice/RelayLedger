# Case study: the booking that committed before its reply was lost

A sender cannot infer whether a request produced a business effect when its reply disappears. In the lost-acknowledgment scenario, the booking receiver commits a reservation, the controlled proxy drops the success response, and the worker records uncertainty. A retry uses the same logical identity with a fresh signature and lease generation. The receiver returns the stored receipt and the current worker records fenced success.

![Actual comparison showing two receipts from the naive lane and one stored receipt from RelayLedger](../assets/compare.png)

The screenshot records a verified smoke pair with a dirty-build label. Two transport claims produced two effects in the naive lane and one in the candidate for the highlighted identity. Across that pair, 90 unique identities were accepted and delivered per lane, with four extra effects in the baseline and zero in the candidate. All identifiers are synthetic.

## Reference evaluation

Three matched reference pairs supplied 27,000 unique identities to each receiver, including 1,324 realized reply losses. Independent sender and sink reconciliation found 1,324 extra baseline effects and zero candidate extra effects. Every selected run delivered all expected identities. These are measured local outcomes with pinned workloads and retained raw evidence. [Reference results](../benchmarks/reference-results.md).

The Ryzen 5 3550H laptop sustained about 18 delivered jobs/s in the reference preset. The candidate's paired median P95 deterioration was +24.52%. Controlled stress demonstrated queue accumulation, lower observed input rate than configured target, bounded completion and scoped cancellation. The equal-weight queue-only fairness fixture measured Jain 1.0 in both one- and two-worker cases. These findings bound interpretation of the reference results. [Analysis and limitations](../benchmarks/analysis.md).

## Reproduce

1. Follow the [native setup](../development/windows.md).
2. Open the [offline replay](recorded-replay.md) and step through the eleven recorded observations.
3. Run `tools/rl.py demo lost-ack` with the workspace virtual environment for a live controlled run.
4. Run `tools/rl.py bench --preset smoke --paired` and inspect the actual reports in Benchmarks and Compare.

The recorded replay includes the actual source report digests and immutable aliased observations. It does not connect to the application API or modify receiver business state. A complete reference evaluation is substantially longer than the smoke demonstration. The receiver is cooperative, leases are local, retries are bounded and the experiment does not establish universal exactly-once delivery, distributed availability or production capacity.

The application, release packages and demonstration assets remain private. Publication and any future deployment require separate owner approval.
