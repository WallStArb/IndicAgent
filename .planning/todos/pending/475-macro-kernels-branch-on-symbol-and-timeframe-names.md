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

## Status 2026-12-02 (built on wip/rp5b, lands after the counted sweep)

Built per `logs/lead/design-475.md`: the six role names, membership as ITR tags (migration 641, human source, `macro_basket_<role>`), `read_macro_basket` at the builder edge once per stage, the role-to-symbol map in every unit's input digest, and the self-regression exclusion against the equity and long-rate members. Commits a16a0e3e0, c125d8a5d and d031a1c28 on `origin/wip/rp5b` (head d031a1c28 at the 2026-12-02 rebase onto 4a48045c8). The stack moves `rebuild_code_key` and every unit's `input_digest`. An independent review found nothing material.

The lead ruled on 2026-12-02 (indicagent-e2): land as built with the rp5b stack after the sweep; the role names stand; the basket map enters the input digest, not the `apr_snapshot`; a later re-pin. The TF pairs of `ret_div_*` stay as column identities (design note point 5; step 3 above is not needed).

Follow-ups, each outside this build:

1. The column screen's self-regression rulings (`scripts/ops/ops_feature_column_screen.py`, formerly hardcoded SPY and TLT) name the equity and long-rate roles and resolve from the basket: one commit on the rp5b stack, not pushed.
2. [727](727-macro-basket-reader-history-coverage-and-membership-by-date.md): the reader applies one as-of-horizon read to all history; a member swap is forbidden until 727 lands.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

`kernels/macro.py` and `residual.py` still hardcode SPY/TLT and the six-symbol basket. Move membership to ITR tags read at the builder edge, bit-identical. Edits the rebuild code key: lands after the corpus rerun. Re-pin batch step 3 (todo 723). Built on wip/rp5b 2026-12-02 (migration 641; reviewed clean; ruled by the lead); lands with the rp5b stack after the sweep.
