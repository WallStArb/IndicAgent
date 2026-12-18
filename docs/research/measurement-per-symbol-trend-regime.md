# Per-symbol trend regime (stub)

Status: DEAD, closed 2026-09-01. Stub 2026-12-18. The full text moved to `docs/research/archive/measurement-per-symbol-trend-regime.md` (last full commit before the move `38545a86a`). The old path stays because `docs/research/summary-cards/legacy-todo303-per-symbol-trend-regime.md` cites its result sections. Origin: todo 303 (`.planning/todos/completed/303-per-symbol-trend-regime-null-arm-tested-candidate.md`); sibling: `docs/research/measurement-per-symbol-percentile-rank-candidates.md`.

Candidates: `hurst_rank` and `autocorr_rank` (Hurst and autocorrelation-sign). The idea was to re-examine the Gate 0 rejection after Phase 171/172 found by a null-arm control that the per-symbol HMM's `trending_up` / `ranging` / `trending_down` labels separate on volatility, not trend. Stage 1 passed, Stage 2 passed, Stage 3 failed for both at 5m and 15m after BH-FDR.

## Result: Stage 2 (orthogonality), run 2026-09-01

Against `feature_vectors.regime_volatility` (5 sample symbols, 1d, 3 with non-empty `regime_volatility`): `hurst_rank` mean abs pearson_r 0.040, max 0.061; `autocorr_rank` 0.100, max 0.202. Both are below `alpha.regime_stratification.max_correlation=0.3` (migration 327, first set from this study).

## Result: Stage 3 (falsification + null-arm), run 2026-09-01

DEAD. Script `scripts/analysis/per_symbol_regime_candidates_stage3_falsification.py` (shared with todo 304; deleted in `e2cc0299d`, read with `git show e2cc0299d^:<path>`). Day-clustered walk-forward Sharpe-uplift test of `momentum_z_fast` / `momentum_z_mid` against `regime_volatility`-stratified terciles, 200-replicate null-arm control, BH-FDR across all 20 tests of both todos.

| Candidate | xbar | tf | best uplift | raw null_p | bh_p | Verdict |
|---|---|---|---|---|---|---|
| `hurst_rank` | momentum_z_fast | 5m | +53.3% | 0.030 | 0.475 | fail (FDR) |
| `hurst_rank` | momentum_z_mid | 5m | +35.5% | 1.000 | 1.000 | fail |
| `autocorr_rank` | momentum_z_fast | 5m | +37.0% | 0.075 | 0.475 | fail (FDR) |
| `autocorr_rank` | momentum_z_mid | 5m | +35.1% | 0.975 | 1.000 | fail |
| `hurst_rank` | momentum_z_fast | 15m | +15.9% | 1.000 | 1.000 | fail |
| `hurst_rank` | momentum_z_mid | 15m | +141.5% | 0.850 | 1.000 | fail |
| `autocorr_rank` | momentum_z_fast | 15m | +60.9% | 0.515 | 0.814 | fail |
| `autocorr_rank` | momentum_z_mid | 15m | +223.7% | 0.215 | 0.717 | fail |

`hurst_rank` vs `momentum_z_fast` at 5m is the only cell to clear the raw null bar (null_p 0.03) and it fails BH-FDR (bh_p 0.475), the multiple-comparisons case the design exists to catch. By the pre-registered rule neither candidate sharpens IC beyond `regime_volatility`; the Gate 0 rejection is reaffirmed on fresh evidence.
