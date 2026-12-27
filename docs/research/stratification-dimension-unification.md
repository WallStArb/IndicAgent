# StratificationDimension - A Unified Conditioning Layer (stub)

**Superseded 2026-12-26:** the contract is dropped; the rule that a new axis must beat scrambled data stays ([design](../plans/2026-12-26-macro-sector-regime-layer-design.md)).

Status: stub 2026-12-18. Draft design from the v3.15 era (Phase 144 `regime_group` producer complete 2026-07-22; Phase 145 formalization unblocked, not yet started). The full prior text is in git history: `git log --follow -- docs/research/stratification-dimension-unification.md`; last full commit `38545a86a`. Migration 327, the glossary, `docs/foundation/instrument-tag-registry.md`, deferred todos 038 and 135, pending todo 747 and several research and idea docs cite this path.

## The idea

Two unrelated services produced a causal per-bar regime label: the per-symbol HMM (`feature_vectors.regime`, grain per symbol and timeframe) and the cross-sectional model (`market_regimes`, keyed `(regime_group, tf, ts)`, label column `regime_label`). Backlogs of further candidates had no shared contract. The proposal was to name the concept (a stratification dimension), put it behind one provider contract, and decide which conditioning is true empirically, with the same measurement machinery that governs features. The contract:

```
StratificationDimension: name, grain (per_symbol | cross_sectional), labels,
  causality_basis (deterministic | expanding_window | fitted), compute(...), score(...)
```

- A `fitted` provider must declare its fit window. `score()` exposes the continuous value (percentile rank, HMM posterior) because the orthogonality gate runs Pearson on continuous values.
- Label identity invariant: a label is meaningful only as a `(dimension, label)` pair. `feature_ic_scores.regime_scope` (cross_sectional, pooled, symbol_hmm) is the shipped special case, not a dimension name.
- Why it mattered: PrecedentEngine's `retrieve()` hard-filters on labels, so a bad label silently pollutes every neighbor set, while IC only stratifies and dilutes. Per-symbol dimensions stay columns on `feature_vectors`; cross-sectional ones stay rows in `market_regimes`; promotion state lives in `concept_registry`, provisionally one row per (dimension, regime_group), not on the provider.

## Governance: each dimension earns its cells

Three gates in order, cheapest first. A dimension passes or fails per `regime_group`, and incumbents are re-measured each epoch, not grandfathered.

0. Structural redundancy pre-filter. Reject a candidate already represented in a live dimension. Hurst and autocorrelation-sign were rejected this way against the HMM's `momentum` and `vol_of_vol` inputs; item 15 of the 2026-08-12 pass reopened that, because the incumbent was found not to separate on trend (filed as todo 303, a pre-registered null-arm re-test).
1. Orthogonality study. Pearson (or normalized mutual information) against every live dimension, gated at `alpha.regime_stratification.max_correlation`, no default asserted until the first study runs. `volatility_pct` and `dispersion` are exempt from this gate.
2. Substitution test (partial IC). `IC_partial = Corr(X_bar, Y_forward | S_candidate)`. Compute the candidate on 3 to 5 symbols first; stamp labels; compare IC Sharpe stratified by (incumbent state, candidate state); pass if IC Sharpe rises by more than 10% in at least one joint cell with more than 20,000 bars. Only then run the full corpus.

Standing rule from Phase 171/172 (item 14): the incumbent HMM's K=5 labels, named trending_up, ranging and trending_down, separated on volatility, not trend. The fix is `feature_vectors.regime_volatility` (K=3). No separation number is trusted unless it clears a pre-registered null-arm control on scrambled data. Axis selection is learned: the ensemble keys weights on the stratification with the tightest CI per predictor, and a combination that starves a cell below `alpha.ic.min_obs_per_regime` is inadmissible. Percentile-rank is the default mechanism before any new HMM.

## Candidate dimensions (candidate table)

- Live: `hmm_price_vol` (per-symbol HMM), `cross_sectional_equity` (9-label VIX-proxy by breadth model).
- Percentile-rank candidates: `volatility_pct`, `dispersion`, `factor_regime`, `volume_pct`, `skew_tail`, `session_position` (deprioritized), `term_structure` (blocked: no VIX or VX bars, no roll tracking, and a single rolling front-month series cannot give a curve).
- Correlation regime (todo 076, mean pairwise correlation percentile; predicted lower cross-sectional IC in the top decile), liquidity regime (median dollar volume percentile; tests immediacy-provision), and posterior-weighted IC (soft stratification, a variance-reduction refinement). Todo 038 computes a related correlation structure for a different end use.
- Later results for the percentile-rank and trend candidates (todos 303 and 304) are in `docs/research/measurement-per-symbol-percentile-rank-candidates.md` and `docs/research/measurement-per-symbol-trend-regime.md`.
- HMM-engine candidates E1 to E4 (volatility structure, volume character, factor style, flow and positioning), each gated on its percentile-rank equivalent; non-HMM scalars (corporate events, GEX, supply chain) and `ood_distance` (must never feed back into `retrieve()`).

## Formalization revival note and open items

Once Phase 144's D-05 verdict landed (2026-07-22: F1 not triggered, F2 triggered for rates at 15m and 5m), the next step was to write the contract as real code, ratify the `concept_registry` row grain, and scope which candidates to plan. Todo 026's gate showed HMM label quality is asset-class-dependent (SPY gap +0.024; TLT gap -0.003). The pre-committed fallback for a weak class is demotion to shadow, not a per-class HMM. Todo 135 asks whether the cross-sectional grid shapes themselves were ever selected statistically. Open questions on OOD handling (stratum first, conviction cap second) and widening the todo 026 gate to one symbol per `regime_group` were left unresolved.

Related: `docs/research/concept-unified-registry.md` (domain vetting) and `docs/research/concept-governance-registries.md`.
