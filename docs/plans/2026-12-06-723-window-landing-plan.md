# The 723 window landing plan

Status: proposed 2026-12-06, approved by the lead; dry-run section rewritten 2026-12-06 with todo 44 group 2 (indicagent-4b). Sequences the merges of the re-pin batch (todo 723) and the 12-column, anchored and ridge-book branches. Nothing here has landed.

## Inputs (tips read from origin on 2026-12-06)

| Branch | Tip | Notes |
|---|---|---|
| `wip/batch-723` | 51e908051 | 25 commits, 186 behind main; migrations 640, 641, 648, 649 |
| `wip/12col-builder-passthrough` | 892e25c72 | group A, builder reach pass-through |
| `wip/12col-bc` | c250e0af9 | stacked on group A; migrations 655, 656; reviewed clean (opus, 2026-12-06) |
| `wip/12col-bc-fixes` | 06382e0a1 | nits, date-aligned cache `flight_quality_trailing`; owes an independent review |
| `wip/44-anchored` | 71c417d88 | todo 44 group 1; no migration; plan `2026-12-06-admit-path-dependent-columns.md` |
| `wip/442-ridge-book` | 3fe19920f | no kernel, key or migration overlap |

## Merge order and measured keys

Method: one detached scratch worktree off origin/main (143f9f54c), each branch merged with `--no-ff`, `rebuild_code_key()` and the three `job_code_key` values measured after each step with the worktree's own code on the path (the method reproduces main's recorded keys 0de904b9, 4f67daf5, 6c0c367d, d276d141). Keys are the first 8 hex characters.

| Step | Merge | rebuild | monitoring | proposer | regime_volatility |
|---|---|---|---|---|---|
| 0 | origin/main | 0de904b9 | 4f67daf5 | 6c0c367d | d276d141 |
| 1 | `wip/batch-723` | 217d2bb0 | 1cd75dd4 | 09df93fc | d34c3c25 |
| 2 | `wip/12col-builder-passthrough` | 63d259be | 854d3621 | a59595a5 | cb464fc1 |
| 3 | `wip/12col-bc-fixes` (carries 12col-bc) | 419d0a0e | 3e2a6717 | e19643ff | 06632663 |
| 4 | `wip/44-anchored` | a880a4c7 | 8302ac2c | 0f362039 | a9965bd3 |
| 5 | `wip/442-ridge-book` | a880a4c7 | 8302ac2c | 0f362039 | a9965bd3 |

Every step 1 to 4 moves all four keys; step 5 moves none. The keys at step 4 are not final: groups 2 and 3 of todo 44 and the rebase of step 1 onto current main move them again, so recompute after each real landing and record the values in its commit body. The ordering puts every key move in one batch so the stage recomputes once; the rebuild runs before any sweep, and the 732 item 3 chain precheck must refuse a sweep whose stored batches were written under another rebuild key.

## Conflicts met and their resolution

- Step 1: `tests/unit/test_code_health_ratchets.py`, the vulture whitelist size (main 570, batch 588). The ratchet demands the real size (568 in the simulation); re-measure on the real tree.
- Step 3: `kernels/cross_tf.py`, `_ctf_window_arrays`. Keep `_log_returns(closes)` (same arithmetic as the inline `np.diff(np.log(np.maximum(closes, 1e-10)))`, `EPS = 1e-10`) and take the 12col restructuring of `_htf_bar_arrays` and `_build_ctf_series`.
- Step 4: `tests/fixtures/kernel_parity/production_golden.json`. Never hand merge; regenerate once on the integrated tree.
- `registry.py` and `feature_inputs.py` merge textually. Semantically the anchored branch is checked first in `feature_memory_bars` (registry.py:730-754) and in `column_memory_bars` (feature_inputs.py:408-430). No column declares both an anchored reach and a builder reach today (308 stored outputs: 26 anchored, 12 builder reach, overlap empty). Latent gap: an anchored column reading a builder-reach upstream would have that reach ignored, because the anchored early return skips the non-daily refusal. Close it in the landing with one guard (refuse in the anchored branch when `declares_builder_reach` is true) and a test.

## Migration number map

| Number | Migration | Source |
|---|---|---|
| 640, 641 | sr default lookback, macro basket tags | `wip/batch-723` |
| 642 | drop `system_events` | `wip/711-642`, rides the batch |
| 643 to 647 | on main | |
| 648, 649 | ic_measure time chunk rows, ic_sweep min bar fraction | `wip/batch-723` |
| 650 | drop `universe_membership_pre605` | landing branches (the `wip/711-644` copy named 644 clashes with main's 644) |
| 651, 652, 653 | held identity gap years, ohlcv load file manifest, concept evaluation pre rebuild reset | own wip branches |
| 654 | massive load throughput floor APR | `wip/741-floor-apr-migration` |
| 655, 656 | ctf momentum horizon APR, flight quality trailing | `wip/12col-bc` |
| 657 | short interest | `wip/short-interest-pit`, renumbered from its 654 (clash) |
| 658 | group 2 APR keys (ret_autocorr, variance_ratio, vwap_dev windows) | todo 44 group 2 |

After steps 1 to 4 the simulated tree has no duplicate number (`test_migration_number_uniqueness` green). Numbers apply live in the order they land; a gap in the live database fails the live-catalog gate, so 642 and 650 to 654 land with their owners or are renumbered at the landing.

## Golden and tests

- Golden: regenerate `production_golden.json` once on the integrated tree. Expected movers: the 26 certified anchored columns (step 4) and `ctf_momentum` (step 3). `test_production_path_golden` fails 16 cases until then (anchored digests, for example 26 columns on `real|XLE|5m`).
- Finding 1 of the 12col review: add `flight_quality_trailing` to the golden manifest in that same regeneration commit, so the column has a real-data digest.
- `test_sweep_nlooks` EXPECTED is red until the pin. Measured on the merged tree, the admitted-column count per timeframe is 5m 242, 15m 241, 1h 242, 1d 226, each +11 against the current EXPECTED first element; the second element of each pair is re-measured at the landing. Update EXPECTED in the golden commit with the ledger note.
- Ratchets: vulture whitelist and any complexity census re-measured on the integrated tree.
- Gates per landing: the full suite on the final head, `tools/lint_env_check.sh`, the determinism proof for edits under `src/intelligence/research/` (`feature_inputs.py` is edited; `tools/gate.py` fails until todo 746 is ruled), an independent review of `wip/12col-bc-fixes` and of the integrated head, and no live fingerprinted run importing the kernel modules while the keys move.

## Window dry-run (measured 2026-12-06 on origin/wip/723-sim2 b223ead5b)

`wip/batch-723` is rebased onto origin/main as `origin/wip/723-rebased` (tip e31d84a93: 25 commits, one conflict, the vulture ratchet, set to 568). Todo 44 group 2 (`origin/wip/44-group2` e59c171a3, which carries group 1 71c417d88 and migration 658) merges in place of `wip/44-anchored` alone. Two commits are added to the order: the anchored guard (step 5) and the golden regeneration (step 6). The 442 branch carries its mypy fix (0b676348a, annotation only).

Scratch setup, no heavy job, nothing pushed to main: `git fetch -q && git worktree add --detach ../indicagent-wt-723dry origin/wip/723-rebased`. The worktree has no `.venv`; use `/home/bg/dev/indicagent/.venv/bin/python` and `/home/bg/dev/indicagent/.venv/bin/pytest -n 0 -p no:cacheprovider`. Measure keys with, from the worktree root:

```
/home/bg/dev/indicagent/.venv/bin/python - <<'PY'
import sys; sys.path.insert(0, ".")
import services.backfill_feature_factory as b, services.ic_measure as m
print(b.rebuild_code_key()[:8], *(m.job_code_key(j)[:8] for j in ("monitoring", "proposer", "regime_volatility")))
PY
```

| Step | Command (in order) | Expected keys (rebuild monitoring proposer regime_volatility) | Stop if |
|---|---|---|---|
| 1 | start at `origin/wip/723-rebased` (batch-723 included) | 217d2bb0 1cd75dd4 09df93fc d34c3c25 | any key differs, or `tests/unit/test_code_health_ratchets.py` is red |
| 2 | `git merge --no-ff --no-edit 892e25c72` | 63d259be 854d3621 a59595a5 cb464fc1 | any conflict |
| 3 | `git merge --no-ff --no-edit 06382e0a1`; conflict in `kernels/cross_tf.py`: keep `log_rets = _log_returns(closes)`, drop the inline `np.diff(np.log(np.maximum(...)))` line | 419d0a0e 3e2a6717 e19643ff 06632663 | a conflict in any other file |
| 4 | `git merge --no-ff --no-edit origin/wip/44-group2` (e59c171a3); resolve the five conflicts below, `git add -A`, commit | 6253b48c 2b43c40f 9ab1beb3 a293396e | a conflict outside the five files, or a test red that is not named below |
| 5 | apply the anchored guard (below) | 32a2cd78 f9470ec7 8a959559 adec61bc | the new test passes without the guard |
| 6 | regenerate the golden (below) | unchanged from 5 | a digest moves outside the expected movers |
| 7 | `git merge --no-ff --no-edit origin/wip/442-ridge-book` (0b676348a, clean) | unchanged from 5 | any key moves |

Step 4 conflicts (all in the simulation, resolved as stated):

- `kernels/price.py` (two hunks): take group 2's rolling `ret_autocorr` rewrite; in `variance_ratio` take group 2's `if len(log_rets) < window:` and keep main's `_log_returns(closes.astype(float))` (the same arithmetic as group 2's inline `np.diff(np.log(np.maximum(..., 1e-10)))`).
- `kernels/volume.py`: take group 2's rolling `vwap_dev_sigma` whole.
- `tests/fixtures/kernel_parity/production_golden.json`: never hand merge; take either side to clear the conflict, it is rewritten in step 6.
- `tests/unit/intelligence/test_feature_kernels.py`: the allow-list is nine, not ten or fourteen. Main's 12col split removed `ctf_source` from the path-dependent list and group 2 removed five more; the `PATH_DEPENDENT` set auto-merges to nine entries (three anchored, `bar_statistics_refresh`, `cross_asset_daily`, four regime kernels). Rename the test `..._reviewed_nine` and assert 9.
- `tests/unit/intelligence/test_basis_guard_invariant.py`: the seam test is parametrized `vwap_dev_sigma` on main and `ctf_source` on group 2; neither is path dependent in the merged tree. Use `calendar_above_wk_vwap` (path dependent, reads volume, so production guards it) and add `cut["ts_dt"] = _bars_ts(len(full["ts"]))` when `ts_dt` is among its inputs (the sim2 commit after b223ead5b). `bar_statistics_refresh` is not a substitute: it reads no volume, so production never guards it (independent review nit, 2026-12-06).

Step 5, the guard. A certified anchored column reaches its early return in `feature_inputs.column_memory_bars` and the anchored branch of `registry.feature_memory_bars`, and the reach it returns ignores a `builder_reach` it reads or declares. Today no column overlaps (26 anchored, 12 builder reach, none in both), so the exposure is nil; the guard makes a future overlap loud. `KernelRegistry.anchored_reach` raises `KernelRegistryError` when `declares_builder_reach(output)` is true; both sites reach it through `feature_memory_bars`. The test `test_an_anchored_column_with_a_builder_reach_is_refused_not_given_the_anchored_reach` in `tests/unit/intelligence/test_anchored_start_independence.py` builds a probe copy of the weekly anchored kernel that reads `hyg_lqd_ret_z` or declares its own reach, and a control probe that is admitted; with the guard removed, the two builder-reach cases fail (measured). Apply with `git cherry-pick 64abde183` (on `origin/wip/723-sim`, cdb8b7909 in sim2). Group 2 (indicagent-17) does not cover it.

Step 6, golden and expectations:

```
/home/bg/dev/indicagent/.venv/bin/python scripts/infrastructure/features_capture_kernel_parity_golden.py --production --reason "723 window: golden regenerated on the integrated tree"
```

It ran in about 62 s (16 cases, 4528 columns). Commit it alone. Then `tests/unit/tools/test_sweep_nlooks.py` EXPECTED is updated with the measured counts in the pin commit (group 2's own record: 1d 1,808, 1h 968, 15m 1,446, 5m 1,452 before group 3 and the bc columns; re-measure at the landing).

Independent review of the hand-made resolutions (opus, report-only, 2026-12-06): no material finding; nits recorded here: use `EPS` for the `1e-10` literals in `price.py` and `volume.py`, and list the 11 moved golden columns in the golden commit body (`ret_autocorr_1`, `ret_autocorr_5`, `abs_ret_autocorr_1`, `variance_ratio_fast`, `variance_ratio_slow`, `variance_ratio_momentum_product`, `vwap_dev_sigma`, `vwap_dev_sigma_velocity`, `momentum_vol_regime_product`, `quarter_momentum_product`, `ctf_momentum`).

Measured gates on the head b223ead5b: full suite `pytest tests/unit/ -n 4` exit 1, 4 failed, 10706 passed, 5 skipped; the four reds are `test_sweep_nlooks.py::test_each_tf_declares_the_count_its_record_measures[5m, 15m, 1h, 1d]`, red until the pin. `tools/lint_env_check.sh` (it runs the mypy baseline in its lint-only env) exit 0.

Abort criteria, in order of severity:
1. A live fingerprinted run or resumable IC measure imports a module the merges touch (`snapshot.py`, `registry.py`, the kernels): stop, nothing lands.
2. Any key at a step differs from this table: stop and find the file that moved it; do not re-record keys to match.
3. A conflict outside the files named above.
4. The full suite is red outside the `test_sweep_nlooks` list (golden red before step 6 is expected).
5. `tools/lint_env_check.sh` is red on the final head.
6. `tools/gate.py` fails on the `feature_inputs.py` edit: the determinism proof is vacuous until todo 746 is ruled (the owner voided the frozen verdicts on 2026-12-05 and deleted their artifacts), so that failure is the expected posture and the lead rules on it; it is not evidence of a determinism break.

The real landing repeats steps 2 to 7 on the pushed branches, pushes with `git push origin HEAD:main` after a fetch and rebase, and records the final keys in the landing commit body. Group 3 of todo 44 and the bc columns move the keys again; re-measure after each.

## Todo 44 group 3 and the deletion commits (indicagent-17, 2026-12-06; add after step 4, before the ridge book)

Source: `origin/wip/44-group3` at f2d2cc907, stacked on group 2 (e59c171a3) and carrying a clean merge of group A (892e25c72). Handoff note: `logs/lead/handoff-17.md` (untracked, on ubuntu1). Plan doc of the lane: `docs/plans/2026-12-06-admit-path-dependent-columns.md`.

What the branch adds beyond group 2 (five commits, in order): efe2cf6ac (the five daily-source bar statistics: `kernels/bar_statistics.py`, `DailySeriesRecord.bar_statistics`, `build_daily_records`, `bar_statistics_pass_through` with `builder_reach` and `definition`; the `bar_statistics_refresh` kernel deleted; `hma_slope_z` leaves `EXPECTED_NOT_JUDGED`), 34afaa9e6 (review nits), the deletion commit (`FeatureCache.refresh_regime`, its five cache fields and `_hma_slope_history`, the config fields `regime_cache_refresh_bars` and `min_bars_warmup` with their fixtures in 6 test files and `tests/fixtures/kernel_parity/manifest.json`, five vulture whitelist lines, `test_refresh_regime_updates_cache`; migration 659; the mypy, vulture and glossary baselines and ratchets shrink 365 to 363, 570 to 560, 140 to 139), and f2d2cc907 (plan notes).

Order: merge `wip/44-group3` (`--no-ff`) after `wip/44-group2` and group A (step 2 already holds 892e25c72, so the merge brings only the group 3 commits). Expected conflicts, all in shared test lines: `tests/unit/tools/test_sweep_nlooks.py` EXPECTED (recompute on the integrated tree: `tools.sweep_nlooks` per tf, or run the test and read the numbers; do not add deltas), `tests/unit/intelligence/test_feature_kernels.py` PATH_DEPENDENT (branch value 9: cross_asset_daily, calendar_above_wk_vwap, session_vp, session_levels, ctf_source and the four regime kernels; bc may change it) and its allow-list test name, `tests/unit/intelligence/test_feature_memory_reach.py` (keep `BUILDER_REACH` the seven cross-asset columns only and `BAR_STATISTICS_REACH` separate: `test_cross_asset_truncation.py` reads `BUILDER_REACH`; `test_pass_through_memory.py` imports both), `tests/unit/intelligence/test_declared_memory_covers_real_warmup.py` (the five statistics and `momentum_trend_product`, `reversion_hurst_product` listed as daily-record columns; `LONG_WARMUP_COLUMNS` empty), `tests/unit/test_code_health_ratchets.py` and `.mypy-baseline.txt` and `tools/vulture_whitelist.py` (recompute ratchets on the integrated tree with `tools.code_health.ratchets`, lower only; run `mypy src/ --ignore-missing-imports | mypy-baseline sync` in the lint env if the baseline filter fails on entries that no longer occur), `scripts/ops/ops_feature_column_screen.py` EXPECTED_NOT_JUDGED["1d"] (empty on the branch).

Migrations: 658 (group 2: `feature.ret_autocorr.window`, `feature.variance_ratio.window`, `feature.vwap_dev.window`) and 659 (retires `feature.regime.cache_refresh_bars` and `feature.cache.min_bars_warmup`; both rows exist in `config_state` and `config_schema`, history kept). Apply each live with `psql -f` and commit in the same breath; 659 deletes state and schema together (migration 632 guard: a key with both rows or neither at commit). Numbers per 4b's map: 657 short_interest, 658 and 659 the 44 lane.

After the merge: regenerate the production golden once on the integrated tree (`scripts.infrastructure.features_capture_kernel_parity_golden --production --reason ...`, its own commit) and check with a diff of column digests per case that only these move: the 26 anchored columns (group 1), the 11 of group 2, the 7 of group 3 (`hurst`, `shannon`, `garch_ratio`, `hma_slope_z`, `adx`, `momentum_trend_product`, `reversion_hurst_product`) plus whatever bc and group A move; nothing else.

Proofs to rerun on the integrated tree (scripts in the handoff note, run with `REPO=<worktree>`): `startindep.py` (anchored columns, later-start replay on real SPY 5m, 15m, 1h), `g2check.py` (group 2 columns on SPY 1d and 5m), `g3check.py` (group 3 builder truncation on real daily bars, 5 columns, 0 mismatches expected). Measured tests: `tests/unit/intelligence/test_anchored_start_independence.py`, `test_rolling_window_kernels.py`, `test_bar_statistics.py`.

Disclosures for the commit bodies: `streak_z` is NaN where a saturated streak has no spread; `variance_ratio` window not above its aggregation period raises; the five bar statistics read the last `hurst_window + 1` daily bars and the intraday stored values become the daily value as of the prior close (an intraday source stays refused, todo 674); the column screen's first intraday run needs a per-name daily clock; the daily builder costs about 2 s per name and three intraday passes repeat it (about 29 minutes on 8 workers, no cache by ruling); rebuild before any sweep, and the 732 item 3 precheck refuses a sweep whose stored batches were not written under the current rebuild key.

Keys: group 3 moves all four again (new module, `external_inputs.py`, `price.py`, `_cache_state.py`, `feature_factory_config.py`); measure after the merge and record in the commit body. Not measured here: the real landing, the integrated suite and lint with group 3, key values.

## Not measured

The full suite on the integrated head, `lint_env_check`, mypy, the determinism proof (vacuous until todo 746), the final vulture size on the integrated tree, and groups 2 and 3 of todo 44.

## Window handoff (indicagent-4b, 2026-12-06; for the worker that runs the window)

What is where (all pushed to origin, none on main; tips read 2026-12-06):

| Branch | Tip | Role |
|---|---|---|
| `wip/723-rebased` | e31d84a93 | `wip/batch-723` rebased onto origin/main (25 commits, one conflict, vulture ratchet 568); suite exit 0 (10580 passed), lint_env_check exit 0 |
| `wip/12col-builder-passthrough` | 892e25c72 | group A (step 2) |
| `wip/12col-bc-fixes` | 06382e0a1 | carries 12col-bc c250e0af9 (step 3); its `_cache_state.py` change reviewed, no material finding |
| `wip/44-group2` | e59c171a3 | todo 44 group 2, stacked on group 1 71c417d88, migration 658 (step 4) |
| guard | cdb8b7909 (in sim2) | `anchored_reach` refuses a builder reach (step 5); original 64abde183 on `wip/723-sim` |
| `wip/442-ridge-book` | 59c74639e | step 7; carries the mypy fix 0b676348a and the Task 5 drafts doc |
| `wip/723-sim2` | 547ed1da9 | the whole order simulated plus the seam-test fix; the reference to diff the real landing against |
| `wip/b2-prestage-held` | a6312886d | B2 landing source (Part B), not part of this order |
| `wip/todo-753` | 7ee436f4e | todo 753 filing, for the lead to land |

Order of commands: the dry-run section above, steps 1 to 7, then step 8: the seam test fix (`calendar_above_wk_vwap`, `ts_dt` from `_bars_ts`; the sim2 commit after b223ead5b). Work in a detached worktree off origin/main, never the shared checkout, and compare the final tree to `origin/wip/723-sim2` with `git diff origin/wip/723-sim2 HEAD --stat`: apart from the base moving, only commits that landed on main since the simulation should differ. Before any push: `git fetch`, rebase if main moved, the full suite `pytest tests/unit/ -n 4` (no `-q`, exit code from `PIPESTATUS`), `tools/lint_env_check.sh` (it runs mypy against the baseline), then `git push origin HEAD:main`. Record the final four keys in the landing commit body; the table keys are for the simulation and move again if main or any branch moves.

Abort criteria: the list above (a live fingerprinted run importing a touched module; any key differing from its row; a conflict outside the named files; a red outside `test_sweep_nlooks`; lint red; `tools/gate.py` failing on the determinism proof is the expected posture until todo 746 and is the lead's ruling, not a determinism finding). The audit pid holding the slot must have exited before the landing.

Measured: keys at each simulated step (table above); golden regeneration 62 s (16 cases, 4528 columns); suite and lint results (723-rebased e31d84a93; sim 4372a34fb red only on `test_sweep_nlooks` plus a mypy failure from 442, fixed in 0b676348a; sim2 b223ead5b: 4 failed, 10706 passed, 5 skipped, only `test_sweep_nlooks`, lint exit 0); the guard overlap is empty today (51 anchored-member outputs, 12 builder-reach outputs); independent opus reviews, report-only: `_cache_state.py` no material finding, integration resolutions no material finding.

Not measured: the real landing (nothing is on main); the determinism proof (vacuous until todo 746); todo 44 group 3 and any later 12col commits (they move the keys again); the `test_sweep_nlooks` EXPECTED counts at the landing; the RSS of a 600-name 442 cell (5.0 versus 3.2 GB, owed to the 442 plan in a free slot); migration number clashes beyond the map above (re-run `test_migration_number_uniqueness` on the real tree).

Worktrees to remove after the landing (clean, mine): `indicagent-wt-12fix`, `wt-723r`, `wt-723sim`, `wt-723sim2`, `wt-723plan`, `wt-442fix`, `wt-gateq2`. Keep `wt-61b2` and the superseded worktrees until the B2 landing is done, `wt-sweep` and `corpus-run-0380ad27` (chain-post-ic uses them), and `wt-725` (owner unknown).
