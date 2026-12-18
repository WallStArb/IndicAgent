# Statistical Factor Residual (stub)

Status: DEAD, closed 2026-09-01. Stub 2026-12-18. The full text moved to `docs/research/archive/measurement-statistical-factor-residual.md` (history: `git log --follow -- docs/research/archive/measurement-statistical-factor-residual.md`; last full commit before the move `a026dc1f2`). The old path stays because the summary-card sources and the thesis doc cite its result sections. Verdict summary: `docs/research/summary-cards/legacy-statistical-factor-residual.md`.

Candidate: residualize away the top-K statistical (principal-component) factors from `ctf_momentum` and test whether its IC improves. Three stages: K-selection, causal factor fit, IC falsification.

## Result - Stage 1 (K-selection), run 2026-08-11

Marchenko-Pastur and parallel analysis agreed exactly: K=10 for the 231-symbol universe (349 days), K=5 for the 80-symbol pre-expansion universe. The caveat left open was that the 349-day common window was short.

## Result - Stage 3 (IC falsification), run 2026-09-01

DEAD (`scripts/analysis/statistical_factor_residual_stage3_ic_falsification.py`, `n_boot=2000`, `block_size=10`). On the 148-symbol universe, with K re-measured at 11 for the new scope (Stage 2 causality check passed, 55.9% mean variance removed), residualizing moved IC toward zero on every axis: pooled raw -0.0170 (CI excludes zero) to residual -0.0007 (CI crosses zero); cross-sectional -0.0018 to -0.0006; per-symbol median -0.0294 to -0.0039, with 8 of 148 BH-FDR passes for both, the chance rate. That is the opposite of the thesis, so the candidate is dead.
