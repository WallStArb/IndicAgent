# Alternative data sources (stub)

Status: stub 2026-12-18. Idea, deferred (was Phase 154 "Alternative Data Vectors"). The full prior text is in git history: `git log --follow -- docs/research/data-alt-data-sources.md`; last full commit `7b0933cba`.

The original doc was written in the retired AlphaEngine framing. The findings below are what survives of it, after the 2026-07-06 review against the live schema.

## Candidates and build order

The measurement apparatus needs only a numeric value at time T and a causally known forward return, so the source is irrelevant; the constraints are ingestion and alignment. Build order, unchanged by review:

1. Flows (options net delta, dark pool %, institutional order imbalance): bar cadence, lowest infrastructure delta, highest expected signal.
2. Kalshi probabilities: used as a regime conditioning dimension (stratify price IC by macro event probability) more than for direct IC. A market that resolves in 3 months gives one independent macro observation per cycle, not one per tick.
3. Fundamentals (EPS surprises, P/B, revision ratios): after corpus depth exists.
4. Qualitative (news sentiment, transcript tone): last, because timestamp discipline is the main operational risk.

All four rank behind mining already-ingested OHLCV, which adds signal diversity at zero ingestion cost.

## Design findings

- Fill-forward versus a separate shape (the open question in `docs/foundation/business-requirements.md` section 5, item 2): wide nullable columns on the bar feature table were rejected. A quarterly value repeated across ~78 5m bars a day recreates artificial autocorrelation, a NULL cannot distinguish "not yet ingested" from "no data", and every source becomes an ALTER on a large hypertable.
- Adopted shapes, chosen by cadence. Bar-cadence sources get a dense sibling table per source family keyed `(symbol, tf, bar_ts)` with its own writer. Slower or event-driven sources use the long/narrow `(feature_date, feature_name, symbol)` pattern with an extended `source` constraint; the raw event table stays upstream as the audit trail.
- N counts update events, not rows. Fill-forwarded quarterly data gives about 80 independent observations per symbol over 20 years. Per-source minimum-observation gate keys were proposed (flows, kalshi, fundamental, news), and sources that can never clear a per-symbol gate (fundamentals, likely news) are measured cross-sectionally only, in pooled strata.
- Fundamentals are stored as reported, keyed on the public release timestamp, never the fiscal period end; vendor values are routinely restated.
- Qualitative events need an immutable raw table with `published_at` and `received_at`, and an `effective_ts` equal to the first bar open strictly after both. An event from a historical dump has an unknowable causal timestamp and is training-ineligible near it. A feature at bar T may use only events with `effective_ts <= T`.
- Cross-feature redundancy is not handled by effective-N (which corrects serial dependence). A new source must enter the collinearity clustering pass, or it double-counts.
- Each source enters at weight zero and earns weight through its own gate; alt-data IC is never averaged into price IC.
- Kalshi conditioning belongs in the `StratificationDimension` contract (`docs/research/stratification-dimension-unification.md`), not bespoke logic.

## Pointers

- `docs/research/data-edge-source-thesis.md`: the edge framing any new source must answer to.
- `docs/research/construction-verdict-ledger.md`: rows citing this doc (news sentiment, fundamental factor residuals need a source).
- `docs/ideas/signal-equity-stat-arb-method-map.md`: uses the as-reported fundamentals design.
