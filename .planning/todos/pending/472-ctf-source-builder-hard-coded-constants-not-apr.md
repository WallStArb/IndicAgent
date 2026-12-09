---
status: pending
priority: P3
filed: 2026-09-30
source: plan 186-15 task 2 (moved code kept byte-identical)
---

# The CTF source builder holds hard-coded numbers that belong in APR

## What

`_build_ctf_series` (`src/intelligence/features/kernels/cross_tf.py`, moved unchanged from
`services/backfill_feature_factory.py` by 186-15) carries numeric values that CLAUDE.md's APR
mandate says must be `config_state` keys: the rolling window of the HMM observation's volatility
term (`deque(maxlen=20)`), the volatility it uses before two returns exist (`0.005`), and the
guards `1e-10` on the VWAP, price and log floors. `ctf_regime_align` is 0.0 or 1.0 from the state
the forward pass picks, so a change to any of them moves stored CTF values.

The 186-15 move was held byte-identical against the golden fixture, so the constants were not
migrated there. `_HMM_K` and the forward step live in `feature_cache.py` and have the same
question.

## More hard-coded numbers found by the 186-15 altitude review

Same mandate, same byte-identical seeding rule:

- `cross_tf.py`: `deque(maxlen=20)` and the cold-start volatility `0.005` (above), plus the `1e-10`
  guards.
- `vp_sr.py`: the S/R strength cap `2.0` and the default S/R lookback `_SR_DEFAULT_LOOKBACK = 120`
  (one named module constant since the 186-15 review, not an APR key). It is the fallback for a
  tf missing from `sr_lookback_by_tf` and the floor of the S/R kernel's declared memory
  (`_sr_max_lookback`), so both the default and the per-tf `sr_lookback_by_tf` fallback must become
  `feature.sr.*` APR keys (the per-tf map is already `feature.sr.lookback_by_tf`; add the default
  beside it), read through `FeatureFactoryConfig`. Seed 120 so the golden stays identical. The S/R
  kernel's `code_content_key` and memory depend on the value, so changing it after the move
  discards resumable ic_engine cells and changes declared memory: edit it only with no corpus run
  live or resumable.
- `feature_cache.py` (legacy, frozen): the `_HMM_*` transition, emission and prior tables that
  `_hmm_forward_step` reads; `ctf_regime_align` inherits them. They move with the helpers in
  todo 476 and become APR JSON (a behavioral list with a warning that changing it invalidates
  stored `ctf_regime_align`).

## Fix

Seed `alpha.ctf.*` keys (window, cold-start volatility) with the current values in a migration,
read them through `FeatureFactoryConfig`, and let the golden stay byte-identical because the seeds
equal today's numbers. Decide the `1e-10` floors with the other numerical guards
(`EPS` in `_primitives.py`) rather than as tunables. Migration number above the highest file in
`production/migrations` at the time.

## Status 2026-11-24 (todo consolidation pass)

The HMM half is obsolete: `ctf_regime_align` was deleted (f396f9e27) and todo 476 is done; the CTF window is now `feature.ctf.vwap_window`.

The `1e-10` guards in `cross_tf.py` are mathematical guards, exempt from the APR rule (CLAUDE.md); they are not seeded as keys and belong to the single `EPS` cleanup in todo 680 (decided 2026-11-26, owner lead loop). Open here: the S/R default lookback 120 and strength cap 2.0 in `vp_sr.py`.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

Remaining non-APR numbers (the HMM part is gone): the S/R default lookback 120 and strength cap 2.0 in `vp_sr.py` (seed equal APR values; the `1e-10` guards are mathematical, exempt, and go to todo 680's `EPS` cleanup). Edits the rebuild code key: lands after the corpus rerun. Re-pin batch step 3 (todo 723).
