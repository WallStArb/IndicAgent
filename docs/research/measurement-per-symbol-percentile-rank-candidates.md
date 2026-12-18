# Per-symbol percentile-rank candidates (stub)

Status: DEAD, closed 2026-09-01. Stub 2026-12-18. The full text moved to `docs/research/archive/measurement-per-symbol-percentile-rank-candidates.md` (last full commit before the move `38545a86a`). The old path stays because `docs/research/summary-cards/legacy-todo304-percentile-rank-regimes.md` cites its result sections. Origin: todo 304 (`.planning/todos/completed/304-per-symbol-percentile-rank-candidates-volume-skew-volatility.md`); sibling: `docs/research/measurement-per-symbol-trend-regime.md`.

Candidates: `volume_pct`, `skew_tail` and `volatility_pct`, named in `docs/research/stratification-dimension-unification.md` but never tested. Stage 1 (mechanism build and validation) passed, Stage 2 passed, Stage 3 failed for all three at 5m and 15m after BH-FDR.

## Result: Stage 2 (orthogonality), run 2026-09-01

Against `feature_vectors.regime_volatility` (5 sample symbols, 1d, 3 with non-empty `regime_volatility`): `volatility_pct` mean abs pearson_r 0.208, max 0.310; `skew_tail` 0.078, max 0.157; `volume_pct` 0.075, max 0.171. The seeded threshold is `alpha.regime_stratification.max_correlation=0.3` (migration 327, first set from this study); the 0.310 is nominally over, but the candidate was exempt from Gate 1 by the design table.

## Result: Stage 3 (falsification + null-arm), run 2026-09-01

DEAD. Script `scripts/analysis/per_symbol_regime_candidates_stage3_falsification.py` (shared with todo 303; deleted in `e2cc0299d`, read with `git show e2cc0299d^:<path>`). Day-clustered walk-forward Sharpe-uplift test, 200-replicate null-arm control, BH-FDR across all 20 threshold-clearing tests of both todos.

| Candidate | xbar | tf | best uplift | raw null_p | bh_p | Verdict |
|---|---|---|---|---|---|---|
| `volatility_pct` | momentum_z_fast | 5m | +40.9% | 0.050 | 0.475 | fail (FDR) |
| `volatility_pct` | momentum_z_mid | 5m | +47.7% | 0.570 | 0.814 | fail |
| `skew_tail` | momentum_z_fast | 5m | +23.1% | 0.545 | 0.814 | fail |
| `skew_tail` | momentum_z_mid | 5m | +67.0% | 0.095 | 0.475 | fail |
| `volume_pct` | momentum_z_fast | 5m | +25.5% | 0.885 | 1.000 | fail |
| `volume_pct` | momentum_z_mid | 5m | +74.2% | 0.290 | 0.814 | fail |
| `volatility_pct` | momentum_z_fast | 15m | +43.3% | 0.655 | 0.873 | fail |
| `volatility_pct` | momentum_z_mid | 15m | +175.7% | 0.425 | 0.814 | fail |
| `skew_tail` | momentum_z_fast | 15m | +55.8% | 0.560 | 0.814 | fail |
| `skew_tail` | momentum_z_mid | 15m | +204.5% | 0.345 | 0.814 | fail |
| `volume_pct` | momentum_z_fast | 15m | +104.6% | 0.200 | 0.717 | fail |
| `volume_pct` | momentum_z_mid | 15m | +238.2% | 0.395 | 0.814 | fail |

The large 15m uplifts reflect smaller per-cell N (noisier Sharpe), which the null-arm control exists to catch; their null_p values (0.2 to 0.66) are indistinguishable from chance. By the pre-registered rule none of the three sharpens IC beyond what `regime_volatility` already provides. `volatility_pct`'s simplification test (does a percentile rank match the HMM's separation at lower complexity) also failed.
