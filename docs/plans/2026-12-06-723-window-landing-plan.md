# The 723 window landing plan

Status: proposed 2026-12-06, approved by the lead; dry-run section rewritten 2026-12-06 with the 44-column lane's group 2 (indicagent-4b). Sequences the merges of the re-pin batch (todo 723) and the 12-column, anchored and ridge-book branches. Nothing here has landed.

## The window order (authoritative; lead ruling 2026-12-07)

This list supersedes every other ordering in this document: the step tables below, the group 3 section ("after step 4") and the addendum's B2 and 703 paragraph are kept for their conflict notes, not their order; so is the handoff's "Order of commands" paragraph. The order is exactly `origin/wip/723-sim3` (81c3dc2a4), read from its first-parent history, because the expected keys come from that simulation; nothing is reordered that sim3 did not measure. Keys are rebuild, monitoring, proposer, regime_volatility (first 8 hex); "measured" means measured on sim2 or sim3, "predicted" means not measured.

1. Start a detached worktree at `origin/wip/723-rebased` (e31d84a93; batch-723 rebased, which already carries 703's `run_rebuild_stage` split and the 682 patch: `git cherry origin/wip/723-sim3 origin/wip/703` marks both commits `-`, patch-identical, so `wip/703` is not merged again). Rebase it onto current origin/main first. Expected 217d2bb0 1cd75dd4 09df93fc d34c3c25 (measured).
2. `git merge --no-ff --no-edit 892e25c72` (group A). Expected 63d259be 854d3621 a59595a5 cb464fc1 (measured).
3. `git merge --no-ff --no-edit 06382e0a1` (12col-bc with its fixes; the `kernels/cross_tf.py` conflict as in the dry-run table). Expected 419d0a0e 3e2a6717 e19643ff 06632663 (measured).
4. `git merge --no-ff --no-edit e59c171a3` (`wip/44-group2`; the five conflicts in the dry-run section). Expected 6253b48c 2b43c40f 9ab1beb3 a293396e (measured).
5. `git cherry-pick cdb8b7909` (the anchored guard). Expected 32a2cd78 f9470ec7 8a959559 adec61bc (measured).
6. Regenerate the golden (first regeneration, as sim3 af5065452 did; movers: the 26 anchored and the 11 group 2 columns plus `ctf_momentum`). Keys unchanged from 5.
7. `git merge --no-ff --no-edit dc55797dc` (`wip/442-battery-fixes`, at the position sim3 merged `wip/442-ridge-book` 0b676348a; one conflict in the 442 todo, keep both sides). Keys unchanged from 5: measured for the ridge book, predicted for the battery fixes; measure in the real landing and stop if any moves.
8. Apply the seam test fix (sim3 547ed1da9: `calendar_above_wk_vwap`, `ts_dt` from `_bars_ts`). Test only; keys unchanged from 5.
9. `git merge --no-ff --no-edit f2d2cc907` (`wip/44-group3`; the conflicts in the group 3 section). Expected 1ed5fcb0 6f5ac9fd 057f4676 8851302b (measured on sim3 81c3dc2a4, which differs from this head by the step 10 golden and by the battery fixes at step 7, which sim3 replaced with the ridge book).
10. Regenerate the golden again (sim3 81c3dc2a4; movers: those of step 6 plus six of the seven group 3 columns, `hma_slope_z` not moving, and `flight_quality_trailing` added to the manifest). Keys unchanged from 9. The pin commit, after step 12, updates `test_sweep_nlooks` EXPECTED, re-measured.
11. B2, the window's last key move from the batch branches (lead ruling 2026-12-07: key moves land as one batch; the replay accepted the same day, and indicagent-17 measured the same four keys independently on 33cfa56ca). Not a merge: `git merge` of `wip/b2-prestage-held` (a6312886d) onto sim3 conflicts in six files, four of them in the rebuild closure (`backfill_feature_factory.py`, and `cross_tf.py`, `price.py`, `volume.py`), because 24 of B2's 47 commits are older copies of the batch-723 commits already in step 1 (`git cherry origin/wip/723-sim3 origin/wip/b2-prestage-held`: 24 `-`, 23 `+`). Replay only the 23 `+` commits in order with `git cherry-pick -x`. 22 apply with no conflict and touch no kernel file. The 23rd, 3bd97f44f, changes only the vulture ratchet number: skip it and set the ratchet to the measured value (556 on the simulated head). Simulated as `origin/wip/723-sim3-b2` (33cfa56ca, sim3 plus the replay plus the ratchet). Expected keys after the step: 13a8247b 6f5ac9fd 057f4676 8851302b (measured on 33cfa56ca). Only the rebuild key moves; the three ic_measure job keys equal step 9's. The rebuild key here is the one `--new-run` pins; the job keys move again at step 12. Re-measure them on the real head after B2 and record them in the landing commit body. The full suite on 33cfa56ca gives 4 failed, 10814 passed and 5 skipped; the four reds are `test_sweep_nlooks`, red until the pin. `lint_env_check` exit 0. Two follow-on edits ride step 11, in its own commits so the replay stays a pure pick (lead rulings 2026-12-08). (a) The replay's `cc00f4647` (the launcher's optional `--tf`) conflicts with `wip/442-battery-fixes`' `e17-battery` mode in `scripts/ops/ic_sweep_launch.sh` (two hunks: the floor comment and the `stepm-check|battery` case of `sweep_preflight_judge`) and in `tests/unit/test_ic_sweep_launch.py` (two hunks: the stub's recorder line and the `bogus` mode case). Resolution, measured on a trial merge of `dc55797dc` onto `wip/723-sim3-b2-r19` (98 passed in that file): the case reads `stepm-check|battery|e17-battery) [ -z "$tf" ] || { echo "--tf applies to dry-run and record only; $mode reads no bars"; return 1; }` then `return 0;;`, so e17-battery refuses a `--tf` like the other synthetic modes; the comment keeps both sentences (the intraday-RSS note and the migration 661 floor); the test stub keeps B2's `printf` into `STUB_ARGV` and logs the plain `"$PWD $*"` line for the recorder modes but `"$PWD $* blas=..."` only for `*null_battery*` commands (logging `blas=` for every command breaks the eleven recorder tests that compare the exact line); the `bogus` case reads `is not dry-run, record, stepm-check, battery or e17-battery` and the scope case keeps B2's `a 1d sweep reads a run of scope 1d or all`. These are shell and test files outside every key closure: re-measure the four keys after the step and stop if any moved. (b) `scripts/ops/corpus_pilot.sh` lines 122-124 (the sim head's numbering) compute `rebuild_code_key` from the main checkout (`cd "$REPO"`, `sys.path.insert(0,'.')`) while the pin is for `$SHA` (`COMMIT` when given): with a `commit_sha` argument that differs from the main checkout's HEAD the key checked is not the key pinned. Fix in the same commit group: add a throwaway detached worktree at `$SHA` (`git worktree add -q --detach "$CHK" "$SHA"`, `CHK` a sibling `-keychk.XXXXXX` directory), run the same python line there with `$PY` (absolute; a worktree has no `.venv`), remove the worktree on every exit path, and refuse on a failed add. Test it with a stub like the launcher's tests (a `commit_sha` that is not HEAD must read the worktree's key). Verified against the script on `origin/main` and on `wip/723-sim3-b2-r19`: both read the main checkout.

The four `test_sweep_nlooks` reds are the same without the replay: on sim3 81c3dc2a4 and on 33cfa56ca each tf measures (1d 244, 1h 260, 15m 259, 5m 260) against the committed (242, 258, 257, 258). No branch turns them green; the pin commit after step 12 does, by updating EXPECTED to the re-measured counts.

12. R19, the S0 per-symbol provenance floor (lead ruling R19, 2026-12-08; `wip/r19-s0-symbol-floor` e6dcad461, opus-reviewed land-ready). `git cherry-pick -x e6dcad461` onto the step 11 head; it edits `src/intelligence/research/snapshot.py` and `feature_inputs.py` and two test files. The same step appends ledger entry 2026-12-08a to `docs/plans/methodology-change-ledger.md` (the lead's text verbatim, heading in the ledger's `## <id>: <title>` form). Simulated as `origin/wip/723-sim3-b2-r19` (9b51f91b9 the pick with no conflict, 45d580923 the ledger entry). Expected keys after the step: 13a8247b 3a372057 74bba613 f31a8a2e (measured on 9b51f91b9): the rebuild key holds, and the three ic_measure job keys move, so the window's ic_measure rerun runs under them. Research and intelligence tests on that head: 3696 passed, exit 0; `lint_env_check` exit 0. Owed by the landing worker: the full suite on the final pin head, judged by its exit code; and the landing commit body records that `tools/gate.py`'s determinism step fails on this research-module edit, the expected posture until todo 746's replacement is ruled, not a determinism finding.

13. T9b, streaming S0 (todo 442 plan 2, lead ruling 2026-12-08), the window's last code step: `git cherry-pick -x ae70370c0` (`origin/wip/t9b-streaming-s0`, on 45d580923, opus-reviewed LAND-READY) onto the step 12 head, plus its one follow-up commit (S0's provenance read moves inside the REPEATABLE READ transaction, and `_finer_source` into one transaction if cheap), which the builders add after the usage reset (about 03:00Z 12-09). Take the head of the branch at the time you reach this step, not ae70370c0 alone: the sha and all three ic_measure job keys (monitoring, proposer, regime_volatility) below are provisional until the follow-up commit exists and the real head is measured; the rebuild key is the only one that must hold. It edits `src/intelligence/research/snapshot.py` (S0 streams stored-feature columns by column block and symbol chunk to spill `.npy` files, memory-mapped into the unchanged `panel.save`; snapshot hashes unchanged by construction, pinned old against new in 4 cases), adds migration 666 (`infra.research.snapshot_feature_column_block` = 16), adds `test_snapshot_streaming.py` (in the research unit tests), touches `test_snapshot_mtf.py`, removes one `.mypy-baseline.txt` line (the `_coverage` argument error in snapshot.py) and lowers the `mypy_baseline` ratchet 363 to 362. Expected keys on ae70370c0 (measured by the builder on 45d580923): rebuild 13a8247b (holds), monitoring e8a03c57, proposer 0902f0c2, regime_volatility bb70428b (the three ic_measure job keys move again); in this document's key order: 13a8247b e8a03c57 0902f0c2 bb70428b. Re-measure on the real head and stop if the rebuild key moves; if the follow-up commit moves a job key, the measured keys replace these (the rule "do not re-record keys to match" applies to a key that moves without a code reason; the follow-up edits snapshot.py, so a measured move is expected and is recorded). Tests: the sweep_nlooks reds are the only reds (4, same at the parent); re-measure the vulture and mypy ratchets on the real head, the 362 above is the builder's value. Migration 666 is applied live with the rest (list below) before `--new-run`: it is a data-only APR seed, so no schema-sync test catches an omission; read it back (value 16, one config_history row by `migration_666`).

Time-box (lead, 2026-12-08): step 13 is attempted only if the branch head carries the follow-up commit and is reviewed when the worker reaches the pin step. If it is not ready 2 hours after the worker reaches the pin step, pin without T9b: the final pin keys are then step 12's (13a8247b 3a372057 74bba613 f31a8a2e), 666 is not applied, and T9b lands after the window as its own landing with its own ic_measure key move recorded (the `ic_measure` rerun then runs under step 12's keys and the T9b landing moves them, which the window's ic_measure rerun must be told).

14. 732 item 3, the sweep launcher's precheck (lead ruling 2026-12-08: it lands in the window, before any sweep, never hand-pinned): `git merge --no-ff --no-edit origin/wip/732-precheck` (c6fd0e4a2: the declared n_looks must equal `tools/sweep_nlooks.py` run in the sweep worktree at its pinned head with the recorder's `--horizons`, and the stored batches must carry that worktree's `rebuild_code_key`, both before any bar is read). It needs B2's `TF` assignment in `ic_sweep_launch.sh` (step 11), so it merges after step 11; it touches only `scripts/ops/ic_sweep_launch.sh`, `tests/unit/test_ic_sweep_launch.py` and its todo, no key closure, so every key holds. Measured on a trial merge onto `wip/723-sim3-b2-r19`: one conflict, `tests/unit/test_ic_sweep_launch.py` (the stub's case list): keep 732's `*rebuild_code_key*` and `*tools/sweep_nlooks.py*` lines and B2's recorder line with its `STUB_ARGV` `printf`. Then B2's two default-1d tests (`test_the_default_1d_job_argv_and_plan_are_unchanged` and `test_an_explicit_1d_runs_the_default_job`, record mode) fail on the precheck (`declared n_looks 8 != 1808`) until they pass the stub's knob `NLOOKS_NOW="8"` to `launch` for record mode (`_1D_ENV`); with both edits that file gives 101 passed. The step also lands todo 732 item 3 (the claim is indicagent-17's: renew it or release it first). Run it after step 7 and step 11 are both in, because the e17-battery resolution above and this merge touch the same stub.

The sweep counts are re-measured at the pin, not copied. After the live migrations (656 adds the `flight_quality_trailing` column and its concept row) and before the pin commit, refresh `tests/unit/tools/fixtures/sweep_nlooks_inputs.json` (`stored` from the live `feature_vectors` columns, `concepts` from the live feature concept rows, `apr` from the live keys the recorder reads), run `.venv/bin/python tools/sweep_nlooks.py --json` for each tf, and write each tf's `measurable` and `n_looks` into `EXPECTED` and into the ledger's declared count. Two sets of figures are in circulation and they are one quantity in two states (n_looks = 2 x measurable x horizons): the tool measured today (2026-12-08) on `wip/723-sim3-b2-r19` against the live database before 656 gives measurable 244, 260, 259, 260 and n_looks 1,952, 1,040, 1,554 and 1,560 for 1d, 1h, 15m and 5m (horizons 4, 2, 3, 3); 245, 261, 260, 261 (n_looks 1,960, 1,044, 1,560, 1,566) are each one higher, which is the one column 656 adds. Neither set is written from memory: the tool's output after 656 decides, and a difference from the second set stops the pin until explained.

The final pin keys are step 13's when it lands (13a8247b e8a03c57 0902f0c2 bb70428b, provisional until measured), otherwise step 12's (13a8247b 3a372057 74bba613 f31a8a2e). The pin commit (EXPECTED of `test_sweep_nlooks`) comes after the last code step.

Not in the window (no key in this list covers them):

- 732 item 3 (`wip/732-precheck`, c6fd0e4a2) is step 14 of the window (lead ruling 2026-12-08), after chain-post-ic posts DONE and after B2 (step 11), so it keeps B2's `TF=""; TF_ARG=()` at the top of `scripts/ops/ic_sweep_launch.sh` (732's line `"${TF:-1d}"` reads `TF`, which nothing assigns without B2).
- Short interest (migration 660) and 753 (migration 663) land after the window.

Before `--new-run`, apply live with `psql -f`, one at a time in number order, read each back, and commit in the same breath: 640, 641, 642, 648, 649, 650, 655, 656, 658, 659, 661, and 666 when step 13 lands.

## Inputs (tips read from origin on 2026-12-06)

| Branch | Tip | Notes |
|---|---|---|
| `wip/batch-723` | 51e908051 | 25 commits, 186 behind main; migrations 640, 641, 648, 649 |
| `wip/12col-builder-passthrough` | 892e25c72 | group A, builder reach pass-through |
| `wip/12col-bc` | c250e0af9 | stacked on group A; migrations 655, 656; reviewed clean (opus, 2026-12-06) |
| `wip/12col-bc-fixes` | 06382e0a1 | nits, date-aligned cache `flight_quality_trailing`; owes an independent review |
| `wip/44-anchored` | 71c417d88 | the 44-column lane's group 1; no migration; plan `2026-12-06-admit-path-dependent-columns.md` |
| `wip/442-ridge-book` | 59c74639e | no kernel, key or migration overlap (the tip was 3fe19920f when this table was first written; step 7 now merges `wip/442-battery-fixes`) |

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

Every step 1 to 4 moves all four keys; step 5 moves none. The keys at step 4 are not final: groups 2 and 3 of the 44-column lane and the rebase of step 1 onto current main move them again, so recompute after each real landing and record the values in its commit body. The ordering puts every key move in one batch so the stage recomputes once; the rebuild runs before any sweep, and the 732 item 3 chain precheck must refuse a sweep whose stored batches were written under another rebuild key.

## Conflicts met and their resolution

- Step 1: `tests/unit/test_code_health_ratchets.py`, the vulture whitelist size (main 570, batch 588). The ratchet demands the real size (568 in the simulation); re-measure on the real tree.
- Step 3: `kernels/cross_tf.py`, `_ctf_window_arrays`. Keep `_log_returns(closes)` (same arithmetic as the inline `np.diff(np.log(np.maximum(closes, 1e-10)))`, `EPS = 1e-10`) and take the 12col restructuring of `_htf_bar_arrays` and `_build_ctf_series`.
- Step 4: `tests/fixtures/kernel_parity/production_golden.json`. Never hand merge; regenerate at steps 6 and 10 of the window order, as sim3 did.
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
| 654 | massive load throughput floor APR | `wip/741-floor-apr-migration` (todo 741) |
| 654 | short interest (moves to 660) | `wip/short-interest-pit` still ships `654_short_interest.sql`; ruled to renumber to 660, see below |
| 655, 656 | ctf momentum horizon APR, flight quality trailing | `wip/12col-bc` |
| 657 | none | no branch carries a 657 (read from each branch's added migration files, 2026-12-07) |
| 658 | group 2 APR keys (ret_autocorr, variance_ratio, vwap_dev windows) | the 44-column lane's group 2 |
| 659 | retires `feature.regime.cache_refresh_bars` and `feature.cache.min_bars_warmup` | the 44-column lane's group 3 |
| 660 | reserved for short interest | lead ruling 2026-12-07 (indicagent-b6, confirming 1f): `wip/short-interest-pit` renumbers its `654_short_interest.sql` to 660 when it lands; not in this window |
| 661 | e17 battery APR | `wip/442-battery-fixes` (step 7), also on `wip/442-plan2` and `wip/442-plan2-build` |
| 662 | book run memory floor APR | `wip/442-plan2-build` (442 plan 2, not this window) |
| 663 | grid derivation budget APR | `wip/753-grid-budget` (todo 753, after this window) |
| 664 | segment disclosure APR (747 Task 4, not applied) | `wip/747-build`, not this window |
| 665 | book run disk floor APR | `wip/442-plan2-build` (442 plan 2, not this window) |
| 666 | S0 stored-feature column block APR | `wip/t9b-streaming-s0` (step 13) |

The 654 clash between todo 741 (`654_massive_load_throughput_floor_apr.sql`) and short-interest-pit (`654_short_interest.sql`) is ruled (lead, 2026-12-07): 741 keeps 654 and short interest renumbers to 660 in its own landing, outside this window. Migration 642 rides B2 (`wip/b2-prestage-held` adds 640, 641, 642, 648, 649 and 650).

After steps 1 to 4 the simulated tree has no duplicate number (`test_migration_number_uniqueness` green). Numbers apply live in the order they land. A gap in the numbering is not refused by any gate (corrected 2026-12-07: main already runs 639 then 643, and `test_live_catalog_schema_sync.py` with `tests/integration/test_migration_schema_sync.py` compare the schema the migrations build with the live catalog; neither checks the numbers are contiguous). What it catches is schema drift, a schema-changing migration in the tree that is not applied live (a data-only APR seed is not caught, so read those back by hand), so every number this window lands is applied with `psql -f` in the same breath; 642 and 650 to 654 land with their owners.

## Golden and tests

- Golden: regenerate `production_golden.json` at steps 6 and 10 of the window order (never hand merged). Expected movers: the 26 certified anchored columns (step 4) and `ctf_momentum` (step 3). `test_production_path_golden` fails 16 cases until then (anchored digests, for example 26 columns on `real|XLE|5m`).
- Finding 1 of the 12col review: add `flight_quality_trailing` to the golden manifest in that same regeneration commit, so the column has a real-data digest.
- `test_sweep_nlooks` EXPECTED is red until the pin. The earlier dry-run figures are stale (they predate group 3). Measured 2026-12-07 on `origin/wip/723-sim3` (81c3dc2a4), as (measurable columns, n_looks): 1d (244, 1952), 1h (260, 1040), 15m (259, 1554), 5m (260, 1560); the sim3 tree's committed EXPECTED (the stale dry-run figures) is 1d (242, 1936), 1h (258, 1032), 15m (257, 1542), 5m (258, 1548), and main holds 1d (203, 1624), 1h (205, 820), 15m (204, 1224), 5m (205, 1230). The worker regenerates the golden in its own commit and updates EXPECTED in the pin commit, re-measuring on the real integrated tree (run the test and read the numbers, or `tools.sweep_nlooks` per timeframe) with the ledger note; the sim3 pairs are the reference, and a different pair means a different admitted set, so find why before pinning.
- Ratchets: vulture whitelist and any complexity census re-measured on the integrated tree.
- Gates per landing: the full suite on the final head, `tools/lint_env_check.sh`, the determinism proof for edits under `src/intelligence/research/` (`feature_inputs.py` is edited; `tools/gate.py` fails until todo 746 is ruled), an independent review of `wip/12col-bc-fixes` and of the integrated head, and no live fingerprinted run importing the kernel modules while the keys move.

## Window dry-run (measured 2026-12-06 on origin/wip/723-sim2 b223ead5b)

`wip/batch-723` is rebased onto origin/main as `origin/wip/723-rebased` (tip e31d84a93: 25 commits, one conflict, the vulture ratchet, set to 568). The 44-column lane's group 2 (`origin/wip/44-group2` e59c171a3, which carries group 1 71c417d88 and migration 658) merges in place of `wip/44-anchored` alone. Two commits are added to the order: the anchored guard (step 5) and the golden regeneration (step 6). The 442 branch carries its mypy fix (0b676348a, annotation only).

Scratch setup, no heavy job, nothing pushed to main: `git fetch -q && git worktree add --detach ../wt-723dry origin/wip/723-rebased`. The worktree has no `.venv`; use `/home/bg/dev/indicagent/.venv/bin/python` and `/home/bg/dev/indicagent/.venv/bin/pytest -n 0 -p no:cacheprovider`. Measure keys with, from the worktree root:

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
| 7 | `git merge --no-ff --no-edit dc55797dc` (`origin/wip/442-battery-fixes`; see the step 7 note below) | unchanged from 5 | any key moves |

Step 7 note (lead ruling R3, 2026-12-07; `docs/plans/2026-12-07-442-plan2-counted-run.md` on `wip/442-plan2`, section 7). Step 7 merges `origin/wip/442-battery-fixes` at dc55797dc, not `wip/442-ridge-book` at 59c74639e. dc55797dc descends from 59c74639e (and so from the mypy fix 0b676348a), and adds the 442 battery fixes: the `e17-battery` launcher mode, migration 661, the registry member set and the certificate binding member count and L. Measured with `git merge-tree` on 2026-12-07, against `origin/wip/723-sim3` and against origin/main: one conflict, in `.planning/todos/pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md`; keep both sides. Migration 661 has no 660 before it on any branch; that gap is harmless (no gate checks contiguity, see the migration map), so 661 keeps its number: it is unique across every wip branch (read 2026-12-07). The keys are expected unchanged from the step before (predicted, not measured: the branch edits research modules, scripts and the launcher, none in the rebuild or ic_measure closures). 442 plan 2 itself does not land in this window; it lands as its own batch after the window's columns are stored.

Step 4 conflicts (all in the simulation, resolved as stated):

- `kernels/price.py` (two hunks): take group 2's rolling `ret_autocorr` rewrite; in `variance_ratio` take group 2's `if len(log_rets) < window:` and keep main's `_log_returns(closes.astype(float))` (the same arithmetic as group 2's inline `np.diff(np.log(np.maximum(..., 1e-10)))`).
- `kernels/volume.py`: take group 2's rolling `vwap_dev_sigma` whole.
- `tests/fixtures/kernel_parity/production_golden.json`: never hand merge; take either side to clear the conflict, it is rewritten in step 6.
- `tests/unit/intelligence/test_feature_kernels.py`: the allow-list is nine, not ten or fourteen. Main's 12col split removed `ctf_source` from the path-dependent list and group 2 removed five more; the `PATH_DEPENDENT` set auto-merges to nine entries (three anchored, `bar_statistics_refresh`, `cross_asset_daily`, four regime kernels). Rename the test `..._reviewed_nine` and assert 9.
- `tests/unit/intelligence/test_basis_guard_invariant.py`: the seam test is parametrized `vwap_dev_sigma` on main and `ctf_source` on group 2; neither is path dependent in the merged tree. Use `calendar_above_wk_vwap` (path dependent, reads volume, so production guards it) and add `cut["ts_dt"] = _bars_ts(len(full["ts"]))` when `ts_dt` is among its inputs (the sim2 commit after b223ead5b). `bar_statistics_refresh` is not a substitute: it reads no volume, so production never guards it (independent review nit, 2026-12-06).

Step 5, the guard. A certified anchored column reaches its early return in `feature_inputs.column_memory_bars` and the anchored branch of `registry.feature_memory_bars`, and the reach it returns ignores a `builder_reach` it reads or declares. Today no column overlaps (26 anchored, 12 builder reach, none in both), so the exposure is nil; the guard makes a future overlap loud. `KernelRegistry.anchored_reach` raises `KernelRegistryError` when `declares_builder_reach(output)` is true; both sites reach it through `feature_memory_bars`. The test `test_an_anchored_column_with_a_builder_reach_is_refused_not_given_the_anchored_reach` in `test_anchored_start_independence.py` (under `tests/unit/intelligence/` on the 44 branches, not on main) builds a probe copy of the weekly anchored kernel that reads `hyg_lqd_ret_z` or declares its own reach, and a control probe that is admitted; with the guard removed, the two builder-reach cases fail (measured). Apply with `git cherry-pick 64abde183` (on `origin/wip/723-sim`, cdb8b7909 in sim2). Group 2 (indicagent-17) does not cover it.

Step 6, golden and expectations:

```
/home/bg/dev/indicagent/.venv/bin/python scripts/infrastructure/features_capture_kernel_parity_golden.py --production --reason "723 window: golden regenerated on the integrated tree"
```

It ran in about 62 s (16 cases, 4528 columns). Commit it alone. Then `tests/unit/tools/test_sweep_nlooks.py` EXPECTED is updated with the measured counts in the pin commit (the figures in the golden and tests section supersede group 2's own record of 1d 1,808, 1h 968, 15m 1,446, 5m 1,452).

Independent review of the hand-made resolutions (opus, report-only, 2026-12-06): no material finding; nits recorded here: use `EPS` for the `1e-10` literals in `price.py` and `volume.py`, and list the 11 moved golden columns in the golden commit body (`ret_autocorr_1`, `ret_autocorr_5`, `abs_ret_autocorr_1`, `variance_ratio_fast`, `variance_ratio_slow`, `variance_ratio_momentum_product`, `vwap_dev_sigma`, `vwap_dev_sigma_velocity`, `momentum_vol_regime_product`, `quarter_momentum_product`, `ctf_momentum`).

Measured gates on the head b223ead5b: full suite `pytest tests/unit/ -n 4` exit 1, 4 failed, 10706 passed, 5 skipped; the four reds are `test_sweep_nlooks.py::test_each_tf_declares_the_count_its_record_measures[5m, 15m, 1h, 1d]`, red until the pin. `tools/lint_env_check.sh` (it runs the mypy baseline in its lint-only env) exit 0.

Abort criteria, in order of severity:
1. A live fingerprinted run or resumable IC measure imports a module the merges touch (`snapshot.py`, `registry.py`, the kernels): stop, nothing lands.
2. Any key at a step differs from the window order at the top: stop and find the file that moved it; do not re-record keys to match.
3. A conflict outside the files named above.
4. The full suite is red outside the `test_sweep_nlooks` list (golden red before step 6 is expected).
5. `tools/lint_env_check.sh` is red on the final head.
6. `tools/gate.py` fails on the `feature_inputs.py` edit: the determinism proof is vacuous until todo 746 is ruled (the owner voided the frozen verdicts on 2026-12-05 and deleted their artifacts), so that failure is the expected posture and the lead rules on it; it is not evidence of a determinism break.

The real landing runs the window order at the top of this document (steps 1 to 10), pushes with `git push origin HEAD:main` after a fetch and rebase, and records the keys after each step and the final keys in the landing commit body.

## The 44-column lane, group 3, and the deletion commits (indicagent-17, 2026-12-06; merged at step 9 of the window order, after the ridge book and the seam fix, where sim3 measured it)

Source: `origin/wip/44-group3` at f2d2cc907, stacked on group 2 (e59c171a3) and carrying a clean merge of group A (892e25c72). Handoff note: `logs/lead/handoff-17.md` (untracked, on ubuntu1). Plan doc of the lane: `docs/plans/2026-12-06-admit-path-dependent-columns.md`.

What the branch adds beyond group 2 (five commits, in order): efe2cf6ac (the five daily-source bar statistics: `kernels/bar_statistics.py`, `DailySeriesRecord.bar_statistics`, `build_daily_records`, `bar_statistics_pass_through` with `builder_reach` and `definition`; the `bar_statistics_refresh` kernel deleted; `hma_slope_z` leaves `EXPECTED_NOT_JUDGED`), 34afaa9e6 (review nits), the deletion commit (`FeatureCache.refresh_regime`, its five cache fields and `_hma_slope_history`, the config fields `regime_cache_refresh_bars` and `min_bars_warmup` with their fixtures in 6 test files and `tests/fixtures/kernel_parity/manifest.json`, five vulture whitelist lines, `test_refresh_regime_updates_cache`; migration 659; the mypy, vulture and glossary baselines and ratchets shrink 365 to 363, 570 to 560, 140 to 139), and f2d2cc907 (plan notes).

Order: merge `wip/44-group3` (`--no-ff`) after `wip/44-group2` and group A (step 2 already holds 892e25c72, so the merge brings only the group 3 commits). Expected conflicts, all in shared test lines: `tests/unit/tools/test_sweep_nlooks.py` EXPECTED (recompute on the integrated tree: `tools.sweep_nlooks` per tf, or run the test and read the numbers; do not add deltas), `tests/unit/intelligence/test_feature_kernels.py` PATH_DEPENDENT (branch value 9: cross_asset_daily, calendar_above_wk_vwap, session_vp, session_levels, ctf_source and the four regime kernels; bc may change it) and its allow-list test name, `tests/unit/intelligence/test_feature_memory_reach.py` (keep `BUILDER_REACH` the seven cross-asset columns only and `BAR_STATISTICS_REACH` separate: `test_cross_asset_truncation.py` reads `BUILDER_REACH`; `test_pass_through_memory.py` imports both), `tests/unit/intelligence/test_declared_memory_covers_real_warmup.py` (the five statistics and `momentum_trend_product`, `reversion_hurst_product` listed as daily-record columns; `LONG_WARMUP_COLUMNS` empty), `tests/unit/test_code_health_ratchets.py` and `.mypy-baseline.txt` and `tools/vulture_whitelist.py` (recompute ratchets on the integrated tree with `tools.code_health.ratchets`, lower only; run `mypy src/ --ignore-missing-imports | mypy-baseline sync` in the lint env if the baseline filter fails on entries that no longer occur), `scripts/ops/ops_feature_column_screen.py` EXPECTED_NOT_JUDGED["1d"] (empty on the branch).

Migrations: 658 (group 2: `feature.ret_autocorr.window`, `feature.variance_ratio.window`, `feature.vwap_dev.window`) and 659 (retires `feature.regime.cache_refresh_bars` and `feature.cache.min_bars_warmup`; both rows exist in `config_state` and `config_schema`, history kept). Apply each live with `psql -f` and commit in the same breath; 659 deletes state and schema together (migration 632 guard: a key with both rows or neither at commit). Numbers: 658 and 659 the 44 lane. (An earlier note here put short interest at 657; `wip/short-interest-pit` still ships `654_short_interest.sql`, read 2026-12-07, so it renumbers to 660 at its own landing, per the ruling in the migration map.)

After the merge: regenerate the production golden once on the integrated tree (`scripts.infrastructure.features_capture_kernel_parity_golden --production --reason ...`, its own commit) and check with a diff of column digests per case that only these move: the 26 anchored columns (group 1), the 11 of group 2, the 7 of group 3 (`hurst`, `shannon`, `garch_ratio`, `hma_slope_z`, `adx`, `momentum_trend_product`, `reversion_hurst_product`) plus whatever bc and group A move; nothing else.

Proofs to rerun on the integrated tree (scripts in the handoff note, run with `REPO=<worktree>`): `startindep.py` (anchored columns, later-start replay on real SPY 5m, 15m, 1h), `g2check.py` (group 2 columns on SPY 1d and 5m), `g3check.py` (group 3 builder truncation on real daily bars, 5 columns, 0 mismatches expected). Measured tests: `test_anchored_start_independence.py` (under `tests/unit/intelligence/` on the 44 branches, not on main), `test_rolling_window_kernels.py`, `test_bar_statistics.py`.

Disclosures for the commit bodies: `streak_z` is NaN where a saturated streak has no spread; `variance_ratio` window not above its aggregation period raises; the five bar statistics read the last `hurst_window + 1` daily bars and the intraday stored values become the daily value as of the prior close (an intraday source stays refused, todo 674); the column screen's first intraday run needs a per-name daily clock; the daily builder costs about 2 s per name and three intraday passes repeat it (about 29 minutes on 8 workers, no cache by ruling); rebuild before any sweep, and the 732 item 3 precheck refuses a sweep whose stored batches were not written under the current rebuild key.

Keys: group 3 moves all four again (new module, `external_inputs.py`, `price.py`, `_cache_state.py`, `feature_factory_config.py`); measure after the merge and record in the commit body. Not measured here: the real landing, the integrated suite and lint with group 3, key values.

## Not measured

The full suite on the integrated head, `lint_env_check`, mypy, the determinism proof (vacuous until todo 746), the final vulture size on the integrated tree, and groups 2 and 3 of the 44-column lane.

## Window handoff (indicagent-4b, 2026-12-06; for the worker that runs the window)

What is where (all pushed to origin, none on main; tips read 2026-12-06):

| Branch | Tip | Role |
|---|---|---|
| `wip/723-rebased` | e31d84a93 | `wip/batch-723` rebased onto origin/main (25 commits, one conflict, vulture ratchet 568); suite exit 0 (10580 passed), lint_env_check exit 0 |
| `wip/12col-builder-passthrough` | 892e25c72 | group A (step 2) |
| `wip/12col-bc-fixes` | 06382e0a1 | carries 12col-bc c250e0af9 (step 3); its `_cache_state.py` change reviewed, no material finding |
| `wip/44-group2` | e59c171a3 | the 44-column lane's group 2, stacked on group 1 71c417d88, migration 658 (step 4) |
| guard | cdb8b7909 (in sim2) | `anchored_reach` refuses a builder reach (step 5); original 64abde183 on `wip/723-sim` |
| `wip/442-battery-fixes` | dc55797dc | step 7 (replaces `wip/442-ridge-book` 59c74639e, which it contains; step 7 note above) |
| `wip/723-sim2` | 547ed1da9 | the order through the seam-test fix, without group 3 (superseded as the reference by `wip/723-sim3-b2-r19` 45d580923) |
| `wip/b2-prestage-held` | a6312886d | B2 landing source (Part B), not part of this order |

Order of commands (superseded 2026-12-07 by the window order at the top; diff the final tree against `origin/wip/723-sim3-b2-r19` 45d580923, not sim2): the dry-run section above, steps 1 to 7, then step 8: the seam test fix (`calendar_above_wk_vwap`, `ts_dt` from `_bars_ts`; the sim2 commit after b223ead5b). Work in a detached worktree off origin/main, never the shared checkout, and compare the final tree to `origin/wip/723-sim2` with `git diff origin/wip/723-sim2 HEAD --stat`: apart from the base moving, only commits that landed on main since the simulation should differ. Before any push: `git fetch`, rebase if main moved, the full suite `pytest tests/unit/ -n 4` (no `-q`, exit code from `PIPESTATUS`), `tools/lint_env_check.sh` (it runs mypy against the baseline), then `git push origin HEAD:main`. Record the final four keys in the landing commit body; the table keys are for the simulation and move again if main or any branch moves.

Abort criteria: the list above (a live fingerprinted run importing a touched module; any key differing from its row; a conflict outside the named files; a red outside `test_sweep_nlooks`; lint red; `tools/gate.py` failing on the determinism proof is the expected posture until todo 746 and is the lead's ruling, not a determinism finding). The audit pid holding the slot must have exited before the landing.

Measured: keys at each simulated step (table above); golden regeneration 62 s (16 cases, 4528 columns); suite and lint results (723-rebased e31d84a93; sim 4372a34fb red only on `test_sweep_nlooks` plus a mypy failure from 442, fixed in 0b676348a; sim2 b223ead5b: 4 failed, 10706 passed, 5 skipped, only `test_sweep_nlooks`, lint exit 0); the guard overlap is empty today (51 anchored-member outputs, 12 builder-reach outputs); independent opus reviews, report-only: `_cache_state.py` no material finding, integration resolutions no material finding.

Not measured: the real landing (nothing is on main); the determinism proof (vacuous until todo 746); the 44-column lane's group 3 and any later 12col commits (they move the keys again); the `test_sweep_nlooks` EXPECTED counts at the landing; the RSS of a 600-name 442 cell (5.0 versus 3.2 GB, owed to the 442 plan in a free slot); migration number clashes beyond the map above (re-run `test_migration_number_uniqueness` on the real tree).

Worktrees to remove after the landing (clean, mine): `wt-12fix`, `wt-723r`, `wt-723sim`, `wt-723sim2`, `wt-723plan`, `wt-442fix`, `wt-gateq2`. Keep `wt-61b2` and the superseded worktrees until the B2 landing is done, `wt-sweep` and `corpus-run-0380ad27` (chain-post-ic uses them), and `wt-725` (owner unknown).

## Window handoff addendum (indicagent doc lane, 2026-12-07; applies an independent opus review)

Facts below were read from git on 2026-12-07 or measured in a scratch worktree on `origin/wip/723-sim3` (81c3dc2a4, the simulated integrated tree with group 3). Origin/main at that time was 9586769d5; its four keys re-measured as 0de904b9 4f67daf5 6c0c367d d276d141.

Expected keys after group 3 (measured on sim3), so abort criterion 2 can fire at that step:

| Step | rebuild | monitoring | proposer | regime_volatility |
|---|---|---|---|---|
| main today | 0de904b9 | 4f67daf5 | 6c0c367d | d276d141 |
| sim3 (steps 1 to 7 plus group 3) | 1ed5fcb0 | 6f5ac9fd | 057f4676 | 8851302b |

The B2 and 703 commits below also edit `services/backfill_feature_factory.py`, which is hashed into `rebuild_code_key` (`_WRITER_MODULE`), so they move the rebuild key (and the job keys that close over it) and the sim3 row is not final. Their landed values are not measured here.

Where B2 and 703 land: superseded by the window order at the top (B2 is step 11; 703 is already in step 1, patch-identical inside `wip/723-rebased`). The merge-test notes below are kept for the record.

- B2 against sim3 conflicts in `kernels/price.py`, `kernels/volume.py`, `kernels/cross_tf.py`, `services/backfill_feature_factory.py`, `tests/unit/services/test_backfill_feature_factory.py` and `tests/unit/test_code_health_ratchets.py`. The resolution of each is the worker's to derive (not measured here; a guess is that the kernel conflicts come from batch-723 content B2 carries, which would favor the integrated side). The ratchets are recomputed, lower only.
- 732 (`wip/732-precheck`, c6fd0e4a2) against B2 conflicts in `tests/unit/test_ic_sweep_launch.py` only. If 732 lands first, add `TF=""` near line 34 of `scripts/ops/ic_sweep_launch.sh`: line 137 reads `${TF:-1d}` and the script never assigns `TF` (B2 passes `--tf`).
- 703 (`wip/703`, tip cadf9cd2f, two commits on main: b3d775411, the `run_rebuild_stage` split, and the 682 patch on top) edits the same writer module and conflicts with both B2 and sim3 in `services/backfill_feature_factory.py` and its test file. Merge the branch once; never take b3d775411 and the 682 patch as two separate merges. Order the three (B2, 703, sim3) so each conflict is resolved once, and re-measure the keys after the last.

Before `--new-run`, apply the migrations live and read each back (the full list is in the window order at the top; this paragraph keeps only the reasoning on unseeded keys). The live `config_state` has none of the rows for 640, 648, 649, 655, 656 and 658 (read 2026-12-07; 641 is tag data and the live `tag_vocabulary` has no `macro_basket_%` rows). `current_identity` (`services/corpus_rerun.py`, the `values = {key: cfg.get_sync(key) ...}` line, 2099 on sim3) hashes an unseeded pinned key as None (`values` holds `key: None` because `ConfigService.get_sync(key)` returns its default, None, for a key absent from the cache `load_config_service_sync` filled from `config_state`; `apr_hash` is the sha256 of that whole dict, read 2026-12-08), so a run started before the seeds exists pins a different APR hash than the code expects. One at a time, in number order: `psql -f production/migrations/<n>_*.sql` for 640, 641, 648, 649, 655, 656, 658, then read back (`select config_key, config_value from config_state where config_key in (...)` for the APR keys named in each file; `select tag from tag_vocabulary where tag like 'macro_basket_%'` and the six `instrument_tags` rows for 641) and confirm `apr_unseeded` is empty in the run identity. Commit each file in the same breath as it is applied.

Coverage of the golden. In the sim3 golden commit 6 of the 7 group 3 columns move (`hurst`, `shannon`, `garch_ratio`, `adx`, `momentum_trend_product`, `reversion_hurst_product`); `hma_slope_z` does not move in any of the 16 cases (a guess: it is all NaN on the 1200-row golden cases, since its slope history needs more daily bars). `flight_quality_trailing` is not in the golden at all (0 occurrences), which the 12col review's finding 1 asked for; adding it is still owed to the golden commit. What covers them instead: `hma_slope_z` by `test_hma_slope_z_is_nan_until_the_slope_history_fills` and the daily-record builder test in `test_feature_kernels.py`, the memory-reach table in `test_feature_memory_reach.py`, `test_declared_memory_covers_real_warmup.py`, and the real-data `g3check.py` proof (it loops every `BAR_STATISTICS_COLUMNS` entry, so it includes `hma_slope_z`; the scripts are under `tools/proof_scripts/` on `wip/746-proof-scripts`); `flight_quality_trailing` by `test_feature_memory_reach.py`, `test_cross_asset_truncation.py`, `test_feature_vectors_rows.py` and the date-aligned case in `tests/unit/services/test_backfill_feature_factory.py`. None of these is a digest on real bars; say so in the golden commit body.

Rollback. Revert the merge range with `git revert -m 1 <merge sha>` per merge, newest first, on main with a fresh `git fetch` and the full suite. Migration 659 does not revert with the code: re-insert the two retired rows by re-running migration 151's and 153's INSERT blocks for `feature.regime.cache_refresh_bars` (30) and `feature.cache.min_bars_warmup` (16) (state and schema together, history kept; the migration 632 guard needs both rows or neither). The APR seeds of the other migrations are additive and stay. Keys return to the main row above only if every key-moving commit is reverted, then measure.

## Reconciled with origin/main (indicagent-f4, 2026-12-07)

Main moved 18 commits past this plan's base (143f9f54c to 5f4c23201: trims B1 and C2, the todo condensations, the PRIORITIES rewrite 862025c76, todos 753 and 754, the 732 claim renewals). Measured, not inferred:

- Every one of those commits touches only `.planning/` and `docs/`; no code moved. The four keys on 5f4c23201 measure 0de904b9 4f67daf5 6c0c367d d276d141, the same as the step 0 row, so every key row in this plan still applies.
- Every branch tip in the handoff table is unchanged on origin (read 2026-12-07). The input table's `wip/442-ridge-book` row was stale (3fe19920f; the tip is 59c74639e) and is corrected.
- `git merge-tree` of each window branch against current main: clean for the window branches (`wip/723-sim3`, `wip/723-rebased`, `wip/12col-builder-passthrough`, `wip/12col-bc-fixes`, `wip/44-group2`, `wip/44-group3`) and for the later landings checked alongside (`wip/b2-prestage-held`, `wip/703`, `wip/732-precheck`, `wip/741-floor-apr-migration`, `wip/753-grid-budget`). `wip/442-battery-fixes` has its one known conflict (the 442 todo, keep both sides). None of the trims deleted or rewrote a file a window branch edits. Only `wip/b2-prestage-held` edits PRIORITIES.md (it deletes the 722 row, which main still holds as written), and it merges cleanly onto the rewritten file.
- `wip/723-sim3` then `wip/442-battery-fixes` merged onto current main in a scratch worktree: the doc and planning tests (`test_no_dangling_references.py`, `test_todo_priorities_link_integrity.py`, `test_doc_schema_numbers.py`, `test_todo_churn.py`, `test_rebuild_preconditions.py`) pass, 93 tests.
- No PRIORITIES or STATE step of this plan changed, with one exception fixed on main in bd8b7ebaa (the PRIORITIES 736 row and todo 736 said migration 654 for short interest; now 660): and the todos it cites (442, 601, 674, 682, 703, 711, 723, 732, 741, 746) are all still pending on main. The window's own landing commit closes 723 and updates STATE.

Three doc-test reds this plan itself raised on main (`test_docs_reference_nothing_new_that_is_gone`), fixed in this commit: the scratch worktree path in the dry-run setup and the first removal-list entry carried the repo-name prefix, which the unit-name pattern reads as a systemd unit (now written `wt-723dry` and `wt-12fix`), and the full path of `test_anchored_start_independence.py`, which exists only on the 44 branches until the window lands, is now named by file with its directory in prose.

Two corrections, both in place above: no gate refuses a gap in migration numbers (so 661 keeps its number), and short interest is still 654, not 657 (now ruled: it moves to 660 at its own landing).

Worktrees of this reconciliation (clean, f4's; remove after the window): `wt-f4-723plan`, `wt-f4-723chk`.
