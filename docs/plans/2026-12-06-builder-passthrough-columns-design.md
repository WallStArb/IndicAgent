# Builder pass-through columns: bringing the 12 refused columns in (design, 2026-12-06)

Status: groups A, B1, B2 and the trailing flight-quality column (the group C part) are implemented on wip branches, not landed on main: `wip/12col-builder-passthrough` at 892e25c72 and `wip/12col-bc` at c250e0af9; the design was drafted off origin/main d59c1aed8. Lead rulings (indicagent-1f, 2026-12-06): all 12 come in, none dropped; `ctf_momentum` takes the H=252 restart definition; `flight_quality` becomes a new trailing-window column under a new name with APR key `feature.flight_quality.window` and the anchored column stays refused and is deprecated through the UCR path; order is the nine no-value-change columns, then `ctf_momentum`, then the `flight_quality` variant; nothing lands on main until the chain is DONE and the 723 window opens.

## Why the 12 are refused

`registry.builder_path_dependent_source` finds a pass-through marked in `builder_path_dependent` (`macro_pass_through`, `ctf_passthrough`), or a column reading one. The builders: `cross_asset_daily` (`macro.py`) and `ctf_source` (`cross_tf.py`), both `path_dependent=True`.

## Measured (indicagent-f4, synthetic closes, builder run on the last N closes versus the full series, bit-equal from N)

`vix_z` 272, `yield_slope_z` 253, `tip_tlt_ret_z` 253, `hyg_lqd_ret_z` 253, `sb_corr_fast` 31, `sb_corr_slow` 61, `sb_corr_z` 282; `flight_quality` never converges (anchored to the first close). `vix_reversion_product` and `yield_slope_momentum_product` inherit from `vix_z` and `yield_slope_z` through `macro_products`. `ctf_vwap_align` is a rolling `ctf_vwap_window` (20) HTF-bar sign, refused only through the shared `ctf_source`; `ctf_momentum` is an unbounded Wilder RSI (period 14).

## Mechanism (do not use `definition`)

`feature_memory_bars(column) = max(effective_memory, definition_warmup)`. The pass-through `definition` is 0 by design ("the screen starts their clock where the input series begin", `stored_first_row`, corpus gates G2 and G6, `ops_feature_column_screen`): raising it would move those gates. So add a separate Kernel field, `builder_reach: Callable[[FeatureFactoryConfig], Mapping[str, int]] | None`, the reach in the builder's rows of a pass-through output (closes minus 1 for the nine), read only by `feature_memory_bars`/`column_memory_bars`, composed through registry-internal inputs the way `effective_memory_bars` composes memory (a product's reach is its own memory plus the max reach of its inputs, so it includes `momentum_z_fast` and `momentum_reversal_z`). Validation in `KernelRegistry.from_kernels` beside the `builder_path_dependent` check: keys within the kernel's outputs, ints at least 0, an output is in `builder_reach` or `builder_path_dependent`, never both.

Declared reaches (rows, config-driven): `vix_z` `cross_asset_rv_window + vix_zscore_window - 1`; `yield_slope_z` `yield_curve_zscore_window`; `tip_tlt_ret_z` `tip_tlt_zscore_window`; `hyg_lqd_ret_z` `hyg_lqd_zscore_window`; `sb_corr_fast` `sb_corr_window_fast`; `sb_corr_slow` `sb_corr_window_slow`; `sb_corr_z` `sb_corr_window_fast + sb_corr_zscore_window - 1`; `ctf_vwap_align` `ctf_vwap_window`. Source tf other than 1d keeps the existing todo 674 refusal (reach in daily bars).

## Proofs required (lead ruling 4)

1. A stored-slice test: the nine columns' stored 1d values bit-identical before and after on a real slice (read-only DB read of `feature_vectors`, compare against a rebuild from the edited code on the same slice; the slice and symbols named in the commit).
2. The truncation-invariance test per column at the declared reach (the measurement above as a unit test on synthetic closes).
3. A gap-free-history test for `tip_tlt_ret_z` and `hyg_lqd_ret_z`: the coverage guard appends covered dates only, so the reach holds for gap-free history; the test shows a gap breaks bit-equality at the declared reach and states the assumption.
4. `tests/unit/intelligence/test_feature_memory_reach.py` (the reviewed marker list) and `test_pass_through_memory.py` updated to the new lists; determinism proof as the gate rules; opus review; one detached worktree, tip sha reported after each column group.

## Then

`ctf_momentum`: restart the Wilder seed at t minus H (H=252, an APR key), truncation error (13/14)^(252-14), about 2.2e-8; every stored value moves in the last bits; split `ctf_source` so the RSI builder stays path dependent for the old definition or is replaced. `flight_quality`: new column `flight_quality_trailing` (name to be confirmed against `docs/foundation/naming-system.md`), trailing TLT minus SPY return over `feature.flight_quality.window` (default 252), migration for the column and the APR key, UCR candidate row; the anchored column stays refused and is deprecated by `ConceptRegistryService`.

## Handoff 2026-12-06 (indicagent-f4, end of its context)

Branch `wip/12col-builder-passthrough`; the tip sha is in the lead's message. Group A (the nine no-value-change columns) is coded and its tests pass; groups B1 and B2 (`ctf_momentum`, `ctf_vwap_align`) and the trailing flight-quality column of group C are coded on `wip/12col-bc` (c250e0af9); the group C deprecation of the anchored column is not started.

### Done (commit 199017523)

- `registry.py`: Kernel field `builder_reach` (output to a function of the config, rows reached back in the builder's rows), validated in `from_kernels` (own outputs only, never also in `builder_path_dependent`); `KernelRegistry.builder_reach_bars` composes it through registry inputs (a consumer's reach is its own memory plus the largest input reach, never below its declaration); `feature_memory_bars` takes the max of memory, `definition_warmup` and that reach. `stored_first_row` and `definition` are untouched.
- `macro.py`, `macro_pass_through`: `builder_reach` for `vix_z`, `yield_slope_z`, `tip_tlt_ret_z`, `hyg_lqd_ret_z`, `sb_corr_fast`, `sb_corr_slow`, `sb_corr_z`; `builder_path_dependent` now names only `flight_quality`. The two products read these and inherit the reach with no declaration. The builder kernel `cross_asset_daily` stays `path_dependent=True` (flight_quality lives in it); the test that said "marked exactly when its builder is path dependent" now reads "and the column declares no reach".
- Tests: `test_cross_asset_truncation.py` (new: each of the seven is bit-equal on the last reach+1 closes and not on reach; a mid-history TIP or HYG gap leaves the reach unchanged; the value is NaN until the history after a late listing fills), `test_feature_memory_reach.py` and `test_pass_through_memory.py` (reviewed lists, reach per column, product inheritance, refusal still inherited by a synthetic consumer of `flight_quality`, validation of the both-lists case). All pass; `ruff`, `black` clean.

### Corrected finding (the earlier report was wrong on one point)

`tip_tlt_ret_z` and `hyg_lqd_ret_z` do not need a gap-free history. The builder carries the last close forward on a date a series lacks, so every date appends an entry and the reach holds across a mid-history gap (test pins it). Their only start dependence is the NaN window after the ETF's listing. The comment in `macro.py` and the gap test say so; ignore the "gap-free" wording in the earlier sections of this doc.

### Owed before the 723 window

1. The sweep look count moves, which is the point and a ledger matter, not mine to edit: `tests/unit/tools/test_sweep_nlooks.py` fails on its pinned `EXPECTED` (1d 203 measurable and 1,624 looks becomes 212 and 1,696; 1h 205 and 820 becomes 214 and 856; 15m 204 and 1,224 becomes 213 and 1,278; 5m 205 and 1,230 becomes 214 and 1,284). The lead re-derives and rules the declared count (`tools/sweep_nlooks.py`, the sweep recorder's `_inadmissible`) before the pin; then update `EXPECTED`. Also check `scripts/research/determinism/ic_sweep_recheck.py` and `tests/unit/test_ic_sweep_recorder.py` for counts.
2. Stored-slice bit identity (lead ruling 4): no compute function changed in group A (the diff touches declarations only), so stored values are identical by construction; the owed test is a guard, not a discovery. Cheapest form: a test that hashes the builder's outputs on a fixed synthetic series against a recorded digest taken from origin/main, plus a one-off real-slice check (read-only `feature_vectors` for the nine columns on a few symbols and dates against a rebuild on the same slice). Not done.
3. Determinism proof and the opus review of group A; full unit suite on the final head (the registry is imported everywhere); `tools/lint_env_check.sh` before any push to main.
4. Group B: split `ctf_source` so `ctf_vwap_align` (rolling `ctf_vwap_window`, 20 HTF bars) gets a `builder_reach` with no value change, and `ctf_momentum` takes the H=252 restart definition (an APR key, error about 8e-9, every stored value moves in the last bits; the RSI builder for the old definition either stays path dependent or is replaced). `ctf` pass-throughs on a non-1d source stay refused by the todo 674 daily-bars rule.
5. Group C: new column for the trailing-window `flight_quality` (name against `naming-system.md`, APR key `feature.flight_quality.window` default 252, migration with the column and key in one transaction, UCR candidate row); the anchored column stays refused and is deprecated through `ConceptRegistryService`, not deleted.

### Pitfalls found

- Raising a pass-through `definition` moves `stored_first_row` and the corpus gates G2, G6 and the column screen: use `builder_reach`.
- `tests/unit/tools/test_sweep_nlooks.py` style pins derive from the registry, so any admission change moves a counted number: tell the lead before landing.
- The registry module and `macro.py` are in the `ic_measure` job closure and the rebuild key: editing them moves keys, so nothing lands before the 723 window.
- The test tool venv lives only in the main checkout: run `/home/bg/dev/indicagent/.venv/bin/pytest -n 0 -p no:cacheprovider` from the worktree.
