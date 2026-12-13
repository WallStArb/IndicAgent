# Cross-instrument covariance-aware portfolio diagnostic

**Status:** closed as written: its input was `alpha_events`, which is deleted. The shared weighting primitives live in `src/intelligence/portfolio/weighting.py`.
**Condensed:** 2026-12-13 (todo 568); full text: `git show 76f865987:docs/superpowers/specs/2026-09-16-cross-instrument-covariance-aware-portfolio-diagnostic-design.md`

## Ideas worth keeping

- Weight by covariance with what is held, refit walk-forward, instead of fixing a universe from one correlation snapshot.
- A composite score is not an expected return: standardise it per instrument before scaling by IC and volatility (`mu_i = IC_i * sigma_i * z_i`).
- Separate volatility scaling from covariance in the comparison arms; report turnover and cost-adjusted return, gross and net exposure beside effective n; flag every solver fallback.
