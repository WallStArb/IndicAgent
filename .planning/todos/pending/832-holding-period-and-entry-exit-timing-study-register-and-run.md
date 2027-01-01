---
objective: O1
status: pending
priority: P1
filed: 2026-12-23
source: owner 2026-12-22; form ruled 2026-12-23 (platform-blueprint.md section 11, row 3)
claimable: false
---

# Holding period and entry and exit timing: register and run

Absorbs 831.

## What it gets us

When to trade, in three parts: (a) what trading costs minute by minute, (b) whether the daily blend should fill at another time
of day, (c) how long to hold. Design for (b): `logs/lead/blend-fill-time-design-1231.md`. Design for (c):
`docs/ideas/idea-notes.md`, "Holding horizon and entry and exit timing study"; drafts
`docs/plans/archive/2026-12-22-holding-horizon-entry-exit-timing-prereg-draft.md` and
`docs/plans/archive/2026-12-22-timing-kill-test-prereg-draft.md`.

## Order and gates

All three parts come after the read of [442](../deferred/442-attempt1-single-family-and-pod-books-e17-memory-rule.md). The owner's hold of
2026-12-22 on charged attempts stands: every cell of (b) and (c) is a counted look and needs the hold lifted. Part (a) reads no
return, takes no look and runs whatever 442's result is. Part (b) runs only if 442 is selected.

## (a) Spread and volume by minute, no look

Owner, 2026-12-31 (typed in the chief window, relayed; exact words): "in theory automated trades from others might be ckystered
around common times like 10 noon 330".

- [ ] Quoted spread and traded volume by minute around 10:00, 12:00 and 15:30: each minute within 10 of those times against the
      average of the 20 minutes around it. Costs and volume only, no returns read, no look. No price move around those times is
      computed: that would be a read.
- [ ] Spread: rerun the quote reader (`scripts/research/quote_half_spread.py`) with 1-minute slots. The 5-minute run is too
      coarse to answer the question. The reader stops itself under 20 GiB free memory, so it needs a slot.
- [ ] Traded shares and dollars by minute: a new small reader on the trades tapes (not built, not timed).
- [ ] More days: 33 quote days are on disk; three were used, none stressed. Include the widest-spread day available.

## (b) The daily blend's fill time, one look, only if 442 is selected

Owner, 2026-12-31 (typed in the chief window, relayed by the lead; exact words): "we should run tests to determine
optimalbentry exit timing strategies? or use trendcanalyisi to make it flexible".

The design is written and was reviewed once by AGY and Codex; the text revised after that has not been. It tests the paired
difference between the blend filled by a timing rule and the same blend filled at its 10:00 to 15:30 average, gross, one-sided.
The menu is fixed: the window plus four fixed times and two trend rules (lead ruling 2026-12-31: both trend rules stay). The rule is
chosen inside each training window, so it is one look. Results by rule are not shown unless declared as looks.

- [ ] A second review before any build, with the blend's real turnover and weight concentration in hand.
- [ ] A sourced size for the timing gain, so that power at half the effect can be stated. None was found.
- [ ] Build: a price table of half-hour averages (new table and writer; the window price files stay untouched until 442 is read),
      a null battery that reruns the whole choice on every path and checks the false-pass rate near the real bar, and a runner
      read of the statistic from the stored weights. Confirm that the StepM records cover the series at the head used.
- [ ] The 95% coverage floor for thin names is checked by a coverage report, then the ledger entry is filed, then one run.
- [ ] Adoption only if selected and the gross gain less the added spread and impact is above zero. It is a new book version; the
      frozen blend keeps its window until then.

It stops if 442 is not selected, if (a) shows too little volume in the late half hours, if the null battery passes too often, or
if power is under 0.5 at half of a sourced effect.

## (c) Holding period and the family 1 grid

Ruled form (2026-12-23): nested choice inside training folds for slower books, a declared grid for `intraday_periodicity`. The 09:31
and 09:35 entries are in it (the owner's amendment: entry may be after the open): 88 series, 82 new.

- [ ] Declare the menu, the grid and the look count in a ledger entry before any run.
- [ ] Null battery for each new horizon or for the nested choice, then run.
- [ ] Lead rulings owed on the 09:31 and 09:35 entries: the missing-entry-price rule (`timing.timing_series` scores it 0 while
      the weight stays, todo 838) and the coverage threshold.
- [ ] The 09:31 cells read the 1m cache, so "From 831" below comes first.
- [ ] `data/scratch/timing-snapshots-1222` (760 MB, from the parked kill test) stays until the design is settled, 2027-01-05: use
      it there or delete it then (lead, 2026-12-31). The design draft for (b) names no use for it.

## Done when

(a) is measured; (b) is counted, or stopped because 442 was not selected; (c) is counted or withdrawn.

Old text: `git show fe1ec86f3:.planning/todos/deferred/832-holding-period-and-entry-exit-timing-study-register-and-run.md`.

## From 831: the 1m bar cache, needed by (c) only

The loader and migration 694 are on main (fc56d2a77 to 622903298; bars run 04:00 to 20:00 New York). Not applied, not run. Plans:
`logs/lead/1m-loader-plan-1222.md`, `logs/lead/1m-load-readiness-1222.md`. Review: `logs/lead/831-loader-review-1223.md`, which found
migration 694 safe to apply and the loader's last fix correct. The spin-off repair is in [846](846-dividend-data-fix.md).

- [ ] Apply migration 694 and load in a quiet window (not beside a heavy job).
- [ ] Verify the loaded rows against the archive files; splits recorded after the load rebuild the affected names.
- [ ] Lead ruling on HON before the check passes. Its split check will fail on HON across 2026-06-26 to 06-29: the 1:2 reverse split row is correct and stays, and the HONA spin-off distribution of the same date is missing (todo 846). The choice is a bar hold or an exclusion until it is added.
- [ ] Lead ruling 2026-12-23: the first load leaves HON and CTVA out (`--symbols` lists the other names) until their spin-offs are adjusted (todo 846); run with `--apply --rebuild` and read the printed lists, not only the exit code.
- [ ] Before any append, nightly run or reader: `--start` append after a new split must rebuild the name instead of splicing bases, and a pre-market-only or cut file must refuse.

The review adds: the loader has no bar-hold support, so exclusion is the only working choice for HON; do the full-span dry run
first for unmapped names; run `scripts/ops/bars/ops_minute_cache_check.py` after the load, since nothing else detects a missing
session file or a stale split basis.

Old text: `git show fe1ec86f3:.planning/todos/deferred/831-land-and-load-the-1m-bar-cache.md`.
