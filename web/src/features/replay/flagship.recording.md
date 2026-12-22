# Recorded synthetic run

- Run reference — run-e639535f16e0
- Scenario — lost_ack
- Seed — 41
- Status — completed
- Source revision — b1de075dfc62c840d9df9590399fd6c82f5247dd (dirty: True)
- Source manifest SHA-256 — cf5258f095c94efe2196a7f7642087a2a6c0b1dfb515772a98204eb59aede745
- Source report SHA-256 — 2f56242bd5387e851a6ef4a95b15034622c7d87c0202c79632c547309ad6743b
- Recording SHA-256 — 63df1b563e53c033821f5b3d017c54a61ad72b3463e04414d91885fc1ca8faa0
- Observed final totals — 1 events, 2 claims, 1 delivered, 1 reservations

## Recorded observations

1. +0 ms • sender • **Producer submitted** — event-b166509a8bea
2. +423 ms • sender • **Acceptance committed** — 1 delivery job committed with the event
3. +3679 ms • sender • **Worker claimed** — Durable fenced claim
   - Generation 1, attempt 1
4. +3950 ms • receiver • **Booking committed** — Receipt and reservation committed together
   - Receipt reference — receipt-48395f806119
5. +4189 ms • receiver • **Committed reply dropped** — Proxy closed downstream without success bytes
   - Receipt reference — receipt-48395f806119
6. +4200 ms • sender • **Delivery uncertain** — transient
   - Generation 1, attempt 1
7. +4200 ms • sender • **Retry durably scheduled** — Retry uses the same event identity and fresh signature
   - Generation 2, attempt 2
   - Retry due at +4478 ms
8. +4611 ms • receiver • **Duplicate recognized** — Independent receiver journal identifies the repeated request
   - Receipt reference — receipt-48395f806119
9. +4621 ms • receiver • **Original receipt returned** — Proxy observed a valid repeated upstream receipt
   - Receipt reference — receipt-48395f806119
10. +4630 ms • sender • **Fenced success recorded** — Sender committed successful receipt against current generation

- Receipt reference — receipt-48395f806119
- Generation 2, attempt 2

11. +4693 ms • receiver • **Independent reconciliation** — 1 committed reservation; 2 claims
