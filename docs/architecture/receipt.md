# Independent receipt experiment

The receiver uses its restricted sink role and separate schema. Event identity is tenant, logical consumer, producer and immutable external event ID. The separate business uniqueness is tenant, consumer and booking reference. Receipt, reservation, nonce and observation commit within one receiver transaction. The deterministic successful response is persisted and returned byte-for-byte when the same digest is redelivered.

The experiment in tests/receiver/test_lost_result.py starts a real loopback receiver in a managed child process. It sends signed bytes over a TCP socket without reading the response, waits for an independent evaluator connection to observe the committed receipt and reservation, then discards the first response by closing the socket. It sends original bytes with a fresh signed nonce over HTTPX, checks the stored receipt response, independently verifies one reservation and two observations (new, duplicate), then stops the owned process. It uses the test profile and a uniquely named synthetic identity.

```powershell
.\.venv\Scripts\python.exe tools/rl.py check RL-04-03
```

The receiver cannot know whether a sender observed the reply. A sender timeout cannot establish whether the booking was performed. The recovered receipt provides proof within the receiver database and retention boundary; it cannot provide an unconditional guarantee for external systems.
