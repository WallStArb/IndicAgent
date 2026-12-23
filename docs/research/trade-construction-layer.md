# Trade Construction Layer -- From Forecast to Position (stub)

Status: stub 2026-12-18. Construction is now a `ConstructionRule` per book (`docs/plans/2026-09-26-unified-research-to-production-design.md`: UD-02, UD-04, section 4.3). The full prior text is in git history: `git log --follow -- docs/research/trade-construction-layer.md`; last full commit `9ab821e71`. The service it describes, `services/cross_sectional_spread_tracker.py`, is deleted (plan 186-19; read it at commit `2d4c2e4e13980202ad2e06e0cb44dfd049aa41c4`). The gate verdicts below are UNVERIFIED and are not a PASS to cite. `docs/foundation/glossary.md` and `docs/research/data-edge-source-thesis.md` cite this path.

## The core point

A forecast is not a trade. The same conviction vector can be monetized four ways with different edge requirements: per-symbol directional (highest IC bar, full beta), cross-sectional long-short (only the ranking must be right, roughly hedged), directional with an index hedge, and overlay tilts on a passive book. The upstream stack had been built for the hardest row, per-symbol directional. A cross-sectional spread suited the 58-ETF universe because effective breadth was about 4.5 to 8.4 and ranking inside a correlated set is what a spread monetizes. If directional fails the cost hurdle but the spread pays, the edge is real and relative.

## Concepts that survive: rank, neutralize, size

1. Rank: top-N and bottom-N by a conviction vector, inside each symbol's validated regime scope. An uncalibrated z-score can rank but cannot size.
2. Neutralize: dollar-neutral across legs, so the market factor nets out and the P&L is the spread; cross-timeframe netting by a simple priority rule.
3. Size: equal weight per leg, scaled by trailing volatility so one high-vol leg does not dominate; Kelly scaling of gross exposure deferred until calibrated expected return exists.
4. Rebalance only ranking changes that clear a per-trade cost floor; turnover control is a portfolio property.
5. Measure the portfolio, not the trade: daily spread P&L net of modeled costs against flat and against the same construction with shuffled rankings (the construction-level null, since a spread can show profit from construction artifacts alone).
6. Deferred in v1: convex optimization, borrow-cost and capacity models, and live execution.

## Correction, 2026-08-04 (todo 243/253)

The 2026-07-27 gate run ranked on `ctf_momentum` read from `feature_vectors`, whose batch join selected the still-forming higher-timeframe bar rather than the last completed one, a confirmed lookahead (todo 243). A SPY single-symbol pilot under the corrected join took 15m point IC from +0.0746 to +0.0047 (CI [-0.0007, 0.0100]). A diagnostic re-verification reproduced `gate1_passes=true` on the leaked join and gave `gate1_passes=FALSE` on the corrected join: both scales' `ci_lower` turned negative (fast 0.000187 to -0.000141; slow 0.000164 to -0.000486) and the shuffled null no longer cleared (fast `null_p` 0.0 to 0.675, slow 0.0 to 1.0). That harness was diagnostic, not authoritative (it did not replicate the forward-return suspect-value corrections), and an authoritative run was blocked on todo 253 (no forward returns past the OOS start by design). Phase 168 (cost-hurdle follow-on) stayed blocked because no live construction was left to refine.

## Validation Gates

1. Shadow spread portfolio on the OOS window: net-of-cost spread Sharpe above 0 at a 95% bootstrap CI, and better than the shuffled-ranking null.
2. Attribution honesty: spread P&L must load on the forecast, not on a static factor tilt; regress the spread on static bucket membership, and if a fixed membership explains most of it the forecast is a factor exposure in disguise. The 2026-07-27 operationalization used one time-averaged net-membership series with an R squared ceiling of 0.50, and its surviving residual falsified only the static-tilt explanation, since the weights are known only in hindsight.
3. Comparison to per-symbol directional on the same features, recorded in `docs/research/data-edge-source-thesis.md`.

Gate 2 tilt, OOS window 2026-07-27 run (80 symbols): structurally long EWT 0.3108, BIL 0.2677, EWY 0.2338, EEM 0.1246, CIBR 0.1154; structurally short BTAL -0.2185, KWEB -0.2138, FXY -0.1831, FXI -0.1431, INDA -0.1415.

The 2026-07-27 verdicts (Phase 167: Gate 1 PASS at 10bp round trip over 650 OOS bars in 130 day-clusters, Gate 2 PASS with static R squared 0.02% fast and 4.9% slow) were measured on the leaked join and are superseded.

## AegisAgent / TradeAgent Reuse Assessment (todo 059, 2026-07-16)

Transfers to a single-user book: a fail-safe default (block new positions if the risk check is unavailable), a hard limit table, an emergency halt that sizing code cannot bypass, VaR and concentration analysis, an audit trail, trade lifecycle management, a confidence-to-allocation curve as a sizing sanity check, scheduled broker reconciliation, and trade groups (a ranked long/short bucket is one group sized, measured and closed together). Needs descoping: the independent risk daemon (an in-process gate suffices), the options-based stress scenarios, multi-broker margin monitoring, the multi-broker order model and the LLM take/skip agent. Ignore multi-tenant, customer-facing reporting, prompt-injection hardening and compliance framing.

## Review finding F9

The intel-10/11 review F9 (`483a90e2a:docs/research/fable-2026-07-03-intel10-11-review.md`): a named PortfolioTrack with zero code is premature architecture; the portfolio constructor waits for evidence. PortfolioTrack is not a track, and construction-layer content waits on the falsification result, not on a scoping event for it.

## Pointers

- `docs/plans/2026-09-26-unified-research-to-production-design.md`: current construction design.
- `docs/research/data-edge-source-thesis.md`: the `cross_sectional_relative_value` thesis and its comparison against `regime_conditional_persistence`.
- `docs/research/construction-verdict-ledger.md`: current construction verdicts.
