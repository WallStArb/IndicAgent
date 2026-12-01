---
status: pending
priority: P3
filed: 2026-09-30
source: plan 186-15 review (altitude, asset_agnostic invariant)
---

# kernels/macro.py branches on symbol names and timeframe names

## What

`kernels/macro.py` holds `SPY`, `TLT`, `CROSS_ASSET_SYMBOLS` (a six-symbol tuple), `is_spy` and
`is_tlt` (the self-regression exclusion in `build_symbol_beta_series`), and `cross_tf.py`'s
`_compute_cross_tf_divergence` branches on `tf == "5m"`, `"1h"`. The `asset_agnostic` invariant says
asset class is data, not a code branch, and CLAUDE.md's ITR rule says claims about what an
instrument is live in `instrument_tags`, never in hardcoded symbol lists.

## Options

1. Keep: the six proxies are a fixed macro basket and the TF pairs are fixed columns.
2. Read the basket and the factor proxies from `instrument_tags` (point in time), and the TF pair
   per divergence column from config.
3. Read them from an APR JSON list (`alpha.macro.*`) and config, without touching the tag registry.

## Recommendation

Option 2 for membership and the self-regression exclusion (a tag such as `factor_proxy:equity`
and `factor_proxy:rate`), and config keys for the TF pairs of `ret_div_*`. It needs the
point-in-time tag read at the builder edge, not inside the kernel, so the kernel stays a pure
function. Bit-identical for the current universe, since the tags equal today's lists.

## Steps

1. Seed the tags (human source) for SPY, TLT, SHY, TIP, HYG, LQD and the two factor roles.
2. Pass membership into the builders as arguments; delete the constants.
3. Move the TF pair of each `ret_div_*` column into `FeatureFactoryConfig` via APR.

## Status 2026-12-01 (design logs/lead/design-475.md approved; built on wip/rp5, re-pin batch step 3)

Built per the design, stacked on wip/rp4: the six basket roles (`equity`, `long_rate`, `short_rate`, `inflation_linked`, `high_yield`, `investment_grade`) are the code identity (kernel inputs `ref_<role>_close`); membership is the human `macro_basket_<role>` rows of `instrument_tags` (migration 641, seeded with SPY, TLT, SHY, TIP, HYG, LQD, valid_from 2000-01-01 so a horizon before the migration date still sees them), read once at the builder edge as of the run horizon by `features/macro_basket.py` (refuses a missing role, two members, an instrument in two roles, or a member with fewer 1d bars than the beta windows need). The builders take the equity and long-rate member symbols as arguments and the daily-grid kernels read them from two constant externals, so no kernel module names a ticker; the basket enters every unit's input digest. No stored value moves (seeded to the old constants; the kernel parity goldens did not move).

Step 3 (the `ret_div_5m_1h` and `ret_div_1h_1d` timeframe pairs into config) is closed as not needed (lead 2026-12-01): the pairs are column identities, not a hidden symbol list, and moving them would rename stored columns for no data gain.
