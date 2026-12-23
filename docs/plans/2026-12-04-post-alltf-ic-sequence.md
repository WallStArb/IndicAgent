# After the all-timeframe IC: the steps to a counted answer per timeframe

Status: condensed 2026-12-23 (todo 826) to what binds the intraday run; the 1d half is done (1,896
attempts recorded and read, ledger 2026-12-16a). The step table, timings and counts of 2026-12-04 are
history: `git show 204020db2:docs/plans/2026-12-04-post-alltf-ic-sequence.md`. The sequence lives in
`docs/plans/2026-12-05-path-to-first-frozen-book.md`. Nothing here is a preregistration or charges a
look.

## Goal

The owner's north star: the IC of every stored feature at every timeframe (1d, 1h, 15m, 5m), then
one counted answer per timeframe: which feature cells beat zero after everything tried on the
vintage is priced (E18, unified design 7.3). The answer is a candidate list for families, not a
promotion. Promotion needs positive net expectation from the cost model and a confirmation on each
book's own unsearched forward span (E15 to E18, unified design 7.3.3 to 7.3.5).

## Which vintage the intraday looks charge

Intraday shares vintage_1. A vintage is a span of time, not a timeframe: vintage_1 is every bar
before `alpha.validation.oos_start` (2025-12-24), at any timeframe (evidence framework section 6;
unified design 7.1, "everything a person can see on the real vintage joins the selection
universe"). Opening a separate intraday vintage would let a person see the 1d answer and then test
the same features on the same dates without pricing it. So the intraday looks join the 1d
looks in one StepM universe. The recorder already writes intraday cells under
vintage_1 (`services/ic_sweep_recorder.py`, spec path `research/sweeps/<tf>_h<h>_<direction>_<digest>.json`),
and `select_books` already prices an intraday cell as a one-session holding horizon, attested by the
battery's h1 cell (`_sweep_horizon`, lead ruling (a)).

## Failure modes this plan must close

- **Looks added silently after the 1d read.** Ledger 2026-12-04b declares the read over all
  vintage_1 attempts the counted answer for every timeframe; a 1d cell selected on the 1d universe and
  not on the whole vintage is reported as not selected.
- **A declaration moved after a result.** The IC measure computes every intraday IC before it is recorded.
  The intraday `n_looks` are fixed at the pin from the registry rule (admitted, applicable at the tf,
  not timestamp-only), not from any value. A record refused on declared != batch may amend the entry only by
  that rule, naming columns, never after reading a measure value of the cells it drops. Any amendment
  is a new ledger entry before that tf's record.
- **Costs in a test statistic.** Every statistic in the reads is the gross StepM t on per-session
  IC. Costs enter only at promotion, as net expectation at a conservative quantile (unified design
  7.3.3 and section 9). Intraday cells will look far better gross than net, so the report says so
  in one line and carries no cost-adjusted number.
- **The 5m history caveat dropped.** The run's caveat `survivorship_pre_alpaca_era_5m`
  (`services/corpus_rerun_data_gate.py`) applies to 5m and to 15m and 1h, which derive from 5m. The 1d
  report says it does not apply; every intraday report must carry it, with the pre-2016 share of
  sessions counted apart (ledger 2026-12-03e) and the scope B data-gate class counts.
- **The forward span read through an in-session target.** An intraday target stays in its session, so
  the last tested session of every intraday attempt must be strictly before the oos_start session.
  The final read checks it per tf, as the 1d read does per horizon.
- **A new gate tool.** None is proposed. The two pieces below extend the existing 1d recheck and
  report to intraday tfs.

## The two missing pieces

Piece 1, declaring the read order, landed as ledger 2026-12-04b.

### 2. The determinism re-check for intraday records

Why second: it is the only code step missing between the records and the answer, and ledger
2026-11-27a makes the recheck verdict part of the report.

Draft todo:
- Goal: `ic_sweep_recheck.py --tf <tf>` re-checks a recorded intraday sweep as it does a 1d sweep:
  panels digest, sampled fetch blocks rebuilt on the session, and (spec_hash, series_digest) equal
  per block.
- Scope: replace the module constant `TF = "1d"` with a `--tf` argument (default 1d); the recorded-row
  query uses the `<tf>_h%` prefix; the session open uses the tf's APR keys (`rec.apr_keys_read(tf)`);
  tests for one intraday tf on the existing fixtures; `heavy_jobs.txt` unchanged.
- Failure modes: a recheck that rebuilds the 1d session for an intraday record passes vacuously (assert
  the rebuilt panel's tf); the recorder freeze applies to `ic_sweep_recorder.py` itself, so this edits only
  the recheck script.
- Gates: targeted tests, ruff, black, glossary; independent review (it is used as proof).
- Boundaries: `ic_sweep_recheck.py` is outside the pinned closure if `tools/pin_drift.py` agrees at the
  scope-all pin; build on a wip branch off origin/main and land after B2.
- Size: half a day.

### 3. The intraday result read and the per-tf report

Why third: it is read-only, but without it the answer arrives as one JSON with no timeframe in it.

Draft todo:
- Goal: one command and one report per tf from the step-7 read, like the 1d prep.
- Scope: extend `logs/lead/prep-sweep-result-read.md` into a per-tf section:
  - the count checks by spec path (against the per-tf counts the ledger declares at the pin);
  - the tf split of the selection set, by joining `run_id` to `research_run.spec_blob`;
  - the in-session forward-span check;
  - the disclosures: the 5m survivorship caveat with the pre-2016 share, the scope B gate class
    counts, the per-tf floor (`alpha.ic_sweep.min_names_per_session`, `min_bar_fraction`), the
    data-dependent unmeasured cells, and the gross-only line.
- Gates: 48 or 68 reviews it independently; read-only.
- Size: two to three hours.
