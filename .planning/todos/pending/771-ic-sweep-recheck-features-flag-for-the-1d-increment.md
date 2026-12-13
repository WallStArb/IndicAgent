---
objective: O1
status: pending
priority: P2
filed: 2026-12-12
source: ledger 2026-12-12a (lead a6fb49)
claimable: false
claimable_after: the scope-1d run's 1d record completes
---

# Add --features to ic_sweep_recheck for the 1d increment

## What

Ledger 2026-12-12a declares a 1d increment of 336 looks (42 columns with no recorded 1d cell, measured with `--features`, horizons 1, 5, 21, 63) on run 1680b3ed-f749-4a11-83f3-0a6db3cbae4c. `scripts/research/determinism/ic_sweep_recheck.py` has no `--features` option, so those cells cannot be rechecked bit for bit. The old 1,624 record (run 0380ad27) cannot be rechecked either once `stage_1d` rewrites its rows; its last recheck is a PASS on 2026-12-08 (648 cells, 0 mismatches).

## Done when

- `ic_sweep_recheck.py` accepts `--features` and recomputes the increment's cells against the recorded values.
- A recheck of the increment reports its cell count and 0 mismatches, quoted in the landing commit.
- A test covers the option; research-code edits carry the determinism proof (CLAUDE.md, Key rules).

2026-12-13: run 1680b3ed is superseded; the record is on run 8432096a-08f9-45b7-8679-8b644afd5e53 with 272 attempts (ledger 2026-12-13a, eight market-wide columns unmeasured). The flag is built; owed: the live recheck of that record (command in logs/lead/handoff-a6fb49-1212.md).

## Recheck command (confirmed by review, 2026-12-13; supersedes the handoff's)

A heavy job, not yet run. `<tree>` is a clean worktree holding the 746 tooling, at or after the
recorded commit; `<columns>` is the list below.

    PYTHONPATH=<tree> .venv/bin/python <tree>/scripts/research/determinism/ic_sweep_recheck.py \
        --worktree <tree> --replay-head \
        --code-commit 20ecbf6e6c7c94322a4acc12c0074edceaacaaa7 \
        --features <columns> --admitted-columns 42 --features-digest

The 42 columns of ledger 2026-12-12a, comma separated, no spaces:

    above_wk_vwap,abs_ret_autocorr_1,adx,ctf_momentum,ctf_vwap_align,flight_quality_trailing,gap_filled,garch_ratio,hma_slope_z,hurst,hyg_lqd_ret_z,momentum_trend_product,momentum_vol_regime_product,nearest_level_dist_atr,opening_gap_pct,prior_session_close_dist_atr,prior_session_high_dist_atr,prior_session_low_dist_atr,quarter_momentum_product,ret_autocorr_1,ret_autocorr_5,reversion_hurst_product,sb_corr_fast,sb_corr_slow,sb_corr_z,shannon,streak_z,tip_tlt_ret_z,variance_ratio_fast,variance_ratio_momentum_product,variance_ratio_slow,vix_reversion_product,vix_z,vwap_dev_sigma,vwap_dev_sigma_velocity,weekly_pivot_dist_atr,weekly_r1_dist_atr,weekly_r2_dist_atr,weekly_s1_dist_atr,weekly_s2_dist_atr,yield_slope_momentum_product,yield_slope_z

