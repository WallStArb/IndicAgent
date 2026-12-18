# Instrument Tag Auditor (stub)

Status: stub 2026-12-18. Design history; Phase 146 (TAG-01) shipped 2026-07-17. The canonical doc for the live schema, the TagCalibrator's 3-pass engine, consumers and known gaps is `docs/foundation/instrument-tag-registry.md`. The full prior text is in git history: `git log --follow -- docs/research/stratification-instrument-tag-calibrator.md`; last full commit `b1ffe15d8`. Cited by the registry doc, `docs/research/concept-governance-registries.md`, `docs/research/tag-calibrator-phase2-regime-conditioning.md`, `docs/ideas/itr-extension-opportunities.md` and completed todos 077 and 111. References to the old chain and ic_engine below are historical.

## Problem and philosophy

`instrument_tags` held human-asserted priors with no measurement procedure, p-value, lookback or expiry. Tags are hypotheses; the system tests hypotheses and stores survivors. Human tags (`source='human'`) are seed priors and are never auto-expired; the calibrator writes `source='empirical'` rows beside them. The Simons critique: a small set of measurable primitives (linear betas against SPY, TLT, GLD, HYG, dollar, vol, oil, KWEB and the IEF/SHY curve; `lead_lag`; `regime_mutual_information` against HMM regime state; upside, downside and crisis betas; Hurst, lag-1 autocorrelation, vol-of-vol, skewness; `beta_stability`), with most tags derivable as threshold queries on that vector. The count of "8" meant "a small measurable core". The `cycle_position` tags (migration 121) are definitional priors, never empirically validated.

## Design kept

- Schema layering `tag_vocabulary` / `instrument_tags` / `instrument_annotations`; provenance `human | empirical | ai`; temporal validity (`valid_from` / `valid_to`); a promotion path from AI annotation to tag.
- `tag_vocabulary` gains a measurement contract (`factor_series`, `measurement_type` in beta_regression, correlation, cross_correlation, mutual_information, definitional; `lookback_days`; `half_life_days`). The `regime_classifier` tag is measured by `mutual_information` against HMM regime state. Phase 2 adds regime conditioning, `(symbol, tag, regime)`.
- Forward reference (2026-07-04): hierarchical tags and basket factor series, with `parent_tag`, are in `docs/research/stratification-security-classification-hierarchy.md`; strict GICS-style classification stays out of the tag table.

## Fable 5 Review (2026-07-06) - the revised loop

Verdict: right diagnosis and layering, under-delivered engine. Findings:

- F1 multiple testing: about 1,600 simultaneous tests per run (80 symbols, about 20 measurable tags), so one run-level BH-FDR (`passes_fdr`, `bh_adjusted_p`) replaces per-tag alpha. BH stays valid under positive regression dependence; if factor-series collinearity (TLT/IEF/SHY; VUG/VTV/MTUM) ever proves material, ic_engine's cluster-representative refinement is the in-house pattern to borrow. Not needed for v1.
- F2 wrong null: keep a tag only if `passes_fdr` and `|loading| >= loading_threshold`; expire only after 3 consecutive failing runs.
- F3 `weight = |beta|` violated the live `[0, 1]` CHECK: add a signed standardized `loading` in `[-1, 1]` and set `weight = |loading|`.
- F4 reuse `ic_math.py` and add `factor_math.py`; HAC standard errors are required.
- F5 a next-run confirmation shares about 97% of its window, so discovered tags need 63 days of disjoint data.
- F6 silent biases: F6.1 skip self-regression (TLT on TLT); F6.2 roll-adjust futures factor series; F6.3 Phase 2 sample starvation, a per-stratum minimum N (`alpha.tag_auditor.min_sample_n`, default 60) with Phase 2 multiplying tests to about 14,000 per run, so F1 is a hard prerequisite; F6.4 label cardinality `{tag, outcome}` only.
- F7 half-life story: per-instrument half-life from `beta_stability`, clamped 30 to 365 days; F8 the full-matrix loop is Phase 1, which gives BH-FDR an honest denominator; F9 rename to `TagCalibrator`, extend `BaseBatch`.
- APR keys introduced: `alpha.tag_auditor.fdr_alpha` 0.05, `expiry_consecutive_fails` 3, `discovery_oos_days` 63, `min_sample_n` 60, `hac_max_lag` 5, `half_life_min_days` 30, `half_life_max_days` 365.

## Regime conditioning (Phase 2)

Phase 1 computes unconditional betas. Phase 2 makes the `instrument_tags` key `(symbol, tag, regime)` instead of `(symbol, tag)`, because a beta such as XLU's `rate_sensitive` differs materially between high-vol and low-vol regimes. Connecting instrument betas to HMM state is the long-term implementation that supersedes the `cycle_position` definitional priors.

## Sequencing

Phase 1 is F8's full-matrix loop with F1 to F4 and F6.1 to F6.2 built in (cheap at design time, expensive to retrofit), plus F5's out-of-sample confirmation gate, since discovery is day-one behavior. F7's stability-driven half-life is Phase 1.5. Phase 2 is unchanged in intent, gated on F1 by construction and on F6.3's per-stratum sample gate.

## Open questions

- Signed magnitude access: resolved by F3.
- Instrument-structural-state conditioning (2026-07-02), for example a convertible bond's moneyness, is distinct from market-regime conditioning; not built, and no such instrument was in the universe.
- Whether the 6-category `tag_vocabulary` taxonomy is sound (todo 041): four problems found (`signal_role` as a relational fact, `cycle_position` marked active, `macro_driver` overlapping `sensitivity`, no sector granularity). Resolved 2026-07-16 in `docs/research/fable-2026-07-16-tag-calibrator-taxonomy-review.md`: `credit_cycle` and `credit_risk` merge, `spread_leg` is fixed by a data migration, and three of the original eight factor series (VIX, USO, DXY) had no usable data and were replaced by proxies.
