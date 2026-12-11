---
status: pending
objective: O1
priority: P1
filed: 2026-11-24
source: indicagent-3d family-order note, lead ruling 2026-11-24
---

# A synthetic StepM check with sweep-scale correlated null cells before any IC sweep

## What

E21 counts every measured IC cell as an attempt in the StepM universe. A full 1d level 1 sweep is about 277 columns x 4 horizons = 1,108 cells (ledger 2026-11-22d: 277 judgeable) added to the recorded series of vintage_1 (20 charged rows, 24 after family 10; StepM universe 16 series). The step-down correction tightens with every added series, so the sweep could drop `reversal_21` (adjusted p 0.0135 and 0.0045 on 12 series) from the selection set. This check measures that cost before the sweep exists. It is a script that reads recorded series and draws synthetic ones: no real-data compute, no `research_run` row, no counted look.

## Remaining (checklist, 2026-11-28, indicagent-b9)

The script and its tests are on main (ed2b16c9b, max-horizon fix d282e9ac7); what is left is the run. It is item 4 of the checklist in todo 671; commands in `docs/research/draft-ledger-2026-11-27a-first-ic-sweep.md`. Closes when the disclosure line is in the ledger.

1. [x] Todo 690 landed: `ic_sweep_launch.sh stepm-check` runs it guarded, and the JSON records `code_commit` (a dirty checkout is refused).
2. [ ] A dated ledger line declaring every setting before the run: `--cells`, replicates 8, n_eff {8, 50, cells}, tails t5 (5 degrees of freedom) and normal, `WITHIN_GROUP_CORR` 0.9, `SCALE_RANGE` 0.02 to 0.03, `WARMUP_MAX` 252, `CELL_HORIZONS` (the APR 1d entry, 1, 5, 21, 63 since the owner ruling of 2026-11-28; the script reads it), `max_horizon_sessions` the larger of the recorded maximum and 63, the seed base and the seed rule (`seed_base + 10000 * setting + replicate`); draft text in the draft doc.
3. [ ] The run, when the recorded universe is final: after the last counted family that runs before the sweep (the sweep stays behind the prior-driven families), because the check measures what the sweep costs the selections that exist then. A run before that states its vintage and series count and is rerun if the universe grows.
4. [ ] The baseline guard: the report's `baseline_without_null_cells` reproduces exactly the adjusted p-values of `select_books` run on the same vintage at the same time (the universe the check loads; 2026-11-25b is that read only if no series has been added since); a mismatch stops the disclosure.
5. [ ] The disclosure line quoting, per setting, how often `reversal_21` and every other recorded selection stays selected, its adjusted p and the false selections. The script reports no critical t; the critical-t cost of the two-attempt treatment is the figure already measured in ledger 2026-11-24i, quoted from there.

Inputs and footprint: it reads only the recorded attempt series of the vintage (through `select_books`), never `feature_vectors`, so it does not wait for `feature_complete`. `--cells` is an upper bound until the dry run fixes the count: 1,220 base cells (305 numeric columns x 4 horizons, the bound the draft entry states); more null cells only tighten the correction, so a bound is the conservative disclosure. Cost, derived from the per-draw timing measured 2026-11-24 (81 microseconds), not measured end to end: 48 replicate runs (3 n_eff x 2 tails x 8) plus one baseline, 7 to 9 minutes each at 1,220 cells, so about 6 to 7 core-hours: 4 cores for about 1.6 hours at `--workers 4`, one BLAS thread per worker. Memory per worker is the matrix (16 + 2,440 columns on the recorded calendar, float64) plus the bootstrap draws, a few hundred MB, so about 1 to 2 GB at 4 workers; it holds no database connection while it computes.

## Spec (design 2026-11-24, indicagent-94; implementer follows this)

Where it lives: `scripts/research/stepm_sweep_scale_check.py`, calling the shipped `src.intelligence.statistics.stepm.stepm` unchanged and reusing `scripts/research/select_books.py` (`universe_matrix`, the vintage and APR loading). It edits nothing under `src/intelligence/research/` or `statistics/`, so `repro_frozen` is not a gate and no statistic changes. If the timing step below shows the per-draw Python loop is unworkable, a vectorized draw path in `stepm.py` is a separate change under `statistics/` (bit-identical to the shipped result, `repro_frozen` and the 187-05 battery as gates, a methodology-ledger line): file it as its own todo, do not fold it in here.

Inputs, all read-only: the completed vintage_1 attempt series through `universe_matrix` (the recorded universe, one calendar, NaN where an attempt did not test a session); APR `alpha.selection.stepm.fwer` (0.05), `.block_mean_sessions` (20), `.reps` (2,000) and `.seed` (187); the declared cell count N_cells (about 1,108); the target series name `reversal_21` plus every other series the recorded StepM selects (report each).

Null cells (the only invented data), each of the base cells (N_cells = 1,108) on the recorded calendar, entered with its mirror:
1. Mean exactly zero, so every null cell is true under H0. Each base cell enters twice, as itself and as its negation (ledger 2026-11-24i: two attempts per cell), so the null block has 2 x 1,108 = 2,216 columns. The check measures the price of the multiplicity, never power.
2. Overlap memory by horizon. A cell at horizon h in {1, 5, 21, 63} sessions (APR 1d entry, owner ruling 2026-11-28) is a moving sum of h iid session shocks rescaled to unit variance (an MA(h-1) series, as E17 documents for overlapping targets). Cells are split evenly over the four horizons.
3. Scale. Per-session pooled IC of a null feature has a standard deviation near 1/sqrt(N_names) (about 0.02 to 0.03 at the 1d panel width); draw each cell's scale from that range. Scale does not move a studentized t, so state it but do not tune it.
4. Dependence, a k-factor model with loading matrix chosen so the average absolute pairwise correlation reproduces a stated effective breadth n_eff (ledger section 5: effective breadth about 8.4 of 230 raw features). Three settings: n_eff = 8 (the recorded breadth), n_eff = 50, and n_eff = N_cells (independent cells, the worst case and the bound). After the corpus exists, add a fourth setting that uses the stored-column correlation matrix; the check is valid and decisive without it.
5. Tails. Shocks are Student t with 5 degrees of freedom (unit variance), because per-session IC is not Gaussian. A Gaussian replicate set is run alongside as a comparison.
6. Missingness. Real cells have warmup NaNs: mask each null cell's first w sessions (w from 0 to 252, drawn per cell) so the per-draw studentization sees unequal spans.

Procedure: for each (n_eff setting, tail setting), R = 8 replicates. Replicate r draws the null block with seed `base + r` (seed by position, never from the clock) and runs `stepm(series=[recorded 16 | null block], block_mean, max_horizon_sessions=10, reps, fwer, seed=187)` with studentize="draw". Report, per setting: for each recorded series, the share of replicates in which it stays selected, its median and range of adjusted p, and the count of null cells selected (false selections; each should be 0 at fwer 0.05 in nearly every replicate, and the share is itself a size check of the correction at sweep scale). Also run one replicate with N_cells = 0 and confirm it reproduces the recorded adjusted p-values exactly (a regression guard on the script's wiring).

Writes: one JSON file `research/stepm_checks/sweep_scale_<date>.json` (settings, seeds, replicate table, code commit) and a methodology-ledger line that cites it. It writes no database row.

Decision rule: none. Ruling 2026-11-24i makes this check a disclosure, not a gate: `n_looks` is the cells the batch measures and the check cannot shrink a batch (E21 rule 6). The report states, per setting, how often `reversal_21` and each other recorded selection stays selected and the step-1 critical t; the lead's ledger line quotes it before the sweep. The 90 percent figure of the earlier draft is withdrawn.

Settings declaration: before the first run, a dated line appended to `docs/plans/methodology-change-ledger.md` declares the replicate count, the effective-breadth set, the tail settings and the seed base (the APR exempt-gate-constants row), mirrored as named constants in the script. Changing one afterwards is a new dated line.

Tests (`tests/unit/research/`): the null generator has mean zero and the stated MA structure per horizon (autocorrelation at lag h-1 near the moving-sum value, zero beyond); the factor model hits its n_eff within a tolerance; seeds are positional (replicate r is identical alone and inside a batch); `N_cells = 0` reproduces the recorded StepM output bit for bit; a planted effect (a null cell with a mean of 5 standard errors) is selected, so the script can fail.

Cost (measured 2026-11-24 for the per-call figure, the rest derived): one `_draw_t` call (`stepm.py`, one `hac_mean_test` on 4,000 sessions) takes about 81 microseconds. A run over the recorded 16 series plus 2,216 mirrored null columns is 2,232 x 2,000 draws = 4.5 million calls, about 6 minutes plus the index gather, so 6 to 8 minutes and about 70 MB in one process. The grid of 3 n_eff settings x 2 tails x 8 replicates is 48 runs, 5 to 6 core-hours, about 1.5 hours wall at 4 workers (one process per replicate; `infra.feature_factory.workers` untouched); the Student-t half alone is 24 runs and about 45 minutes. The heavy slot rule applies: run it only when no counted run is live.

Failure modes: a null cell family that is easier or harder than real IC series (the check bounds, it does not predict: say so in the ledger line); n_eff = N_cells is pessimistic because real cells share structure, so a pass there is decisive and a fail is not; seeds drawn from the clock would make the result unrepeatable; a recorded series with a short span meets the +inf rule in `_draw_t` (conservative by design), which is correct; running beside a live heavy job (guarded launcher pattern in `docs/operations/guarded-run-runbook.md`, DIMM watchdog, one heavy job at a time); letting the output become a real-data look (it reads recorded series only and opens no run row).

Gates: unit tests by exit code, ruff, black, glossary, `/simplify` and `/review`, then the run and the ledger line. Blocks: 671 is independent, both gate the first IC pass (ledger 2026-11-24f). Order: after the corpus pilot and the family 10 counted runs (it needs the final recorded universe; the 16 series today are enough to build and test it).

## Decisions (methodology-change-ledger 2026-11-24i, `docs/plans/methodology-change-ledger.md:1800`)

1. This check is a disclosure, not a gate (E21 rule 6: `n_looks` is the cells measured, never a cap). Its settings are declared in a dated ledger line before it runs. The 90 percent rule is a placeholder and is withdrawn.
2. The null universe mirrors the sweep's two attempts per cell (long and mirrored short): 2,216 null columns. The measured critical-t figures are in that ledger line; the full table with the options is in commit 0265b878b of this file.
3. The sweep stays behind the prior-driven families (design note 2026-11-24), behind this check and 671, and behind a ledger line stating its cell list.

## Build status 2026-11-24 (indicagent-94)

Superseded 2026-11-28: the build landed on main in ed2b16c9b with review fixes d282e9ac7, 07368e980, 5f918ea8f and b1e684490 (rulings recorded in f242515f7), with the 674 refusals in 639c244b1, and is in the pin of run dcb7caa4 and its successor (code key 487f4ab434). `repro_frozen` is bit-identical on 0b5af0466, which contains it (2026-11-28, indicagent-b9). The cell lookup is domain-qualified (`_FEATURE_DOMAINS`) instead of widening `_RESEARCH_DOMAINS`, because `ctf_momentum` is both a family and a feature. Migration 618 adds `alpha.ic_sweep.min_names_per_session`. No integration test of the `record_sweep_block` SQL exists (todo 656); the first real block is its test. 670 timing measured: about 81 microseconds per bootstrap draw, about 6 to 8 minutes per StepM run.

## Before the full run (lead 2026-12-11, review of f8c9efa31)

- The tool landed (3e74ebc05; no run yet). Add a per-replicate jsonl checkpoint keyed by null_seed with skip-on-restart and a progress line per replicate (the 4.9 h run otherwise prints and writes nothing until the end); record BAND_LEVEL and the full seed formula (including generate_state) in the declared block; measure peak RSS per worker in the full-width smoke (estimate 1.3 GB, the launcher floor is 2 GB for synthetic mode, migration 626, so the 4-worker need is about 5 GB); then the ledger line and the run behind chain-battery-698.
- Review of 1209f02d8 (land; minor, not blocking): on a replicate error use shutdown(cancel_futures=True) so queued jobs do not burn hours of unwritten compute; reject a checkpoint line whose result is empty at load, not in summarize; a torn header raises JSONDecodeError without a friendly message.
