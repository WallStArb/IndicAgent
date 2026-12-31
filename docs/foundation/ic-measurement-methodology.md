# IC measurement methodology

**Status:** current. Describes `src/intelligence/measure/` and `services/ic_measure.py` as built (checked against the code 2026-12-01). It replaces the IC sections of the retired AlphaEngine methodology doc; the ensemble, shrinkage and decay parts of that doc described deleted code and are kept only as ideas in `docs/ideas/platform-blueprint.md` section 14.
**See also:** `docs/foundation/layer-map.md` (the measure layer), `docs/plans/2026-09-26-unified-research-to-production-design.md` (E15-E18), `docs/foundation/glossary.md`.

## Invariants

- Executable returns only. Every IC target is `panel.forward_returns`, `ln(open[T+N+1] / open[T+1])`: market-on-open entry and exit. `ln(close[T+N] / close[T])` captures untradeable overnight gaps and overstates IC. A book may declare the session window price instead (ledger 2026-12-31c); IC targets stay open to open. The package never computes a return itself (`targets.py`).
- No lookahead. Panels end at `alpha.validation.oos_start`; the kernel leaves the last `1 + horizon` rows NaN, so no exit row reaches the panel end. The writer refuses any row whose `training_window_end` is at or after `oos_start`.
- A missing value is NaN, never filled. A NaN IC is stored as NULL. A traded bar with no `feature_vectors` row is not an observation.
- Every tunable is an APR key handed in through `MeasureParams` (each field classified computational, which moves a stored value and belongs in a unit's identity, or operational, which cannot). No numeric literal lives in the package.

## Horizons

Per tf, from `alpha.ic_measure.horizons` (1d: 1, 5, 21, 63 sessions; 1h: 1, 2; 15m: 2, 5, 10; 5m: 6, 12, 39). An intraday horizon must stay inside a session (`check_horizon`); decay beyond a session is measured on the 1d clock. The term structure (`term_structure.py`) measures every horizon of a tf and records the horizon of peak |IC|; only the first horizon is bootstrapped.

## The cell

One cell is a feature against one target over one observation set, pooled over symbols and bars (`ic.py`, `pooled_rank_ic`):
1. Degenerate columns (std below `alpha.ic_measure.degenerate_std`) are dropped and counted; their IC is NaN.
2. Stride, to keep targets independent. The bar stride keeps the rows whose bar is a multiple of the horizon, so no two kept targets of one symbol overlap; the row stride (`alpha.ic.subsample_min_stride`) then thins the kept rows. A row stride alone over the row-major order samples every session, so horizon-N targets overlap and the p-value is anti-conservative (found 2026-11-28 at horizons 21 and 63).
3. Valid mask, after the stride: target finite and every feature of the family finite (row completeness, whole-family, so the result does not depend on the memory block size).
4. One pooled rank over the masked sample per column, Pearson on the ranks (Spearman). Ranks are over the pooled sample, not per symbol.
5. p-value from the t-approximation on `n_independent`, the strided valid count.
6. 95 percent circular block bootstrap interval (`alpha.ic.bootstrap_resamples`, block size `alpha.ic.bootstrap_block_size.{tf}`), a fresh generator seeded from `alpha.ic.bootstrap_seed` per cell, so skipping one cell's bootstrap cannot move another's.

A cell with fewer than `alpha.ic.min_reliable_n` strided valid pairs (seed 100) has NaN IC and `reliable = false`.

## Multiple testing

Benjamini-Hochberg at `alpha.ic.fdr_alpha` (0.05) over one family: every feature of one tf at the proposer horizon (`family_fdr`). The family is the tf's whole feature set, never a memory block, so adding or removing a feature changes the family digest and replaces every unit of the tf. This FDR flag is a proposer's screen. The counted tests are made by the research runner and the IC sweep, which record every attempt (E21) and select with StepM; the measure's flag selects nothing.

## Disclosure and monitoring

- `regime_volatility`-stratified IC is disclosure only; it is the only stratified IC the package computes.
- A new regime axis must beat a scrambled-data control and add IC separation beyond `regime_volatility` before it is added.
- Member monitoring (`monitoring.py`): per-member IC over windows of `alpha.ic_measure.monitor_window_sessions` sessions (63), with IC Sharpe (mean over population std of the window ICs) and a Newey-West (Bartlett, `alpha.ic.hac_max_lag`) IC Sharpe; a window spread under `alpha.ic_measure.monitor_degenerate_std` gives 0.0.

## Identity and reruns

A unit is (job, tf). Its provenance key is the job's code key, the computational APR values and an input digest (per-symbol bar content digests, the S0 panel digest, per-column feature digests, the family digest). A rerun with the same identity is skipped; a changed identity replaces the unit's rows atomically. A real run refuses while a symbol the panels use has no `bar_content_digest` row.
