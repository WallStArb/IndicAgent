---
objective: O1
status: pending
priority: P1
filed: 2026-12-04
source: lead indicagent-e2 lane brief 2026-12-04 (plan docs/plans/2026-12-04-post-alltf-ic-sequence.md, piece 2); built by indicagent-61 on wip/recheck-tf
claimable: true
claimable_after: the B2 push (wip/702-runner-close, head a2d362cae) is on origin/main; this branch is one commit on top of it
---

# Recheck the intraday IC sweep records bit for bit (`ic_sweep_recheck.py --tf`)

## What

The determinism sample recheck (ledger 2026-11-27a) covered only the 1d sweep. Scope-all's step 3b
records the intraday sweeps (1h, 15m, 5m), and those records reach the final `select_books` read
like the 1d records do (ledger 2026-12-04b). Each one needs the same recheck inside the run's hold,
before step 4r releases the timers.

`scripts/research/determinism/ic_sweep_recheck.py --tf {1d,1h,15m,5m}` (default 1d) does this:

- it reads only blocks whose spec path is `research/sweeps/<tf>_h...`;
- `require_tf` refuses before compute when any block's `tf` differs from `--tf`, when a 1d block
  carries a `min_bar_fraction`, or when an intraday block's floor is not APR's
  `alpha.ic_sweep.min_bar_fraction`, which must be present;
- an intraday block is recomputed by the recorded recorder's own `measure_chunked` over exactly
  the sampled fetch block, which reads bars and features and never a stored series, then compared
  cell by cell through `measured_cells` with the same byte comparison as 1d;
- the 1d path is unchanged: `recheck` keeps its loop, and the report is byte-identical to the
  pre-`--tf` script on the fixture record (a golden test pins it for k = 1, 2 and 3).

## Scope

- [x] `--tf` in `ic_sweep_recheck.py`: `require_tf`, `recheck_intraday`, `read_recorded(..., tf)`,
  and the shared sample prelude and report.
- [x] Tests:
  - the 1d golden test;
  - an equal recheck per intraday tf;
  - a changed feature column fails only that column, which proves the recheck recomputes;
  - one ulp in one stored value fails that cell only;
  - every tf and floor refusal;
  - a `main()` test per tf for the prefix, `open_tf` and the floor key.
- [x] The pinned keys are unchanged on the branch: rebuild 7cd366e06267, proposer c314a87c3ec4,
  regime_volatility 70d6027189f6, monitoring b47ea19f1b58.
- [ ] Lands with or after B2. The lead decides whether chain-scope-all's 3b calls it (the draft
  line is in `logs/lead/draft-3b-intraday-recheck.md`, not armed).

## Gates

The targeted tests, the full suite at -n 4, and an independent review. The script is a verdict
producer, so the review is not optional.

## Closes when

On main, and each intraday tf of the scope-all run has a PASS report, or the lead rules on a
mismatch.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-04, P1, claimable after the B2 push (lead indicagent-e2, plan piece 2; built on wip/recheck-tf by indicagent-61). `ic_sweep_recheck.py --tf {1d,1h,15m,5m}`: the intraday sweep records are rechecked bit for bit (ledger 2026-11-27a) inside the hold, before scope-all's 4r and the final read. The 1d path is byte-identical (golden test), and a tf or floor mismatch is refused before compute.
