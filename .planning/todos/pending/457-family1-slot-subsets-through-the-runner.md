---
objective: O1
status: pending
claimable: false
gate: "landing window rule in PRIORITIES.md; needs the owner's pass rule"
priority: P2
filed: 2026-09-29
source: family 1 iterations 1-3 (2026-09-29): exploration outside the runner
---

# Run the family 1 open and close slot subsets through the runner so they are counted

## What

Family 1 iterations 2 and 3 ran outside the runner (`scripts/research/family1_slot_profile.py`,
`family1_conviction_gating.py`, `family1_liquid_close.py`): a per-slot split, the opening and
closing slots alone (replicated on 201 names outside the original 233), a 30-cell conviction
grid and a 32-cell liquid-close grid. Under E18 every real-vintage series a person can see joins
the selection universe, and these are not in it. The runner has no slot-subset trade mask or
gated construction (phase 187 `ConstructionRule`; todo 442 item 2 requires the E17 H0 battery
to cover it first).

## Steps

1. After phase 187: add a slot-subset trade mask and the `keep` gate as a construction, with the
   E17 H0 battery (todo 442).
2. Rerun the opening slot, the closing slot and open plus close at keep 0.5 and 0.1 on the
   233 names, and the same on the 201-name set, in `exploration` mode so each series and its
   full return series are recorded.
3. Record the outside-the-runner looks in the ledger's disclosure for the selection set.

## Notes

Cost is a promotion gate, not a discovery gate (E18): the edge results stand. Measured cost:
`docs/research/family1-spread-sample-2026-09-29.csv`.

## Status 2026-11-24 (todo consolidation pass)

Merged from 460 (2026-11-24): 460's step 1 compared against IBKR's official open and close, and IBKR is deleted; the auction-print check moves here on a Massive source (whether Massive serves auction prints is unclear). No family 1 `research_run` rows survive the reset.

## Absorbed 2026-12-03: todo 458 (slot alpha as an execution-timing overlay)

Hypothesis, untested: family 1's same-slot alpha (opening and closing half hours strongest) does not clear measured cost as a standalone book, but could choose when a slower strategy (family 9, daily, multi-day) enters or exits trades it already makes, which pays no incremental spread. Steps: wait for a slower book with a recorded trade list; pre-register slot-alpha-timed entries against entry at a fixed time, same trades, paired by session, readout in bp per trade with criteria stated before any number; it counts as a look in the selection universe. Also open from iteration 3: the full 13-slot profile on the 201 names (only open, close and all were run there). The IBKR BRK.B spread-sample note is dropped (IBKR is deleted). Source: `docs/plans/archive/2026-09-29-family1-iteration-3-open-close-slots.md`.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

Family 1 reopen on the stage 2 5m tier: slot-subset mask and keep gate in the runner with the E17 battery (442); rerun slots counted, outside-runner looks disclosed. Includes 460's auction-print check on a Massive source and the auction-to-auction hold. Blocked on a runner keep gate (phase 187 work). Absorbs the former 458 (slot alpha as an entry-timing overlay on a slower book; waits for a recorded trade list).

## Update 2026-12-19

The auction-print check on Massive data and the auction-to-auction hold have a preregistration draft: `docs/plans/archive/2026-12-19-auction-to-auction-hold-prereg-draft.md` (register-and-run order in todo 801). The auction check reads the 28-session tape slice; the hold needs this todo's slot-subset trade mask and `keep` gate.

## Added 2026-12-22: what the auction-hold restatement needs from this todo

The auction-to-auction hold (todo 801, prereg `docs/plans/archive/2026-12-19-auction-to-auction-hold-prereg-draft.md`) found at step 1 that the stored 15m open sits a 90th percentile 18.26 bp from the official opening cross, so its section 2b restatement (2 counted series, looks 4 plus 2) is declared and run after this todo. This todo provides, for that family: a slot-subset trade mask (`trade_slots: [0]`) and the `keep` gate (`keep: 0.1`) as optional spec fields that stay out of the canonical form while unset; a horizon-26 open-to-close target on the 15m panel from the S1 residual path with no raw fallback; per-session per-name weights for the 33 tape sessions, not only aggregate P&L, so the entry price can be repriced; the E17 battery covering the construction and its pass record (todo 442 item 2); and the persistent hash measured before and after the `spec.py` and `runner.py` edit.

## Landing state (2026-12-23)

Built, not landed. `wip/457-824-rebased-1223` (tip 9185d87c6) holds this todo and 824, with four review defects fixed; the
re-review of ae26a0a4a found one more gap, which 9185d87c6 is written to close and which no review has seen.
5488d753d is stacked on it (branch removed 2026-12-30, commit in ~/backups bundles) and is rebuilt only on the owner's yes to the per-configuration pass rule,
ruled before any slot-subset battery runs.

Pass-rule question (loosens a pass rule, no owner yes, no ledger entry): "judge each slot-subset configuration on its
own 96 checks (16 gating cells x 2 members x 3 levels, bound quantile 1 - 0.01 / 96) instead of one joint bound at
1 - 0.01 / 33 over 672 checks: yes or no?" Computed at 1,000 simulations, not measured: bounds go from 75 / 22 / 8 to
77 / 24 / 8; a configuration oversized by 6 percent passes with probability 0.66 instead of 0.44 (5.5 percent: 0.94
against 0.87); false failure of one sound configuration 0.0064 instead of 0.019, of any of seven 0.044 against 0.124.
Scope is this battery only.
  Caveat to carry with the question: the figures treat checks as independent; shared panels make them positively
  dependent, so real rates differ.

Landing window: the rule in `PRIORITIES.md`; never between Part C and the read, and before the intraday measure (824 moves
`ic_measure` keys). 820 now lands alone first, so this lands on top of it. Owed at landing: an independent re-check of
9185d87c6, `tools/gate.py` on the final head with a new waiver string, the slot subsets counted and the ledger
disclosure.

## Weights files (added 2026-12-23)

The built runner writes each gated member's per-session weights to `research/weights/*.npz`; the run record holds the
path and sha256 and nothing reads the file back. The directory is ignored by git, so the files exist only in the tree
that ran: copy them out before removing that worktree.

## Merged from todo 824 (2026-12-23): short_interest_source: order the read by ticker as well

gate rerun and waiver string (457 already says so)

- [ ] Add `s.ticker` as the last `ORDER BY` key (after `s.capture_id`); the rule for which ticker's value the panel keeps on a tie is stated in the docstring (the later sorts last, so the kernel keeps the last version; decide and test it).
- [ ] A fixture test with two tickers on one symbol, same settlement date, availability and capture: the result is identical for both input orders.
- [ ] The query text is part of a pinned closure only if a fingerprinted run imports the module: measure the closure with `src.core.code_identity.import_closure` first and land after the run quiets (no edit while a fingerprinted run is live).

Full text: `git show 204020db2:.planning/todos/pending/824-short-interest-source-order-by-ticker.md`.
