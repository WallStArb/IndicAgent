---
objective: O1
gate: "todo 457 lands"
priority: P2
filed: 2026-12-19
source: owner via chief 2026-12-19 ("lift the auction-to-auction hold test into the idea lane now"); lead brief; todo 457 and 460
claimable: false
---

# Auction-to-auction hold: register and run the open-to-close hold of family 1

## What

The preregistration draft is `docs/plans/archive/2026-12-19-auction-to-auction-hold-prereg-draft.md`: step 1 checks on the Massive tapes whether the stored 09:30 open and the close are auction prints; step 2 is the opening-slot hold to the close (keep 0.1, members `same_slot_mean5` and `same_slot_mean20`), 2 series on the 233 names, then the 201-name replication, then the forward span once. Todo 457 (deferred) carries the construction (slot-subset trade mask and `keep` gate through the runner) this needs; this todo carries the register-and-run order.

## Step 1 result

Read (2026-12): in cell C the stored 15m open sits 5.5 bp on average from the opening cross, the open-gap tail is
broad, and the median gaps sum to 1.80 bp, under the 2.0 bp stop. The counted restatement at the cross (looks 4 plus 2,
exit on the 1d close, 32 sessions) is drafted and waits for todo 457 (slot-subset mask, keep gate, per-session
weights). Earlier opening-slot figures are not tradeable numbers until restated. The restatement is parked and 2026
stays unseen (owner 2026-12-22, `STATE.md`): no look on 2026 data.

## Steps

- [ ] Lead declares the two design values (restatement trigger X, replication fraction) and the auction-cost assumption.
- [ ] Step 1 on the tape slice, read-only, no curve.
- [ ] Construction lands in its key-move batch (todo 457, 442); closure list checked at landing.
- [ ] Ledger entry declaring the looks, then one run on the 233 names, then the replication, then the forward span once.

## Boundaries

Not claimable until the heavy order frees and the construction batch lands. No curve is read before the ledger entry.
