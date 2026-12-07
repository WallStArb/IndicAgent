# Symbol state query layer (stub)

Date: 2026-07-31. Status: draft idea, never built; cited by `docs/foundation/instrument-data-model.md` as the adjacent descriptive per-symbol query layer. Full text: git history before this commit.

The ask: external processes and dashboards query "what is symbol X doing now" across a few conceptual vectors (volatility, trend, demand/volume, structure) per timeframe, without bespoke SQL. The system computes and exposes state; consumers make the gating decisions, which raises the bar for reliability metadata.

Ideas worth keeping:
- Descriptive vs predictive: a statement about where current numbers sit (no forecast) needs no IC/FDR validation; a forecast does. Descriptive per-stratum summaries are in scope; predictive composites and any single cross-stratum "comprehensive" number are rejected (volatility, trend and volume are not comparable quantities).
- Magnitude strata (volatility) get one number: `gradient` in [-1, +1], the stratum's current mean z-score ranked as a percentile against its own trailing history, 0 = typical.
- Directional strata (structure, momentum) get two numbers, never one: `direction` in [-1, +1] (net long minus short fraction, percentile-mapped) and `conviction` in [0, 1] (percentile-scaled mean |z|), so "quiet" and "opposing signals cancelling" stay distinguishable. A blended average and a threshold count were both tried and rejected.
- Categorical strata (session, calendar, regime) stay as direct state reads. The encoding is a normalization choice, not a validation claim.
- No new persistence: query `feature_vectors` and `market_regimes` at request time with a server-enforced bounded time predicate. Measured: all-80-symbols-by-4-timeframes latest-state query 14,061 ms unbounded vs 118 ms with `bar_ts > now() - interval` (119x, chunk exclusion). A single point lookup is 15 ms.
- Every read carries freshness (`bar_ts`, `pipeline_version`) and a real coverage flag derived from `backfill_status` (a mid-rebuild row can look recent).
- Never share a name, table or API surface with the promotion-gated predictive path.
- APR keys: `infra.symbol_state.lookback_days`, `feature.symbol_state.percentile_window_days`, `feature.symbol_state.group_map`, `feature.symbol_state.summary_statistic`.
- One persistence path, source-agnostic: no separate live and backfill write branches.

Rejected or deferred: predictive composites, a cross-stratum number, threshold-count summaries, forward-looking hedge-timing forecasts, dashboard scope, live Kafka push of gradients (sequence after a consumer needs it).
