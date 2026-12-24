---
objective: O1
status: pending
priority: P0
filed: 2026-12-24
source: owner 2026-12-24, typed in the lead window ("We also need to fix/correct our dividend data if you are planning to use it as a feature"); docs/plans/2026-12-24-dividend-data-fix.md
claimable: false
---

# Fix the dividend data before the 442 book runs

## Why

Dividends are known for every member-month of live names and 47% of names marked inactive, so the panel is conditioned
on survival; renamed companies lose dividends and some are given to the wrong company. The dry S0 refused on
`dividend_yield` coverage. 442 is held until this is done. Specification, validation thresholds (fixed before any test
read) and the rule: [the plan](../../../docs/plans/2026-12-24-dividend-data-fix.md).

## Steps

- [x] 1 and 2. Mapping by company and coverage rule v2 behind `--massive-rule v2`; migration 696 is in the tree (landed
      886c9ad1f and 40dde481d).
- [ ] Apply migration 696 before the step 5 load.
- [ ] 3. Second source and Yahoo pull, files only. Alpaca probed 2026-12-24 (`logs/lead/alpaca-dividend-probe-1224.md`):
      no cash dividend before 2016, a second source from 2016 for US-dollar payers, 42% of the uncovered
      member-months are earlier.
- [ ] Source decision: take the V5 ceiling; under 95% known, put the pre-2016 source question to the owner with priced
      vendors.
- [ ] Before the held-out read: the frozen rule including its sources, and the lead's written V4 ruling on the odd-half
      names already seen (the plan's addendum).
- [ ] 4. Score V1 to V5 from files on the odd half and the fresh sample, once. Stop if they fail.
- [ ] 5. Save the old rows, delete the wrong-owner and halved ones, load events, coverage and gaps. The delete needs the
      owner's yes.
- [ ] 6. Before any rebuild: add dividend facts to the unit digest, or the rebuild treats every unit as done and keeps
      the old feature with no error. Give the kernel the panel's 10% rule. Then rebuild the 1d features without
      running `ic_measure` (a counted read; the hold stands).
- [ ] 7. V6, V7, dry S0, book smoke, memory check.

## Around the steps

- [ ] Any proof that needs the old corpus (Arm 1 replay) runs before the rebuild; after it Arm 1 should stop matching
      for `dividend_yield`.
- [ ] Name a new Arm 1 source from a record made after the rebuild ([746](746-determinism-proof-for-research-edits-after-the-frozen-verdict-void.md)).
- [ ] Decide whether `d748d7092` (the coverage denominator, `wip/442-coverage-denominator`) stays. Part C waits for this,
      since dropping it changes the StepM pin.
- [ ] Re-measure the shares in [442](442-attempt1-single-family-and-pod-books-e17-memory-rule.md) on the corrected panel,
      with memory and the ridge floor.

Changes to the 442 panel or canonical data that should ride this rebuild follow the landing window rule in
`PRIORITIES.md`. The writer refactor is deferred
[504](../deferred/504-dividend-event-writer-source-registry-and-per-symbol-failure-policy.md), not this.

## Done when

Step 7 passes, or a failed test is recorded and the affected cells stay unknown with the survivor-conditioned label.

## Even-half ceiling, 2026-12-24 (preliminary, review and one recomputation pending)

`wip/dividend-scoring` 7913226aa. No group passes V2 on data held, so the held-out half stays unread. V5 needs 95% known;
even half, best combination of held sources plus Alpaca 93.5% (dead 80.3%, live 100%; opus review, 2026-12-24). A new source must give each name's tracked span and
likely covers 2016 on as well. Results: `data/dividend_scoring_20261224/results_even.json`. Sharadar is the first vendor to
check (published price 39 USD a month, history from 1998).

## Source decision, asked of the owner 2026-12-24

`wip/dividend-scoring` c80e23ddd (its last two commits still owe `/review` and `/simplify`). Sharadar is worth a paid
test, not yet accepted: tracked dividend dates per name and completeness on dead names are unproven, and the free sample
cannot test them. Vendor terms as read: personal use; a hosted AI may see limited excerpts only (process with local
code); files may be kept after cancelling only after an annual plan or twelve monthly payments, else deleted within 30
days. Ask: one month (39 USD) as a test on even-half names; on a pass, the annual plan (299 USD), so raw files stay.

## Owner ruling 2026-12-24: no purchase

Relayed by the chief (about 17:05 EST), to "Should we buy dividend data from a company called Sharadar?": "no". Pushback
quoted before it: "dividend info isnt thatvcritcal", "by the time they are delisted they likely wouldnt have been paying
dividebds". No loosening of the 95% bar or any pass rule was approved.

Options sent for the owner, none enacted, each changes the written rule: A (lead recommends) price-only return where no
source shows a dividend, `dividend_yield` dropped, after a no-results bound on the error for dead names; B no dividends
for anyone; C SEC filings as proof of no payment (2009 on); D names alive today only (advised against). The free mapping
fix (steps 1 and 2) proceeds under any of them.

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
