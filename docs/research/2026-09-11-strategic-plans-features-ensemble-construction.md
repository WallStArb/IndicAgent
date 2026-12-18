# Strategic plans - features, ensemble, trade construction (2026-09-11)

Status: stub 2026-12-18. Frozen design and priority record as of 2026-09-11; all four priority items are closed. The full prior text is in git history: `git log --follow -- docs/research/2026-09-11-strategic-plans-features-ensemble-construction.md`; last full commit `9843888f1`. Current verdicts are tracked in `docs/research/construction-verdict-ledger.md`. Migration 333 (`source_doc`) and the ledger cite this path. Migration 333 calls the `bars_since_high_fast` verdict "item #2" (the priority numbering); the ledger and the summary cards use the graveyard numbering (#4). Both are shown below.

The doc merged two Fable dispatches run from one interactive session on 2026-09-11. The second was a deliberate correction to a priming risk in the first: it presented the six graveyard constructions as neutral facts and asked for an independent verdict on each.

## The four verdicts

Priority item numbers on the left; graveyard numbers (the ones citers use) on the right.

1. Bucketed retest of `alpha_score_residual` (graveyard #3): FAST-KILL. The question was whether a family-level effect (p=0.002, stable across three temporal thirds, 0 of 231 symbols clearing their own per-symbol correction) survives a pre-registered coarser grouping.
2. Regime-gated `bars_since_high_fast` / `bars_since_low_fast` (graveyard #4): CLOSED. See the artifact finding below.
3. Same-sector single-name `cointegrated_pairs_residual` screen (graveyard #5): CLOSED. 0 of 471 same-sector single-equity pairs qualify, a stronger negative than the original 0 of 6 broad ETF pairs.
4. Reuse `cross_sectional_spread_tracker.py` with a new ranking feature (graveyard #6): no path forward. It was gated on item 2 or 3 producing a clean substitute feature, and neither did. The tracker is deleted.

## Regime-taxonomy averaging artifact

The premise for the second priority item (graveyard #4) was a regime-stratified IC of 0.11 on average, with 46+ of 187 symbols significant, against an unconditional net-negative result. It decomposed into an artifact of averaging across four incompatible regime taxonomies, dominated by a 52-day event-clustered commodity cell. Low beta and R squared (0.19 and 0.085) had already ruled out beta contamination. Per-cell numbers are in the ledger row for `bars_since_high_fast_xs_ls_h5`.

## Settled in the same pass

- `range_pct_fast` cross-sectional long-short: the beta-stripped residual was the test performed and lost money at every one of 9 cost combinations.
- `alpha_score` and Phase 148: the Gate-1 pass was selection-inflated (140 cells chosen from 640 by the same FDR procedure) and 100% sign co-firing meant no real breadth.
- `ctf_momentum`: after the lookahead fix point IC fell from +0.0746 to +0.0047 with a confidence interval crossing zero.

## Ideas not run

Carried forward as ideas, not verdicts: a curated 20 to 30 term interaction layer (todo 037 pilot cleared 22.2% of 864 cells at BH-FDR; see `docs/research/intel-feature-interaction-factory.md`), a shallow tree or GBM pilot on the 7 MP axes, labelling the 5 unidentified MP axes, and multi-asset time-series momentum (blocked then because the 22 registered futures and FX instruments had no bar rows).
