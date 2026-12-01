---
status: pending
priority: P3
filed: 2026-10-27
source: plan 184-02 (184-REVIEWS row 10)
gate: phase 186-27 done (the rebuild's import closure unfreezes)
---

# Promote research kernel `rk_price_percentile` into the 186 registry

## What

Plan 184-02 built `rk_price_percentile_w{window}` in `src/intelligence/features/research_kernels/rolling.py` (factory
`rolling_percentile_kernel`) under the 186 Kernel contract but outside `kernels/`, because `kernels/`, `_primitives.py`
and `registry.py` sit in the 186-26 rebuild's import closure and cannot be edited while the rebuild
is live or resumable. A research kernel may exist only for a (statistic, window) no stored column
carries, and only until the registry can own it (184-REVIEWS row 10): two implementations of one
concept that evolve independently is the failure this todo closes.

Stored equivalent: `price_percentile_fast`/`_slow` (`kernels/price.py` `_price_percentile_series_full`, one scipy call per bar, too slow for 5m). The research copy is one vectorized pass and NaN before warmup instead of 0.5.

## Plan

1. After 186-27 swaps the rebuilt table in, move the vectorized compute into `kernels/` as a
   registry kernel. Either replace `_price_percentile_series_full` with the vectorized form under the parity test (the golden moves only where the stored kernel writes 0.5 before warmup, so decide the warmup value in the same commit), or add the research windows as stored columns.
2. Keep the parity test in `tests/unit/intelligence/test_research_kernels.py` as the gate
   (bit-equal float32 at and after warmup against the original where one exists).
3. Point `kernel_source` members at the stored column, delete the research copy, its
   `STORED_EQUIVALENTS` row and its family entry, and update the `research kernel` glossary entry
   if the package empties.

## Done when

No research kernel duplicates a registry concept; `research_kernels` holds this family no longer.

## Status 2026-11-24 (todo consolidation pass)

Gate met: the 186-27 swap landed 2026-11-04; the stored kernel is NaN-cold (`kernels/price.py:538-556`) but still loops once per bar.

## Status 2026-12-01 (wip/rp3, re-pin batch step 3)

Half done on wip/rp3 (d15c7737b, lands with the batch): the stored `_price_percentile_series_full` is one vectorized pass over its full windows, equal in float64 to the retired per-bar scipy loop (frozen as the parity oracle in `test_research_kernels.py`: windows 2 to 252, 0 to 700 rows, ties, NaN, inf, flat and short inputs); 200k bars of window 200 take 0.16 s. Left open as its own item: the research copy `rk_price_percentile` (window 126) stays, because no stored column carries window 126; deleting it needs a new `feature_vectors` column (a schema change and a recompute) or a ruling that the research family keeps the window. No research module was touched, so no `repro_frozen` was owed.
