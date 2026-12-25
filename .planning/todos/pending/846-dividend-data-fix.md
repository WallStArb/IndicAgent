---
objective: O1
status: pending
priority: P0
filed: 2026-12-24
source: owner 2026-12-24, typed in the lead window ("We also need to fix/correct our dividend data if you are planning to use it as a feature"); docs/plans/2026-12-24-dividend-data-fix.md
claimable: false
---

# Dividend data: option A for 442, then the repair

## Why

Dividends are known for every member-month of live names and 47% of names marked inactive; renamed companies lose
dividends and some are given to the wrong company. The owner ruled out buying a source and chose option A for 442. The
free mapping fix (steps 1 and 2) proceeds under any option; it is built and not loaded. The zero-coverage rule and the
rebuild follow the 442 read. Defects, frozen thresholds and remaining steps:
[the plan](../../../docs/plans/2026-12-24-dividend-data-fix.md).

## Before 442 (T2 of [the sequence](../../../docs/plans/2026-12-05-path-to-first-frozen-book.md))

Landed 2026-12-25 (ledger 2026-12-25a).

- [x] Keep a split at a dividend declared after its ex-date when it is above `suspect_yield`.
- [x] Drop `dividend_yield` (all missing, not counted toward `min_members`; 198 informative of 199 certified).
- [ ] Opus review, `tools/gate.py` and E17 key `fc1ee3ddb8ed` done; StepM pin to re-measure after 820.
- [x] Ledger entry 2026-12-25a.

- [ ] Open: load the mapped events before 442 (T7)? Option A still applies recorded dividends, so wrong-owner events and
      dividends lost on rename reach its returns. It needs the owner's yes to the delete and a lead ruling, because the plan
      says to stop when step 4 fails and step 4 has not been scored. Recommendation: do not hold 442 for it. The v2 dry run
      recovers 3,545 of 466,133 events (0.8%).

`d748d7092` (the coverage denominator) and its bind-rule patch only rescued `dividend_yield`'s coverage floor, so they are
not needed once it is dropped.

## T7, 2026-12-25: full v2 load stopped, narrow load proposed

Owner ruling relayed by the chief 2026-12-25 05:25 EST, exact: "1 yes", to "Replace the wrong dividend records with the
corrected ones before 442? The wrong and halved rows are saved first, then deleted." (about 3 h, recovers about 0.8%,
removes ones credited to the wrong company, undone from the saved copy, does not start the test). That step only; the
hold is unchanged. Lead ruling: load by company (rule v2) with no zero-coverage claims, without step 4.

Read-only diff before any write: the full v2 load would remove 9,919 stored events (8,744 of undecided owner, not proven
wrong) and cut dividends applied to members from 134,759 to 130,470 sessions, so it was not run.

Owner ruling 2026-12-25 06:46 EST, relayed by the chief through the lead, exact: "yes and no", answering (1) "Load the
corrected dividends before 442?" (yes: 117 halved amounts and about 3,000 missing dividends, no other deletes, old
amounts saved, does not start the test) and (2) "Also delete 195 records that may belong to the wrong company?" (no: they
stay, and 442's record notes them). Ledger 2026-12-25c.

- [x] Narrow load applied 2026-12-25 (476,052 events, second pass no change, export hashes verified).
- [ ] Opus re-review of the tool and result before 442's final dry S0, with a check of the inserts at or below 0.10 for
  wrong-owner records (the `MCHB` shape: a ticker reused, or a renamed company).
- [x] 23 wrong inserts (`MCHB`, `GOLD~05ZVDK48`) withdrawn; undecided ones disclosed (ledger 2026-12-25c).
- [ ] Opus review 2026-12-25: not safe for the final dry S0. 130 inserted events on 13 names belong to other companies
  (102 applied to members, all at or below 0.10): `TCB` 49, `BBT` 29, `ASD` 12, `MSML` 11, `SKH` 7, `ROV` 5, `FLG` 5,
  `AHRT` 4, `WLP~1156039` 2, `ETD` 2, `HLS` 1, `CHAI` 1, `GKK` 1, `TCP~0JS03C34` 1. Cause:
  `massive_dividends_v2.py:249-254` raises no doubt when nobody holds the ticker that day. Lead ruling 2026-12-25 (as
  for the 23): withdraw them (our own inserts; no pre-existing row), after the running rehearsal exits, then correct
  ledger 25c, and rehearse again before the counted run. Rows: `logs/lead/846-opus-review-1225/` on ubuntu1.
- [ ] Rule `BN~00C9KL89` 2007-07-30 (1.00 special with no price drop) and `CAMT` 2024-04-03 (likely counted twice).
- [ ] Disclose pre-existing rows too: `TNL` 13, `GCI` 4, `TCF~814184` 8; 4,673 undecided-owner rows applied to members.
- [ ] Fix the v2 rule before plan step 5, or a later load re-inserts these rows.
- [ ] Stored feature `dividend_yield` stays on the old events until plan step 6.

## After the 442 read

- [ ] Steps 4 to 7 of the plan, thresholds unchanged. Before the held-out read: the frozen rule with its sources, and the
      lead's written V4 ruling on the odd-half names already seen (the plan's addendum).
- [ ] Before the rebuild, any proof that needs the old corpus; after it, a new Arm 1 source
      ([746](746-determinism-proof-for-research-edits-after-the-frozen-verdict-void.md)).

The writer refactor is deferred
[504](../deferred/504-dividend-event-writer-source-registry-and-per-symbol-failure-policy.md), not this.

## Owner ruling 2026-12-24: no purchase

Relayed by the chief (about 17:05 EST), to "Should we buy dividend data from a company called Sharadar?": "no". Pushback
quoted before it: "dividend info isnt thatvcritcal", "by the time they are delisted they likely wouldnt have been paying
dividebds". No loosening of the 95% bar or any pass rule was approved.

## Owner ruling 2026-12-24: option A for 442

Owner ruling 2026-12-24 about 17:02 EST, relayed by the chief, exact: "id do A", answering "Go with A?" after this step
was described: where no dividend is on record, 442 uses the price change alone and keeps the company, and the dividend
yield feature is dropped; a missed dividend looks like a small loss, unmeasured on delisted names; the 2026-12-22 hold
still applies. Scope: 442 only; not a hold lift, not a change to the 95% bar for anything else. A large dead-name bound
goes back to the owner before anything counted runs. The ledger entry is filed with the implementation.

## Option A error bound, 2026-12-24 (even half, unreviewed)

`data/dividend_scoring_20261224/option_a_bound.json`. Missed yield in years with no listed dividend, company stocks, 2009 on:
dead 64 bp per name-year (95% upper 96), live 10 (13). Dead, silent and unmeasured cells are 17.5% of member cells.
Worst case by assumption, not measurement: about 190 bp a year tilt against dead names. Lead reading: the measured gap
(about 0.5% a year) is modest; the worst case is not negligible. Disclose both in the ledger entry; told to the owner
before anything counted.

Owner 2026-12-24, relayed by the chief, exact: "wevwill nevervrealistically fill the data gap so thats not an option".
A stands; do not plan on filling the gap (no source, no SEC-filing fill). The 0.5% to 1.9% a year tilt range against
dead names is written beside the 442 result. No other pass rule changes.

## Done when

The option A entry is filed and 442 runs on it; then step 7 passes, or a failed test is recorded and the affected cells
stay unknown with the survivor-conditioned label.
