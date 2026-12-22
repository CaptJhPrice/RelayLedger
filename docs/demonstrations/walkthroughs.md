# Demonstration walkthroughs

Use the [local replay and lab instructions](recorded-replay.md) to prepare. The short recording works from the static preview without the sender API. Longer live walkthroughs use an authenticated lab operator and actual owned local processes. Keep the recording available as a fallback if readiness or a controlled run fails.

## 30 seconds • the problem and independently observed effect

- 0–5 s. From the landing page choose Watch recorded run, or open the static replay page from the preview.
- 5–15 s. Choose Next through the submission, durable acceptance, claim, booking and dropped reply. Explain that an HTTP reply can disappear after a booking commits.
- 15–23 s. Advance to delivery uncertainty. Point at sender outcome Unknown and the independently observed receiver effect.
- 23–30 s. Resume at 4× or advance to reconciliation. Show the measured two claims, one reservation and identical receipt reference. This guarantee applies to the controlled receiver identity and atomic transaction boundary. External effect guarantees depend on the receiver.

Fallback — load the bundled Recorded synthetic run from the local static preview. Use Previous and Next if automatic playback is interrupted.

## 2 minutes • live sender and receiver tracks

- 0–25 s. Open Lab, choose lost ack, seed 41, and Start live run. Show the unique run identifier and live observation.
- 25–55 s. Inspect the sender and worker track and the proxy and receiver track. Locate Booking committed and Committed reply dropped. Explain why the sender records uncertainty.
- 55–85 s. Locate Retry durably scheduled, Duplicate recognized, Original receipt returned and Fenced success recorded. Point out the receipt reference shared across the facts.
- 85–120 s. Show Independent reconciliation and the actual claim and reservation counts. Open Recorded playback or export evidence. Once the evaluation comparison is verified, open the paired Compare view and show how the same sender with the naive receiver creates extra effects under dropped replies.

Fallback — select a completed owned run or the bundled recording. If comparative evidence is unavailable, identify the pending comparison and use the measured candidate history.

## 5 minutes • quarantine, recovery and investigation

- 0–60 s. In Lab select replay race and start. Observe actual failed attempts, quarantine, replay and reconciliation. The controlled run issues five 503 responses and one successful replacement cycle.
- 60–120 s. Open Events, search the run-specific event identifier shown in the journal, and open its detail. Show immutable event identity, hash, delivery job state and independent registered receipt.
- 120–185 s. Select Inspect attempts. Expand the last generation and inspect timestamps, ownership and outcomes. Use authoritative transitions to find the quarantine and replay; the job can disappear from the current dead-letter listing when replay succeeds.
- 185–240 s. Open Dead letters and explain its current-state semantics, operator reason and versioned replay command. An exhausted job can still have a receiver effect.
- 240–300 s. Open Overview, inspect the current queue, success denominator and timing sample count, then return to Lab's independent reconciliation.

Fallback — select the completed replay race run and use its recorded export. Use the flagship static recording for the receiver receipt explanation if the live service is unavailable.

## 15 minutes • architecture, fencing and measured evidence

- 0–180 s. Draw the producer → signed sender → durable jobs → worker → controlled receiver path. Mark the acceptance transaction and receipt/reservation transaction separately. External HTTP runs after claim commit.
- 180–360 s. Start lease expiry in Lab. Show the first claimant paused at the finalize barrier, replacement generation, then Stale ack rejected. Inspect independent reconciliation, including the single committed reservation.
- 360–540 s. Follow the run event into its attempts timeline. Compare generations, classification, late evidence and receipt identities. Explain why a lease protects authoritative writes but cannot stop a previously dispatched request.
- 540–720 s. Open Workers and Queues, discuss heartbeat freshness, lease expiration, due work, tenant scope and operator recovery. Use the completed replay race run if quarantine history is needed.
- 720–900 s. Open the evaluation report, compare compatible pairs using their workload hashes and fault schedule, and explain denominator, host effects and measurement limitations. This portion requires the verified Phase 12 reference results. If they are missing, state that explicitly and show the actual controlled scenario report. Discuss stronger assumptions such as durable idempotency at downstream effect boundaries.

Fallback — inspect the completed lease-expiry and replay-race recordings. The flagship static replay illustrates the uncertainty and receipt boundary without a running backend.

## Rehearsal evidence

The automated browser walkthroughs exercise the timed actions against the real local services and record monotonic elapsed times in the ignored runs/demonstrations/live-rehearsal.json file. The offline test performs the short walkthrough against the generated static replay with network access disabled after load. Phase 12 must complete the actual paired-comparison portions before final acceptance; no reference comparison is claimed here.

Observed automated action rehearsal times (including real run completion, excluding any presenter narration):

| Walkthrough | Observed time | Evidence |
| --- | ---: | --- |
| 30 seconds | 2.8 s (6.6 s with browser startup) | Static offline replay, sender unknown while receiver booking committed, digest check passed |
| 2 minutes | 14.25 s | Lost ACK run d0c2e4f3-dade-4cd7-b153-0f0e75d9575b, 2 claims, 1 reservation |
| 5 minutes | 19.42 s | Replay race run 7db1bf3f-3fe6-4b36-915c-9658cf0daaf1, 6 claims, 1 reservation |
| 15 minutes | 12.71 s | Lease expiry run 41cfcc4f-0d06-40fb-a2f7-dd2b56c3484b, 2 claims, 1 reservation |

Each live run's report was checked independently against the durable sender and receiver rows. The three live journeys passed in 54.7 seconds including browser startup. These are action rehearsal timings, not reported end-to-end performance or presenter speaking times.
