---
gate: "the next feature rebuild"
priority: P3
filed: 2026-09-30
source: plan 186-15 review (altitude, no_fill invariant)
---

# Kernel outputs fill a neutral value where the quantity is undefined

## What

The `no_fill` invariant (missing is NaN) holds at the input edge (186-12 made the macro inputs NaN)
but not inside several kernels, which return a neutral number for "undefined". Each of these is
stored as a real reading:

- `poc_dist_atr` 0.0 when there is no POC or the ATR is invalid; `va_position` 0.5 when the value
  area has zero width (`vp_sr.py`, `_NEUTRAL_VP_EXTRA`).
- S/R distance, strength and age columns 0.0 when no pivot cluster exists (`_SR_FALLBACK`).
- `_SWEEP_FALLBACK` and the other SMC fallbacks return 0.0 for "no sweep ever", "no OB in window".
- `cross_tf.py`: `htf_last_log_ret[0] = 0.0` (the `_build_ctf_series` docstring says the first
  bar has no prior bar), `ctf_vwap_align` is computed from closes when a window has no volume
  (VWAP filled with the close), and the `ext_ctf_*` inputs are 0.0 before the first HTF close.

Some of these are a meaningful zero ("no sweep" is a state), some are not ("no POC" is not a
distance of 0). The registry cannot tell them apart, so a consumer cannot either.

## Options

1. Keep the fills and document each. No change to stored values; the ambiguity stays.
2. Undefined is NaN everywhere; the states that are real zeros keep 0.0.
3. Undefined is NaN by default, and a kernel may fill a neutral value only by declaring a
   `neutral_reason` on the output, enforced in the registry (a test lists every declared reason).

## Recommendation

Option 3, together with the nullable-column decision of todo 463 (the `FeatureVector` fields are
non-nullable floats, so NaN cannot be stored until that lands). It changes stored values, so the
golden fixtures regenerate in their own commit with the reason in the message, after a
per-column review of which fills are real states. Do it inside the 186-25 rebuild window so the
regenerated columns are written once.

## Steps

1. List every fill with its state (real zero or undefined) in a table in the todo.
2. Add `neutral_reason` to the `Kernel` output contract and the registry check.
3. Switch the undefined ones to NaN behind a failing test per column.
4. Regenerate the goldens in a separate commit; run the IC impact check on the changed columns.

## Cold-start fills still inside kernels (2026-11-03, noted at 584 4c landing ac32408ab)

`_ret_skew_z_series_full` and `_ret_acf1_z_series_full` (`kernels/price.py`) prepend zeros for
the cold window, and `_vol_trend_ratio_series_full` (`kernels/volume.py`) returns 1.0 before
`vol_trend_slow` bars. All three sit inside the kernel's declared memory, and
`effective_memory_bars` composes memory through upstream kernels, so the rebuild masks them
(products such as `vol_skew_product` inherit the mask): no stored value is wrong, which is why
they did not ride 584. The hazard is any consumer that reads `compute_kernels` output without
the warmup mask. Fix: NaN for the cold prefix, the 4b-1 cold doctrine.

## Status 2026-11-24 (todo consolidation pass)

VP, S/R, sweep and pool fallbacks are now None (8df1ac702, `vp_sr.py:57,222`, `smc.py:462`); `zero_is_state` exists (ac32408ab). Open: `cross_tf.py:118,294-300`, `price.py:315,334`. Tier corrected to P3.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

Most fills are fixed (8df1ac702, ac32408ab). Left: the first HTF bar's zero return, `ext_ctf_*` 0.0 before the first HTF close, and the masked cold prefixes in price and volume. Kernel edits: they belong to the post-rerun code window. Materiality unclear.

## Merged from todo 680 (triage 2026-12-13)

- [ ] (680) `vol_ratio` in `kernels/price.py` writes 1.0 on a zero-variance window where CCI writes NaN; undefined is NaN.
- [ ] (680) The Shannon entropy bin count (`kernels/_cache_state.py`, `n_bins=10`) is a tunable with no APR key.
