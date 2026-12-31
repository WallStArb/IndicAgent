# Look counting

**Status:** current. Mechanics only, written 2026-12-12, launcher check corrected 2026-12-26, against `tools/sweep_nlooks.py`, `services/ic_sweep_recorder.py`, `src/intelligence/research/ledger.py` and `scripts/research/select_books.py`. The rules stay in `docs/plans/2026-09-26-unified-research-to-production-design.md` section 7 and in `docs/plans/methodology-change-ledger.md` (E18, E21 rule 6); this doc cites them and does not restate their dates or counts. Current counts are kept in `.planning/STATE.md` and the ledger entries.
**See also:** `docs/foundation/counted-answer-runbook.md` (the order of steps), `docs/foundation/glossary.md` (`attempt`, `vintage`).

Counting is one step on the way from an idea to capital: [how the system works](how-the-system-works.md#in-detail-evidence) has the whole path and why a single-feature cell is evidence for a book, not a book.

## What a look is

A look is one counted attempt in the vintage's selection universe: one `research_run` row that computed, or tried to compute, a statistic a person can see. For the IC sweep (E21), the unit is the measured cell and the cell is three coordinates: the concept (a feature column with a `feature`-domain row in `concept_registry`), the horizon, and the direction. The timeframe is part of the batch, not of the cell tuple the tooling keys on (`Cell` in `tools/sweep_nlooks.py` is `(concept, horizon, direction)`; the tf comes from the `spec_path`).

Each measured column and horizon is recorded twice, as a `long` attempt (the measured IC) and a `short` attempt (its negation), tested one-sided positive by StepM. No sign is fitted (`DIRECTIONS` in `services/ic_sweep_recorder.py`; ledger 2026-11-24i). So for one timeframe:

    n_looks(tf) = len(DIRECTIONS) x measurable columns at tf x horizons at tf

What counts and what does not:

- Counted: every `research_run` row of kind `evidence`, `book_test`, `pod_book` or `subset_refit` on the vintage in a status the ledger charges, including a run that failed after a statistic existed. `select_books` reads exactly this set (`_COUNTED_SQL`, `UNCHARGED_STATUSES`).
- Not counted: a cell with no tested session (not applicable at the timeframe, constant, or too few finite names). The recorder reports it under `unmeasured` and writes no row, so no look exists. A result-less failed row (`RESULTLESS_FAILURE_SQL`: failed, no snapshot, no statistic, no series) does not use up its spec hash and is left out of the recorded-cell read in `tools/sweep_nlooks.py`, but the ledger still charges the row to the vintage.
- Never a look: `feature_ic_scores`. It is the monitoring summary and is never the selection universe (E21 rule 3).

## Vintage and the budget key

The vintage is the span of data whose attempts are counted together. APR `alpha.research.vintage_id` names the vintage every new row is written to, and `select_books` reads it as its default. Its description in APR says a change needs a ledger entry. The vintage covers data before APR `alpha.validation.oos_start`, which is write-once; the recorder builds panels that end there, so no stored series reaches the forward span.

`alpha.research.budget_m` is not the sweep's count and not a cap. Since E18 the ledger no longer refuses a book test past it; it remains the divisor of a book test's power bar (`screen_alpha / M`) and is disclosed on `book_test` rows. The count of looks is the number of counted rows on the vintage, and the selection test (StepM at APR `alpha.selection.stepm.fwer`) prices them all. A larger universe is a stricter test, so every look is declared and counted, and nothing is dropped to keep the number small. `select_books` refuses a universe with a counted attempt on another vintage, because re-evaluation onto an extended vintage is not built.

## How n_looks is derived

`tools/sweep_nlooks.py` derives the number before any measurement, read only. It imports the record's own admission rather than copying it:

1. The stored numeric feature columns (`ic_measure.feature_names`).
2. Those with a `feature`-domain concept row (`ic_sweep_recorder._concept_names`); the rest are excluded as `no_feature_concept`.
3. Those the recorder admits (`ic_sweep_recorder._inadmissible`: path dependent or pass-through columns are refused); the rest are `inadmissible`.
4. Minus columns the kernel registry declares `not_applicable` at the timeframe, and timestamp-only columns (every root input of the kernel closure is the bar timestamp, so the cross-sectional rank IC is undefined).
5. Horizons from APR `alpha.ic_measure.horizons` for the tf (`ic_measure.horizons_for`), or the caller's `--horizons` override (one `--tf` only).

A data-dependent unmeasured column beyond these is not predicted; the recorder's own refusal after the measurement is the backstop. Commands:

    .venv/bin/python tools/sweep_nlooks.py --tf 1d --json
    .venv/bin/python tools/sweep_nlooks.py --tf 1d --exclude-recorded --json

`--exclude-recorded` derives the increment. It reads the cells the ledger already holds (`read_recorded`: `research_run` rows of kind `evidence`, mode `real`, not a result-less failure, whose `spec_path` is `research/sweeps/<tf>_h<horizon>_<direction>_<digest>.json`), subtracts them from the planned cells, and prints `new_looks`, the `--features` list (every column with an unrecorded cell) and a `partial` list (columns recorded at some cells but not all, which a human reads before declaring). A sweep path of an unknown shape is an error. It exits 2 on a usage or read error, including an empty plan.

Why the increment exists: the block spec (`block_spec`) hashes `panels_key`, `features_key` and the feature names into every block. A full record on a new run therefore carries new spec hashes, passes the spec-once guard, and records every earlier cell again as a new look. `--features` with only the unrecorded columns records only new cells. `--declared-n-looks` for that record is the increment, and the vintage's total after it is the previous total plus the increment (the ledger entry states both).

## Ledger before read

The count is declared in the ledger before the measurement batch that records it (E21 rule 6, "n_looks: declared in the ledger before each measurement batch and equal to the cells the batch measures"). The practice:

- The entry carries a line `TF n_looks = N` and is pushed to origin/main before the record launches. N is the vintage total for the timeframe after the record (the previous total plus the new looks). The scratch chain looks for that line in the entry id its marker names, on origin/main, and refuses unless N equals the declared total it was given.
- The ruling on which data vintage a family uses is in the ledger before that family runs.
- A second entry declares the read itself: the counted answer is one `select_books --battery` read, declared before the read runs (ledger 2026-12-04b, amended for 1d in 2026-12-12a). A reader confirms the order from the git history of the ledger file against the log of the record and the read.
- Rules for what may inform the declaration: the column list comes from the registry and the recorded cells, never from an IC value (2026-12-04b item 2, 2026-12-12a item 8). An interim read of the attempts is a diagnostic, informs nothing, and is not cited.
- The ledger line declares the total; the recorder is given `--declared-n-looks <increment>` (the total minus the base total already recorded; the chain computes `INC=$((N_LOOKS - BASE_N))`) and checks that against the batch.
- The recorder enforces the equality, not the ledger's presence: `record_blocks` raises `LedgerRefusal` unless `declared_n_looks` equals the batch, where the batch is the blocks to record plus the blocks already recorded, before the first write. The launcher repeats the check earlier, before any bar is read (`sweep_nlooks_judge`), for a full record and for a `--features` record (todo 775).

## How the battery and select_books attest the count

They attest procedure, not a count. The StepM null battery (`scripts/research/stepm_null_battery.py`) is synthetic and reads no attempt. Its record carries the StepM source hash, block mean, fwer, studentization, panel length and the holding horizons it simulated. `select_books` checks the record against those fields and against each attempt's horizon (`battery_refusals`, `attested_horizon_refusals`, `record_length_refusals`), never against the attempt count (ledger 2026-12-04b item 4). The same record therefore attests a read at any universe size while the code and the APR values hold. What it does not cover is stated in ledger 2026-11-28c item 8 (the battery does not reproduce the sweep's universe size or its mirrored structure).

The count itself is attested at the read. The report's `attempts` field is the number of counted attempts with a stored series, and a read refuses when any counted attempt lacks a series (`split_missing_series`). The chain compares `attempts` to the declared total and re-counts the vintage in SQL; do the same by hand:

    select count(*) from research_run where vintage = 'vintage_1' and status not in ('refused','guard_failed') and kind in ('evidence','book_test','pod_book','subset_refit');

(`vintage_1` is an example value of `alpha.research.vintage_id`.) The report states its universe, because a set is judged against everything tried at the time of the read.

## Rechecking earlier records after stage_1d rewrites rows

A record is reproducible only while the stored features and bars it measured still exist. A new run's `stage_1d` step rewrites the `feature_vectors` rows, so an earlier run's record can no longer be recomputed from storage once it runs (ledger 2026-12-12a item 5 states this for the first 1d record; the last recheck of that record is recorded there). The stored `research_run_series` rows stay, so the counted values are unchanged; what is lost is the ability to re-derive them from storage. Consequences for procedure:

- Recheck an earlier record before the new run's `stage_1d`, or accept that it is final as recorded.
- The two corpora problem: when a read spans records from different runs, the attempts come from different stored rows and `select_books` aligns the series on the union calendar (NaN where an attempt has no session). The report states which runs the series come from (2026-12-12a item 7).
- `scripts/research/determinism/ic_sweep_recheck.py` rechecks a full record, or an increment record when given `--features` and `--admitted-columns`.

## Provenance

The marker file names used in the runbook come from a scratch chain script that is not tracked, so they are an example of the pattern and not a rule of the recorder or the launchers.
