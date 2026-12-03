---
status: completed
objective: O1
priority: P2
filed: 2026-11-28
source: ledger 2026-11-27c (column screen of run dcb7caa4), lead indicagent-03
---

# Declare the measured zeros of the trend trio and ob_mitigation_pct, and make "no legs" absent

## What

Run dcb7caa4's `feature_complete` screen failed G3 on 441 undeclared measured zeros (ledger 2026-11-27c, the investigator's classes 2 and 3): `ob_mitigation_pct` on 183 names and `trend_direction`, `trend_leg_count` and `trend_duration_bars` on 86 names each. The ledger ruled them disclosed (`RULED_DISCLOSED` in `scripts/ops/ops_feature_column_screen.py`, `*` names) until the next re-pin declares them.

- `ob_mitigation_pct` 0.0 is the measured share "nearest order block untouched since its impulse". Its one fill path, a zero-width block, is unreachable (a block candle closes strictly away from its open).
- The trend trio is 0.0 on two different things: a tie (legs exist, as many rise as fall: a measured balance) and "no legs" (swings exist but no pair differs: nothing to count). The second is an undefined value stored as 0.0, against `no_fill`, together with `trend_strength`, whose 0/0 was also filled 0.0. At most 353 of 19,744,193 finite 1d rows were no-legs zeros (ledger 2026-11-27c).

The mechanism exists: `Kernel.zero_is_state` and the G3 exemption landed with todo 584 item 4 (4c, ac32408ab; the design is todo 474's option 2). This todo only adds the four outputs; nothing in 584 or 474 scoped them, so there is no overlap to close.

## Scope

- `kernels/smc.py`: `ob_mitigation_pct` in the order-block kernel's `zero_is_state`, its reason in the code; the zero-width block NaN instead of 0.0 (no stored value moves: unreachable).
- `kernels/vp_sr.py`: no legs returns the trend leg outputs (`trend_direction`, `trend_strength`, `trend_leg_count`, `trend_duration_bars`) absent (None: NaN plus the `_is_none` flag, the object-dependent convention), the swing geometry (`structure_integrity`, `price_position`) still measured; a tie keeps 0.0, and the trio joins the swing kernel's `zero_is_state` with the reason.
- The two G3 rulings are deleted in the same commit (the screen's unit test fails while a declared column is still ruled).
- Tests: no legs absent and a tie a measured zero; the object-and-zero contract list gains the four columns.

## Landing

Moves `rebuild_code_key()` (487f4ab434 to the batch's key), so it lands with the re-pin batch on the lead's word, after the 1d IC measure of the successor run, and every later new run recomputes. Closes when the next run's `feature_complete` screen passes G3 without the deleted rulings.

## Related

Ledger 2026-11-27c; todo 584 item 4 and todo 474 (the zero_is_state design); todo 684 (rides the same re-pin).

## Status 2026-12-01 (landed in the re-pin batch)

Landed on main in the re-pin batch (b4ba4f566, batch tip e0055dd4b; `rebuild_code_key` 24513ef6740e). Remaining condition, as the Landing section says: closes when the first run at the new pin passes its `feature_complete` screen at G3 without the two deleted rulings. Ledger 2026-11-30a records the screen change.

## Closed 2026-12-03 (lead e2)

Run 0380ad27-d0d0-4119-aec9-3fdcc130d746, the first run at the new pin to finish, passed its `feature_complete` screen at 2026-12-03T19:17Z: failing columns G1 0, G2 0, G3 0; G6 failing columns 0; stale rulings 0 (`logs/lead/closures-dd6898ae.out`, PASS lines at 19:17:31Z). Run dd6898ae, named in the row above, was replaced by 0380ad27 because its pinned screen predated ledger 2026-12-03g (e97cccc1e).
