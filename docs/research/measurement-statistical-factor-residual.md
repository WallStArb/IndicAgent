# Statistical Factor Residual (stub)

Status: DEAD, closed 2026-09-01. Stub 2026-12-18. The full text moved to `docs/research/archive/measurement-statistical-factor-residual.md` (history: `git log --follow -- docs/research/archive/measurement-statistical-factor-residual.md`; last full commit before the move `a026dc1f2`). The old path stays because the summary-card sources and the thesis doc cite its result sections. Verdict summary: `docs/research/summary-cards/legacy-statistical-factor-residual.md`.

Candidate: residualize away the top-K statistical (principal-component) factors from `ctf_momentum` and test whether its IC improves. Three stages: K-selection, causal factor fit, IC falsification.

## Result: Stage 1 (K-selection), run 2026-08-11

Marchenko-Pastur and parallel analysis agreed exactly on both windows.

| Window | N | T | MP K | PA K | Decision |
|---|---|---|---|---|---|
| Full active universe | 231 | 349 days | 10 | 10 | K=10 |
| Pre-expansion universe, same window | 80 | 349 days | 5 | 5 | K=5 |

The caveat left open was that the 349-day common window is short, bounded by the shortest-history symbol.

## Result: Stage 3 (IC falsification), run 2026-09-01

DEAD. `n_boot=2000`, `block_size=10`. After excluding 16 corpus-wide gap dates the usable universe was 148 symbols, T=1984 days, with K re-measured at 11 (MP and PA agree). Stage 2 re-run on that universe: 83 refit segments, causality PASS (`0.00e+00`), 55.9% mean variance removed.

| Axis | raw IC | raw CI | residual IC | residual CI |
|---|---|---|---|---|
| Pooled (n=231,472) | -0.0170 | [-0.0223, -0.0121] excludes zero | -0.0007 | [-0.0060, 0.0047] crosses zero |
| Cross-sectional (same-day rank, n=231,472) | -0.0018 | [-0.0067, 0.0032] crosses zero | -0.0006 | [-0.0051, 0.0037] crosses zero |
| Per-symbol (148 symbols, BH-FDR) | median -0.0294, 8/148 pass | | median -0.0039, 8/148 pass | |

Residualizing pulled IC toward zero on every axis, the opposite of the thesis; the 8 of 148 passes are the same count for raw and residual, consistent with the chance rate. Per the pre-registered rule the candidate is dead.

Script `scripts/analysis/statistical_factor_residual_stage3_ic_falsification.py` was deleted in `e2cc0299d` (186-16); read it with `git show e2cc0299d^:scripts/analysis/statistical_factor_residual_stage3_ic_falsification.py`.
