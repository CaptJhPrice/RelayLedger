# State and transaction contract

| Transition | Actor and predicate | Atomic changes and rollback |
|---|---|---|
| absent → ready | API, authenticated nonce, valid new event, active route, quota | Event, all jobs and journal commit together or none; duplicate equal digest creates no job |
| ready/retry_wait → leased | Worker with free slot, due job and permitted tenant; lock SKIP LOCKED | Generation++, cycle/total attempts++, owner, expiry, attempt and journal; rollback claim leaves due state |
| leased → delivered | Current boot ID and generation, unexpired lease at actual DB time, valid receipt | Store receipt, finish attempt, release permits, journal; failed predicate writes no authoritative row |
| leased → retry_wait | Current fence; transient observation within budget and horizon, or reaper with expired lease | Finish attempt with class/unknown, clear lease, schedule backoff, release permits; rollback leaves leased for reaper |
| leased → dead | Current fence permanent error or exhausted budget, or expired reaper when exhausted | Clear lease, finish attempt and quarantine reason; DLQ remains durable job |
| dead → ready | Operator, exact expected version, new command ID/digest, authorized route | Audit actor/reason, increment cycle, reset cycle attempts, preserve total/generation; stale or different command conflict |
| leased → leased | No ordinary renewal in initial policy | No mutation |
| delivered → any | No ordinary transition | Reject |
| stale response | Worker no longer owns unexpired fence | Append separate late observation; authoritative state unchanged |

Transport timeout, lease expiry and dead state may leave receiver outcome unknown. Attempt count tracks durable claims; dispatch marker records intent separately. Event state is derived across jobs including partial delivery. Claims/finish/reclaim use consistent tenant-before-job lock order. Stop drains new claims first, lets outstanding unresolved claims expire and relies on reaper.
