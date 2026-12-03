---
status: completed
objective: O1
priority: P2
filed: 2026-11-28
source: lead indicagent-03 ruling 2026-11-28 on the re-pin batch review (todo 684)
---

# The column screen judges dividend_yield on its known windows only

## What

With todo 684 the stored `dividend_yield` reads Yahoo, then Massive coverage, and is NaN wherever a recorded Massive gap or a late-declared event leaves its trailing window holding an unknown date (17,871 gaps on 4,436 names; 272 late events on Massive-only names). That NaN is the `no_fill` invariant working. The screen judged the column as if the only unknown were before coverage starts: G2 clocked from coverage start plus `window - 1` (a gap inside the first window flags the name; up to 2,633 names), and G6 counted every NaN past the clock in the pooled NULL share.

## Ruling (lead, 2026-11-28)

The screen derives the declared-unknown rows from the factory's own rule: `dividend_window_state` runs the factory's `reconciled_amounts` over each covered name's 1d bar dates with the same coverage sources, gaps and late flags (`coverage_sources`, the one assembly both use). G2 clocks from the first row whose trailing window is fully known; G6 leaves out the rows past that clock (and past the declared warmup) whose window holds an unknown date, and fails any name holding a finite value on more rows than its known rows (a fill, judged per name). No threshold moves. The object-like alternative (judge only "entirely NULL") was ruled out: it would hide a real compute NaN.

## Draft ledger line (the lead appends it when the batch lands)

`## <date letter>: the column screen judges dividend_yield on its known windows; no threshold moves (todos 684 and 692; lead ruling, owner veto reserved)`

Body: With todo 684 the stored `dividend_yield` follows the research snapshot's coverage rule (Yahoo, then Massive, each span minus its recorded gaps; a Massive event declared after its ex-date is unknown at its date), so it is NaN, by `no_fill`, on every row whose trailing `feature.dividend_yield.window` holds an unknown date: before coverage, inside and after a recorded gap, and after a late declaration. `scripts/ops/ops_feature_column_screen.py` now derives those rows from the factory's own `reconciled_amounts` over each covered name's daily bars (`dividend_window_state`): G2 clocks the column from the first fully known window, and G6 leaves out the declared-unknown rows past the clock and the declared warmup, and fails any name holding a finite value on more rows than its known rows (judged per name, so one name's fill cannot hide another's NaN in the pooled share). A NaN inside a fully known window still counts against G6, and a value where the input is unknown fails it. `threshold.pilot_gate.warmup_gap_bars` and `infra.corpus_rerun.max_null_fraction` are unchanged; the object-like alternative (gate only an entirely NULL column) was rejected because it would hide a real compute NaN. The screen is outside `rebuild_code_key`; the change lands with the re-pin batch of todos 691, 684, 697, 696 and 700 (697: `ConfigService.set` stores only a string its type parses back, and one `decode_value` serves every config reader; 696: `ConfigService.set` writes under the migration 632 APR guard; 700: every reader of a stored config value decodes it by its schema type through `src/config/apr_read.py`, and migration 634 retires the unread `alpha.regime.equity_model_enabled`; 710: the `days_to_month_end` kernel output and `FeatureVector` field, dropped from feature_vectors by migration 425, are deleted, and the IC measure names missing features). The batch moves `rebuild_code_key` from 487f4ab434df to 24513ef6740e (150d22633f3c before 710 joined, on origin/wip/repin-batch-r2 2b267e023; df3c7e0102ca with 710; 24513ef6740e after the lint fix to `apr_read.apr_int`, de7108dc7; the lander recomputes it on the final base and writes that key here). No counted test, spec or recorded statistic is touched.

## Scope (built in the re-pin batch)

- `src/intelligence/features/kernels/dividend.py`: `coverage_sources`, the one assembly of a name's sources; the factory's `build_daily_records` uses it.
- `scripts/ops/ops_feature_column_screen.py`: `dividend_window_state` (pure) and `dividend_window_states` (one streamed pass over the 1d rows in key order, no full-universe name array); the old before-coverage clock and its query are deleted; `null_share_gate` takes `declared_unknown`.
- Tests: the state function (first window, a later gap, a late event, no source, the warmup floor); a gap inside the first window does not flag G2; a real compute NaN in a known window still fails G6; a value on unknown rows fails G6.

## Closes

When the first run at the new pin passes `feature_complete` with these rules (or fails only on cells this does not explain).

## Status 2026-12-01 (landed in the re-pin batch)

Landed on main in the re-pin batch (792c1f67c, batch tip e0055dd4b); the ledger line is appended as 2026-11-30a. Closes, per its Closes section, when the first run at the new pin passes `feature_complete` with these rules, or fails only on cells this does not explain.

## Closed 2026-12-03 (lead e2)

Run 0380ad27-d0d0-4119-aec9-3fdcc130d746, the first run at the new pin to finish, passed its `feature_complete` screen at 2026-12-03T19:17Z: failing columns G1 0, G2 0, G3 0; G6 failing columns 0; stale rulings 0 (`logs/lead/closures-dd6898ae.out`, PASS lines at 19:17:31Z). Run dd6898ae, named in the row above, was replaced by 0380ad27 because its pinned screen predated ledger 2026-12-03g (e97cccc1e).
