# Tag calibrator taxonomy review (stub)

Date: 2026-07-16. Status: answered; findings T1-T7 fed the tag calibrator design and migrations. Full text: git history before this commit.

Verdict: the taxonomy problems are small and fixable with one data migration plus doc edits; the real blocker is the factor data layer. Baseline: 71 tags in 6 categories (exposure 37, macro_driver 10, signal_role 9, factor_regime 6, sensitivity 5, cycle_position 4); 410 `instrument_tags` rows; `instrument_tags` has no `valid_from`/`valid_to`.

Findings:
- T1 (HIGH): 3 of the 8 specified factor series were not computable (VIX 0 daily bars; USO and DXY not instruments; CL inactive with 0 bars). A phase that silently skipped them would ship holes read as "no loading". Fixes: `dollar_beta` from UUP (7,075 bars); `vol_beta` from the SPY realized-vol z-score already computed in `breadth_vol.py` (owner ruling 2026-07-16); `oil_beta` from an XLE minus SPY long-short.
- T2 (HIGH): `credit_cycle`, `credit_risk` and `credit_beta` are redundant (HYG and LQD carry both tags at near-equal weights). Merge `credit_cycle` into `credit_risk` (keep max weight), ban the alias in the glossary. A univariate HYG regression confirms credit sensitivity for the whole equity book (equity beta), so define the factor as the rate-hedged spread, HYG minus IEF long-short. A falsification engine that confirms everything falsifies nothing.
- T3: keep `gold_beta` (GLD 7,313 bars) as a factor input; seed no gold tag.
- T4 rule: a tag is measurable iff its factor series is constructible from live daily bars. Phase 1: `yield_curve` (IEF-SHY, 3,261 bars), `inflation` (TIP-IEF, not raw TIP, which re-measures duration), `em_flows` (vs EEM), `china_demand` (FXI over KWEB: 7,299 vs 4,724 bars), `semi_cycle` (SMH), `yen_carry` (FXY). Definitional with owner: `geopolitical`, `fed_policy` (SHY returns near constant; holders are the proxy family). Delete `housing_cycle` (sole holder XHB is its own proxy, a self-regression tautology). Keep zero-holder `volatility` (a tag definition costs nothing). Same-index pairs (VWO vs EEM, MCHI vs FXI) are pseudo-tautologies to inventory.
- T5: `spread_leg` (28 rows, 17 with NULL evidence, zero code consumers) is salvaged as definitional by one data migration backfilling structured evidence `{"pair": ...}` (only mechanically recoverable pairs written as fact) plus a boundary-style unit test for pair resolution and symmetry; no pairs table until a consumer exists.
- T6: the calibration loop's `valid_to` expiry write needs `valid_from`/`valid_to` added to `instrument_tags`.
- T7: keep both `macro_driver` and `sensitivity` labels but the measurement engine is category-blind (the contract lives per tag in `factor_series` and `measurement_type`).

Solid, untouched: the earlier F1-F9 review and loop, the exposure category, the three-table layering and the `source` provenance CHECK.

Outcome: `docs/foundation/instrument-tag-registry.md`, `docs/research/stratification-instrument-tag-calibrator.md` (resolved 2026-07-16), Phase 146 context.
