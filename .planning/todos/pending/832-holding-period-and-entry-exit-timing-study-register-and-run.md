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

Owner, typed in the chief window 2027-01-02 and relayed, as typed: "that fill methodology seems flawed theres netter way to
optimize entry and exit" and "maybe we shpuld use 1 hour tf?". Still in force, 2026-12-28: "no trading right at the open or right
at the close".

[442](../deferred/442-attempt1-single-family-and-pod-books-e17-memory-rule.md) is parked, so its read no longer gates this todo.
Parts (a) and (d1) charge no look. Every cell of (b) and (c), and (d2), is a counted look and needs the owner's hold of 2026-12-22
lifted. Part (b) waits for a daily book to exist.

## (a) Spread and volume by minute, no look

Owner, 2026-12-31 (typed in the chief window, relayed; exact words): "in theory automated trades from others might be ckystered
around common times like 10 noon 330".

- [ ] Answer it from the stored minute summaries (spread and sizes by minute, shares and dollars by minute; 44 days, 2004 to 2025,
      one calm and one stressed a year). No new reader. Each minute within 10 of 10:00, 12:00 and 15:30 against the average of the
      20 minutes around it. Costs and volume only; a price move around those times would be a read.
- [x] (2027-01-02) 14:30 to 15:30 is about 20% cheaper than 10:00 to 15:30: quoted half-spread 3.80 against 4.77 bp for names over
      $25M a day, mean of 14 days 2017 to 2023.

## (d) Same-day entry, patient orders and the hourly clock

Paper: `logs/lead/hq-0101/next/fill-page.md` (formula, made-up draws, spread and volume; no return read).

- [x] (2027-01-02) No allowed fill works on paper for December's signals; the reading is "between" and leans no. Next-day fills are
      closed at half the quoted spread or more. Holds of one hour or half a day are out. The nearest is a 14:30 signal traded by
      15:30 in names over $25M with patient orders; it needs a night that pays 0.56 to 0.66 of day one, a 14:30 signal as good as the
      closing one, and half the quoted spread. None is measured.
- [ ] (d1) Patient order cost on eight held tape days before 2025-12-24, and fill counts on two 2026 days. Lead ruling 2027-01-02: an
      execution cost, joined to no signal, both sides for every name, pooled totals, nothing read after 15:30; ledger line before
      the run. Above 3.5 bp all in closes the same-day form; under 2.0 supports going on; between decides nothing. Every later
      daily book needs the figure.
- [ ] (d2) Only if (d1) is under 2.0: the 14:30 signal against the closing one, then one counted look at what the night pays.
- [ ] The ten held tape days are released when a checked fill extract exists or the lead rules (d1) out.

## (b) Closed until the next daily book: its fill time, one look

442 is parked (2027-01-01, lead), so nothing here is open; reopen for the next daily book that is selected.

Owner, 2026-12-31 (typed in the chief window, relayed by the lead; exact words): "we should run tests to determine
optimalbentry exit timing strategies? or use trendcanalyisi to make it flexible".

The design is written and was reviewed once by AGY and Codex; the text revised after that has not been. It tests the paired
difference between the blend filled by a timing rule and the same blend filled at its 10:00 to 15:30 average, gross, one-sided.
The menu is fixed: the window plus four fixed times and two trend rules (lead ruling 2026-12-31: both trend rules stay). The rule is
chosen inside each training window, so it is one look. Results by rule are not shown unless declared as looks.

- A second review before any build, with the blend's real turnover and weight concentration in hand.
- A sourced size for the timing gain, so that power at half the effect can be stated. None was found.
- Build: a price table of half-hour averages (new table and writer; the window price files stay untouched),
      a null battery that reruns the whole choice on every path and checks the false-pass rate near the real bar, and a runner
      read of the statistic from the stored weights. Confirm that the StepM records cover the series at the head used.
- The 95% coverage floor for thin names is checked by a coverage report, then the ledger entry is filed, then one run.
- Adoption only if selected and the gross gain less the added spread and impact is above zero. It is a new book version; the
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
