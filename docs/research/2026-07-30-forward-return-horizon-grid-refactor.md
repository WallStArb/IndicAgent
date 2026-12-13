# Forward-return horizon grid: is fast/mid/slow/extended the right shape?

**Status:** closed. Written for `ic_engine` and the `forward_returns` table, both deleted in phase 186. Targets now come from the kernel `panel.forward_returns`.
**Condensed:** 2026-12-13 (todo 568); full text: `git show 76f865987:docs/research/2026-07-30-forward-return-horizon-grid-refactor.md`

## Ideas worth keeping

- A horizon grid is a sampled numeric axis, not a semantic tiering: name the points by bar count, not by gradient labels, whose meaning differs by timeframe.
- Choose grid points from censoring and power, never from where IC looks best.
- Pre-register, per timeframe and before looking at IC: a plausible holding-period range from bar frequency and session length; a dense characterisation inside it; a reachability gate (completeness >= 0.80 and `n_valid` at or above the reliability floor); then at most four points that bracket the decay boundary, always including one bar.
- A hold horizon that lands on the grid ceiling in every regime is a truncated search, not a measured answer (1h and 1d sat at 60 bars on 2026-07-30).
