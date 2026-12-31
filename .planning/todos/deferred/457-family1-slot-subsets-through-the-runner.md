---
objective: O1
claimable: false
gate: "the daily book first (todo 442 read, then todo 847 run or closed), and the owner's yes or no on the slot-subset pass rule, asked after the 442 read"
priority: P2
filed: 2026-09-29
source: family 1 iterations 1-3 (2026-09-29): exploration outside the runner
---

# Run the family 1 open and close slot subsets through the runner so they are counted

Absorbs 801.

## What it gets us

Family 1's opening and closing half hours, and the hold from the opening auction to the closing auction, become counted tests
instead of exploration. Iterations 2 and 3 ran outside the runner (`scripts/research/family1_slot_profile.py`,
`family1_conviction_gating.py`, `family1_liquid_close.py`): a per-slot split, the opening and closing slots alone (repeated on 201
names outside the original 233), a 30-cell conviction grid and a 32-cell liquid-close grid. Under E18 every real-vintage series a
person can see joins the selection universe, and these are not in it.

Cost is a promotion gate, not a discovery gate (E18). Measured cost: `docs/research/family1-spread-sample-2026-09-29.csv`. No family 1
`research_run` rows survive the reset.

## Order and gates

1. The daily book first (owner 2026-12-24: a daily book before any intraday work).
2. The owner's answer on the pass rule below, before any slot-subset battery runs. Held until the 442 read.
3. The code lands in the batch of [614](../pending/614-refactor-audit-2026-11-14.md), after the 442 read and its replay, never
   between Part C and the read, and before the intraday measure (the 824 part moves `ic_measure` keys).
4. Then the counted runs. The owner's hold of 2026-12-22 on charged attempts stands.

## The owner's question (loosens a pass rule; no owner yes, no ledger entry)

"judge each slot-subset configuration on its own 96 checks (16 gating cells x 2 members x 3 levels, bound quantile
1 - 0.01 / 96) instead of one joint bound at 1 - 0.01 / 33 over 672 checks: yes or no?" Computed at 1,000 simulations, not
measured: bounds go from 75 / 22 / 8 to 77 / 24 / 8; a configuration oversized by 6 percent passes with probability 0.66 instead of
0.44 (5.5 percent: 0.94 against 0.87); false failure of one sound configuration 0.0064 instead of 0.019, of any of seven 0.044
against 0.124. Scope is this battery only. Caveat to carry with the question: the figures treat checks as independent; shared
panels make them positively dependent, so real rates differ.

## Landing

Built, not landed: commit 9185d87c6 holds this todo and 824, with four review defects fixed and a fifth gap closed that no review
has seen. The commit stacked on it, 5488d753d, is rebuilt only on the owner's yes to the pass rule. On main today the runner has
no slot mask and no `keep` gate.

- [ ] An independent re-check of 9185d87c6.
- [ ] `tools/gate.py` on the final head with a new waiver string.
- [ ] What the branch must give the auction hold: a slot-subset trade mask (`trade_slots: [0]`) and the `keep` gate
      (`keep: 0.1`) as optional spec fields that stay out of the canonical form while unset; a horizon-26 open-to-close target on the
      15m panel from the S1 residual path with no raw fallback; per-session per-name weights for the 33 tape sessions, not only
      aggregate P&L, so the entry price can be repriced.
- [ ] The E17 null battery covers the construction, with its pass record, before any counted run.
- [ ] The persistent hash is measured before and after the `spec.py` and `runner.py` edit.
- [ ] Weights files: the built runner writes each gated member's per-session weights to `research/weights/*.npz`; the run record
      holds the path and sha256 and nothing reads the file back. Git ignores the directory, so copy the files out before removing
      the worktree that ran.

## Runs

- [ ] Rerun the opening slot, the closing slot and open plus close at keep 0.5 and 0.1 on the 233 names, and the same on the
      201-name set, so each series and its full return series are recorded and counted.
- [ ] The full 13-slot profile on the 201 names (only open, close and all were run there).
- [ ] Record the outside-the-runner looks in the ledger's disclosure for the selection set.

## Idea from 458: slot alpha as an execution-timing overlay

Untested: the same-slot alpha could choose when a slower book enters or exits trades it already makes, which pays no
incremental spread. Source: `docs/plans/archive/2026-09-29-family1-iteration-3-open-close-slots.md`.

- [ ] Wait for a slower book with a recorded trade list. Pre-register slot-alpha-timed entries against entry at a fixed time, same
      trades, paired by session, readout in bp per trade, criteria stated before any number. It counts as a look in the
      selection universe.

## From 824: order the short-interest read by ticker as well

`short_interest_source.py` still ends its `ORDER BY` at `s.capture_id` on main. The fix is in 9185d87c6.

- [ ] Add `s.ticker` as the last `ORDER BY` key (after `s.capture_id`); the rule for which ticker's value the panel keeps on a tie is stated in the docstring (the later sorts last, so the kernel keeps the last version; decide and test it).
- [ ] A fixture test with two tickers on one symbol, same settlement date, availability and capture: the result is identical for both input orders.
- [ ] The query text is part of a pinned closure only if a fingerprinted run imports the module: measure the closure with `src.core.code_identity.import_closure` first and land after the run quiets (no edit while a fingerprinted run is live).

## Done when

The family 1 slot subsets and the auction hold are counted or withdrawn.

Old text: `git show fe1ec86f3:.planning/todos/pending/457-family1-slot-subsets-through-the-runner.md`.

## From 801: the auction-to-auction hold

Buy at the opening auction, sell at the closing auction: keep 0.1, members `same_slot_mean5` and `same_slot_mean20`. Owner via the
chief 2026-12-19: "lift the auction-to-auction hold test into the idea lane now". Draft:
`docs/plans/archive/2026-12-19-auction-to-auction-hold-prereg-draft.md`.

Step 1 is read: the stored 09:30 open is not the opening cross closely enough, so earlier opening-slot figures are not
tradeable numbers until they are restated at the cross. The measured gaps are in the draft and in the old text. The restatement
(looks 4 plus 2, exit on the 1d close, over the 2026 tape sessions) is parked and 2026 stays unseen (owner 2026-12-22,
`STATE.md`): no look on 2026 data.

- [ ] Lead declares the two design values (restatement trigger X, replication fraction) and the auction-cost assumption. Measured
      auction fills come from [522](522-alpaca-execution-mechanics-shadow.md) once it runs.
- [ ] Construction lands in its key-move batch; closure list checked at landing.
- [ ] Ledger entry declaring the looks, then one run on the 233 names (2 series), then the replication on the 201 names, then the
      forward span once. No curve is read before the ledger entry.

Old text: `git show fe1ec86f3:.planning/todos/deferred/801-auction-to-auction-hold-register-and-run.md`.
