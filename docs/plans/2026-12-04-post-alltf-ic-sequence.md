# After the all-timeframe IC: the steps to a counted answer per timeframe

Status: operative. The order is implemented by `chain-scope-all` and ledger 2026-12-04b names the
final read the counted answer for every timeframe. Drafted for lead e2 by indicagent-61 on
2026-12-04; status refreshed 2026-12-05. Nothing here is a preregistration or charges a look. The
"built" marks were checked against
origin/main 0a5f761c4 and the B2 head a2d362cae (`wip/702-runner-close`, archived 2026-12-16) on 2026-12-04. Durations
are from `logs/lead/timing-ruled-order.md` (68, 2026-12-03) and `logs/lead/estimate-3b-intraday-records.md`,
marked M (measured on this host) or A (assumed).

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
the same features on the same dates without pricing it. So the 3,274 intraday looks join the 1,624
1d looks in one StepM universe of 4,898 attempts. The recorder already writes intraday cells under
vintage_1 (`services/ic_sweep_recorder.py`, spec path `research/sweeps/<tf>_h<h>_<direction>_<digest>.json`),
and `select_books` already prices an intraday cell as a one-session holding horizon, attested by the
battery's h1 cell (`_sweep_horizon`, lead ruling (a)).

E15's M = 30 screen budget no longer caps attempts (UD-09). `alpha.research.budget_m` only divides
the book test's power bar, and no step below is a book test, so none of these looks spends it.

## The steps

The order is `chain-scope-all` (lead e2, 2026-12-04): pin and pilot, 3 the stage, 4 the IC measure
under KEEP_HOLD, the battery and `select_books`, 3b the intraday records, 4r the release, 5 the
timers back. Steps 1 to 3 below run inside that chain; 4 to 9 follow it.

| # | Step | State | Gate | n_looks | Heavy-slot hours |
|---|---|---|---|---|---|
| 1 | IC measure over every tf at the scope-all feature_complete, `KEEP_HOLD=1 ic_measure_launch.sh` (proposer, IC term structure, member monitoring) | built, lands in B2 (KEEP_HOLD; the RunStore idle-timeout fix, todo 704 (a)) | exit 0, step `completed`, the quiesce record still present (the hold kept) | none: the measure is not a counted attempt; its cells are counted by the records in step 4 | 1d 5.1 (M); 1h about 3 (A, todo 709); 15m and 5m unmeasured |
| 2 | 698 StepM null battery at block 126, `chain-battery-698` (scope-all slot) | built, armed (re-armed 2026-12-04 03:24Z) | `battery_refusals` empty: complete, 4,000 sessions, block 126, fwer 0.05, StepM sha, horizons 1, 5, 21, 63 | none: synthetic, no real data | 18 (16 to 20; reserve 40) (A, 65 core-hours at 4 workers, ledger 2026-11-28c) |
| 3 | `select_books --battery <record>` over vintage_1 while it holds the 1,624 1d attempts | built; an interim diagnostic under ledger 2026-12-04b, never the counted answer | exit 0, `report.attempts == 1624`, the checks of `logs/lead/prep-sweep-result-read.md` (forward span per horizon, no missing series, both directions per cell) | reads 1,624, charges none | minutes (light; run outside a heavy job's window) |
| 4 | Intraday records 1h, 15m, 5m (chain-scope-all 3b): per tf the launcher's `--check`, a 50-name smoke dry run (function and RSS only; no full-universe dry run, lead ruling 2026-12-03), then the record with `--declared-n-looks` | built, lands in B2 (the recorder intraday path, `ic_sweep_launch.sh --tf`) | per tf: the ledger declaration is on origin/main before the record (E21 rule 6); the recorder refuses before any write when its batch differs from the declaration, and the chain stops; recorded equals declared | 1h 820, 15m 1,224, 5m 1,230 (3,274), declared by the intraday entry (draft `logs/lead/ledger-draft-intraday-entry.md`, appended at the pin) | 89 (65 to 160): 1h 4.7, 15m 21, 5m 63 (A, row-scaled from the 1d record) |
| 5 | Determinism re-check of each intraday record (sampled blocks rebuilt and compared, as the 1d A7 recheck) | missing: `scripts/research/determinism/ic_sweep_recheck.py` is 1d only (`TF = "1d"`) | PASS per tf, or the mismatching cells named | none | about 1 per tf (A, from the 1d recheck's 0.9 h for 3 blocks) |
| 6 | 4r release and 5 timers back | built (chain-scope-all) | every blocking timer's service inactive | none | none |
| 7 | The final `select_books --battery <record>` over all of vintage_1 | built (the code handles intraday cells); the read order is not declared (see the first missing piece) | exit 0, `report.attempts == 4898`, per-tf counts 1,624 / 820 / 1,224 / 1,230 by spec path, no missing series, forward span checked per tf | reads 4,898, charges none | minutes |
| 8 | The per-tf report: the selection set split by tf (join `run_id` to `spec_blob`; the report holds only run_id, concept, kind, t and adjusted p), with every disclosure | missing for intraday: the 1d template exists (`prep-sweep-result-read.md`) | the report is incomplete if a disclosure line is blank | none | none |
| 9 | The lead's ledger result entry per tf, citing 2026-11-27a, 2026-11-28a, 2026-12-03i, 2026-12-04a and the intraday entry | built (process) | the owner's veto reserved | none | none |

Total heavy slot from the IC measure to the last answer: about 115 h (A) plus the unmeasured
intraday IC measure, against 6 to 9 days of calendar.

## Failure modes this plan must close

- **Looks added silently after the 1d read.** Step 3 reads the 1d answer on a 1,624-attempt universe;
  step 4 then adds 3,274 attempts to the same vintage; step 7 reads 4,898. A step-down test over a
  larger universe is stricter, so a 1d cell can be selected in step 3 and not in step 7. If step 3 is
  reported as the counted 1d answer and step 7 as the intraday answer, the program has read the
  vintage twice and reported each read on its own universe. Only the larger read controls the
  program's FWER over everything it tried. The first missing piece below declares the order before step 4 runs.
- **A declaration moved after a result.** Step 1 computes every intraday IC before step 4 records it.
  The intraday n_looks are fixed at the pin from the registry rule (admitted, applicable at the tf,
  not timestamp-only), not from any value. A record refused on declared != batch may amend the entry only by
  that rule, naming columns, never after reading a step-1 value of the cells it drops. Any amendment
  is a new ledger entry before that tf's record.
- **Costs in a test statistic.** Every statistic in steps 3 and 7 is the gross StepM t on per-session
  IC. Costs enter only at promotion, as net expectation at a conservative quantile (unified design
  7.3.3 and section 9). Intraday cells will look far better gross than net, so the report says so
  in one line and carries no cost-adjusted number.
- **The 5m history caveat dropped.** The run's caveat `survivorship_pre_alpaca_era_5m`
  (`services/corpus_rerun_data_gate.py`) applies to 5m and to 15m and 1h, which derive from 5m. The 1d
  report says it does not apply; every intraday report must carry it, with the pre-2016 share of
  sessions counted apart (ledger 2026-12-03e) and the scope B data-gate class counts.
- **The forward span read through an in-session target.** An intraday target stays in its session, so
  the last tested session of every intraday attempt must be strictly before the oos_start session.
  Step 7 checks it per tf, as the 1d check (b) does per horizon.
- **A new gate tool.** None is proposed. Pieces 2 and 3 below extend the existing 1d recheck and
  report to intraday tfs; piece 1 is a ledger entry.

## The three missing pieces that most shorten the path (ranked; filed or landed 2026-12-05)

### 1. Declare the vintage_1 read order before the intraday records

Landed: ledger 2026-12-04b declares the final read over all 4,898 attempts the counted answer for
every timeframe, and the read template is `logs/lead/prep-sweep-result-read-alltf.md`. The draft
below is kept as the reasoning.

Why first: it has to land before step 4 starts, it costs an hour, and without it the per-tf answers
cannot be called counted.

Draft todo:
- Goal: a ledger entry, appended with or after the intraday n_looks entry and before the first intraday
  record, saying which `select_books` read is the counted answer for each tf.
- Recommended content: the counted answer for every tf, 1d included, is the final read over all
  4,898 vintage_1 attempts (step 7). The step-3 read is reported as "the 1d read on its declared
  universe of 1,624, superseded by the vintage read". A 1d cell selected in step 3 and not in step 7
  is reported as not selected on the vintage. No spec, family or filter is chosen from the step-3
  set before step 7; one that is gets recorded as an attempt on vintage_1 with `informed_by` pointing
  at that read.
- Scope: the ledger text; one line in `prep-sweep-result-read.md` naming step 7 as the counted read.
- Gates: the lead appends it (owner veto reserved); the ledger tests.
- Size: under an hour. No code.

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
  - the count checks by spec path (1,624 / 820 / 1,224 / 1,230, 4,898 in all, 8 / 4 / 6 / 6 blocks);
  - the tf split of the selection set, by joining `run_id` to `research_run.spec_blob`;
  - the in-session forward-span check;
  - the disclosures: the 5m survivorship caveat with the pre-2016 share, the scope B gate class
    counts, the per-tf floor (`alpha.ic_sweep.min_names_per_session`, `min_bar_fraction`), the
    data-dependent unmeasured cells, and the gross-only line.
- Gates: 48 or 68 reviews it independently; read-only.
- Size: two to three hours.

## What comes after (not in this plan)

The selection set feeds book construction and the first frozen book, in the order of
`docs/plans/2026-12-05-path-to-first-frozen-book.md`: books from the selected cells, the S8 book
test, the freeze, sealed shadow, promotion by net expectation, then the confirmation on each
book's own forward span; the freeze and what follows are future state (owner 2026-12-05: finding
edge comes first). Preregistered families run beside it in the order of
`docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`; the rules that bind them are in
`docs/plans/2026-11-24-family-order-after-1d-corpus.md`.

After the books from the selected cells, the first new research design is the combined-feature book (todo 442, owner decision 2026-12-05), and every test reports by liquidity, size and idiosyncratic-volatility segment (todo 747).
