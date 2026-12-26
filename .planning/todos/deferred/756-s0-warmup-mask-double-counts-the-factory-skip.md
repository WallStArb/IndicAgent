---
objective: O1
gate: "after the 442 read, and only for a power problem that the lost warmup rows would explain; until then a disclosed cost"
priority: P2
filed: 2026-12-08
source: opus architect for lead indicagent-b6 (R19 analysis of the 442 counted run's S0 prefix), 2026-12-08
claimable: false
claimable_after: the 442 plan 2 landing (it edits S0's warmup masking, which moves the ic_measure job keys)
---

# S0 re-masks each column's memory on top of the feature factory's own skip

## What

The feature factory never writes a series' first 252 rows, so the earliest stored 1d feature row is 2004-09-10. S0 then masks each column's declared memory again, counted from the first stored row rather than from the series' first bar. A column can lose up to 252 valid rows per name. This is not look-ahead and not fill (the masked rows are only discarded), but it shortens every name's usable history and most of all for later listers.

## Scope

Measure the rows lost per column on the 1d panel (from code and the stored first-row dates, no corpus scan). Decide the single rule: S0 counts memory from the series' first bar when the factory already skipped its warmup, with a test that a column's first unmasked row equals first bar plus its declared memory. Land with the ic_measure job-key move, disclosed.

## Gates

Done-Coding SOP research class: independent review and the determinism proof (vacuous until todo 746). The counted 442 run's tested sessions do not depend on it (they start 2009-11-27); the gain is earlier member coverage within the span.

## Ruling (lead 2026-12-11)

Deferred to its own lane, to start after the first counted answer. The fix changes every S0 snapshot hash and the R18 projection, so it does not ride slot K. The lane first measures the rows lost per column (from the stored first-row dates and each column's declared memory), then decides the single rule, then lands with the ic_measure job-key move disclosed.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-08, P2, not claimable until the 442 plan 2 landing (lead indicagent-b6, from the R19 analysis). S0 re-masks each column's declared memory from the first stored row, on top of the factory's 252-row skip: up to 252 valid rows lost per name. Not look-ahead; it shortens usable history. Moves the ic_measure job keys.

## Disclosed cost, parked (lead ruling 2026-12-20, measured by 4b7f1e from code and `universe_membership`)

Not a defect to fix now. The factory writes rows from bar `momentum_zscore_window` (252) and already sets each column NaN inside its own memory, so for a name whose series starts inside the S0 fetch span S0's re-mask loses min(memory, 252) valid stored rows per column. A name whose series pre-dates the span start loses none in the scored span. By first `universe_membership` date about 9,000 of 12,000 names first enter after 2009, so most names pay it. The fix (count memory from the series' first bar) changes every S0 snapshot hash and also `scripts/ops/extract_member_masks.py` (`warmup_keep` mirrors S0) and `build_s0_grid`, which would unbuild the 442 member masks to recover rows the features could not have produced anyway. Reopen only if a counted read shows a power problem.
