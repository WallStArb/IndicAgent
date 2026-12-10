# Slot K runbook (0f, 2026-12-10), supersedes the scattered notes

Supersedes for the steps below: k-slot-rehearsal.md (and its 0f checklist section), post-window-order.md section "Recommended order", t9b-landing-note.md, and the K parts of held-landings. Written from reading, not from running. Every figure marked GUESS or NOT MEASURED has no measurement behind it.

Which ruling governs: held-landings 01:50Z said K = T9b and short interest only, 442 plan 2 later in a K2. The 02:00Z ruling then says one slot K after step 7 with all movers plus 747 tasks 5 and 6, and the recapture as part of the 442 step. This runbook follows 02:00Z (all in one). If the lead returns to the split, steps 4 (442) and 8 (recapture) move to K2 and the 442 commits are taken out of the base (the v3 base contains them).

## 0. Branches and state read on 2026-12-10

- Base: `origin/wip/0f-k-slot-v3` f0fc086b3 = K tip c7960d9d3 (merge of T9b `0b2a7400b`, 442 plan 2 `e907c41df`, short interest `65104fc12`) + vulture fix cherry-pick d7137e75e, whitelist 556. 94 commits ahead of origin/main, 0 behind; the merge-base is a6c5149cf, which is main's head today (re-check with `git rev-list --count origin/wip/0f-k-slot-v3..origin/main` at the slot; any main commit since needs a rebase and the key re-measure).
- On top: `origin/wip/0f-747-on-k-v3` 3333f9e8e (747 tasks 5 and 6; 4 union hunks, test_run_spec_book stub fix).
- Live DB read 2026-12-10: none of these keys exists yet in config_state: infra.research.snapshot_feature_column_block (666), infra.run_guarded.mem_floor_gib.{book_run,member_masks,s0_grid}, infra.research_runner.workers.book_run (662), infra.run_guarded.disk_floor_gib.book_run (665), feature.short_interest.unconfirmed_buffer_sessions and infra.finra_capture.* (660), alpha.research.segment.* (664). Tables short_interest and short_interest_publication do not exist. 661 (e17 battery APR) is live (2 keys). 668 is live (ledger 2026-12-09c).
- Not on any K branch: nothing else is owed; 663 (753), 667 (754) are separate non-key items; 669 (tags) is separate and not a key mover.

## 1. Preconditions (all must hold; stop otherwise)

1. Step 7 (final select_books read over vintage_1) is done, the scope-all pilot has passed, the landing freeze is lifted.
2. No ic_measure, corpus run, sweep or battery live or resumable: `systemctl list-units --all | grep indicagent`, `tools/todo_claims.py`, `scripts/ops/db_contention.py` (exit 0), `pgrep -af 'ic_measure|corpus_rerun|ic_sweep|e17_null_battery'`. A mover landed under a live ic_measure discards its completed cells.
3. Heavy slot free (the sweep chain, 702 replay and the member-set launcher are heavy jobs).
4. Shared checkout is on main and clean; remember the standing rule: after any push to main run `git merge --ff-only origin/main` in the shared checkout at once, or corpus_pilot.sh refuses.
5. Triple BEFORE (record it): from a worktree at origin/main run the key command in section 6. Expected today (measured 2026-12-10 on main a6c5149cf by the lead's rehearsal): rebuild 13a8247b, monitoring 3a372057, proposer 74bba613, regime_volatility f31a8a2e. Re-measure; do not trust this line.

## 2. Build the landing head (detached worktree off origin/main, never the shared checkout)

```
git fetch origin
git worktree add --detach <slot-k worktree> origin/main
cd <slot-k worktree>
git merge --no-ff origin/wip/0f-747-on-k-v3        # brings v3 (K plus vulture fix) and 747 in one merge; main is its ancestor line
```
If main moved: `git merge origin/main` into the branch first and re-resolve (rehearsed conflicts: runner.py imports, RunContext, run_spec.py RunContext call; resolution in logs/lead/747-on-k-rehearsal-0f.md). Expected: no conflict at the K base when main equals a6c5149cf. Land as one push in the order below only if the lead wants separate commits; the branch as built is one merge.

## 3. Migrations: apply order, commands, post-apply checks (apply BEFORE the code lands; each is APR-only or additive, in one transaction, no VACUUM owed)

Host psql form (the repo doc's docker form also works): `PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -v ON_ERROR_STOP=1 -f production/migrations/<file>`. Dry run first for each: `.venv/bin/python tools/migration_dry_run.py production/migrations/<file> --readback "<query>"` (rolls back).

| Order | File | Creates | Post-apply check (read-only) |
|---|---|---|---|
| 1 | 666_snapshot_feature_column_block_apr.sql | APR key infra.research.snapshot_feature_column_block = 16 | `select config_value from config_state where config_key='infra.research.snapshot_feature_column_block'` = 16; one config_history row changed_by 'migration_666'. snapshot.py refuses a build with sources while it is unset, so this precedes any run on the new code. |
| 2 | 662_book_run_mem_floor_apr.sql | 4 keys: mem_floor_gib.book_run (28), mem_floor_gib.member_masks, mem_floor_gib.s0_grid, research_runner.workers.book_run | `select config_key, config_value from config_state where config_key in (...)` returns 4 rows (values as in the file) |
| 3 | 665_book_run_disk_floor_apr.sql | infra.run_guarded.disk_floor_gib.book_run = 200 | 1 row = 200 |
| 4 | 660_short_interest.sql | tables short_interest_publication, short_interest; views *_current; 4 APR keys (feature.short_interest.unconfirmed_buffer_sessions, infra.finra_capture.max_attempts, request_interval_s, request_timeout_s) | `select to_regclass('short_interest'), to_regclass('short_interest_publication')` both non-null; 4 keys present; 0 rows in each table. Its header says not to apply before the lead rules: the lead's ruling for this slot is the authority. Then the writer's load proof (runbook block B3c in logs/lead/landing-checklist-2026-12-05.md; command not re-read here): 312 current calendar dates, 0 rows available before the end of the publication day, the rerun reports up_to_date. |
| 5 | 664_segment_disclosure_apr.sql (747) | 4 keys alpha.research.segment.{idio_vol_window_sessions, liquidity_window_sessions, min_names, min_tested_sessions} | 4 rows. Until applied, run_spec prints "segment settings not set" and writes no table (by design). |

Rollback of any APR-only migration: its header's reverse (DELETE the key's rows from config_history, config_state, config_schema); 660's reverse is DROP of the 2 views and 2 tables (empty before the writer runs). 668 and 669 are not part of this slot.

## 4. Land the code

Gates on the merged head, in this order (run in the slot worktree, logged to logs/lead/suites/summary.log as `slotk-*`, one suite at a time, `-n 4` while a heavy job runs, `-n auto` otherwise):
1. ruff, black, `tools/check_glossary.py`, `tools/lint_env_check.sh` (exit 0; v3 and 747-on-k-v3 each passed it; the merged head is not yet measured).
2. Full suite `.venv/bin/pytest tests/unit/ -n auto` exit code. Expected red at this point, measured on the K tip (8 failed and 4 collection errors): test_capture_member_memory (5), test_member_sources[daily_residual] and [seasonality], test_battery_pass committed records, and the 4 test_generate_combined_feature_spec errors (APR keys unapplied; may clear after section 3, NOT MEASURED). The fixture failures clear at step 8, the battery ones at step 9.
3. Ratchets: `.venv/bin/pytest tests/unit/test_code_health_ratchets.py` (vulture_whitelist 556, mypy_baseline 362). None may grow.
4. Determinism proof is vacuous until todo 746; `tools/gate.py` fails its determinism step on research edits: say so in the commit body (T9b used test_snapshot_streaming.py's pinned golden hashes as its evidence).
5. One independent review of the whole K branch (migrations, writers, key movers; held-landings 09:00Z requires it). Fix and re-review until nothing material remains.
6. `git push origin HEAD:main` as its own step, then `tools/ci_status.py --wait`, then `git merge --ff-only origin/main` in the shared checkout.

## 5. Keys: fingerprints and triple

After the merge and before the push, and again on the pushed head:
```
.venv/bin/python - <<'PY'
import sys; sys.path.insert(0,'.')
from services.ic_measure import job_code_key
from services.backfill_feature_factory import rebuild_code_key
print(rebuild_code_key()[:12], *(job_code_key(j)[:12] for j in ('monitoring','proposer','regime_volatility')))
PY
```
Expected after K (measured in the rehearsal, 12-char forms in post-window-order): rebuild 13a8247b3f76 (must NOT move; if it moves a feature rebuild is owed, stop); monitoring 559b0c5723da, proposer d70fa051e7b8, regime_volatility 047cc9a13168. Any other triple means the head differs from the rehearsal: stop, find the module that moved it (bisect by reverting one file at a time, as done for v3), do not land. Also `tools/pin_drift.py` will name the runner and pinned-closure drift for pins older than the landing (expected, by the 747 runner edit and 442).

## 6. Fixture recapture (member_memory_199.json), after the 723 rebuild has written batches under the landed code

Do this only after step 7's rebuild of the stored 1d `feature_vectors` batches. Full reasoning and the expected change are in the 0f section of k-slot-rehearsal.md; the command:
```
# names.txt: stored 1d columns of the counted 1d sweep record joined to concept_registry, minus is_control (names only)
.venv/bin/python scripts/research/capture_member_memory.py names.txt tests/unit/research/fixtures/member_memory_199.json \
    --pin <sha of the landed main head> --config-projection-hash <hash read from the stored batches' provenance (PROVENANCE_SQL), never from the old header> \
    --source "<where the names came from>"
```
Old pin 23159d7e..., captured at b878d82da. Consumers: test_capture_member_memory, test_generate_combined_feature_spec, test_null_battery_combined_features (asserts 199 members, L 1164, tau ((5,20),(20,55),(60,44),(200,80)): re-derive from the new file, do not patch to green). Then `scripts/ops/member_set_launch.sh <batch_worktree> <capture.json>` (heavy slot) writes research/certificates/e17_member_set_ridge_multi.json; commit both together. Column count may change (NOT MEASURED).

## 7. ic_measure re-measure and the battery re-records

- ic_measure rerun under the final triple (the job keys moved, so every completed unit under the old keys is replaced; at present only proposer and regime_volatility have units, monitoring has none unless members exist): launcher `scripts/ops/ic_measure_launch.sh`; duration NOT MEASURED here (GUESS: the chain's recorded ic_measure time on the last pilot is the right figure; read it from logs before committing a slot length).
- Battery pass re-records, needed because short interest moves the recorded battery code keys of daily_residual and seasonality (test_recorded_battery_code_keys_are_unchanged x2 and test_committed_records_are_current_passes are the red tests). The lead's 3e estimate is 18 h for the re-record (a GUESS, not measured by me). Existing records for reference: daily_residual 4000 sims per cell, seed bases 7,000,000 and 8,000,000 (DECLARED_REPLICATIONS, both required), specs daily_residual_h5.yaml and daily_residual_h5_core.yaml; seasonality 1000 sims, seed base 0, specs seasonality_h5.yaml and seasonality_h5_core.yaml. Per record, per block:
```
.venv/bin/python scripts/research/e17_null_battery.py <out.json> --sims <N> --workers 6 \
    --battery <src.intelligence.research.null_battery_daily_residual | ..._seasonality> --cell-dir <dir> --seed-base <base>
.venv/bin/python scripts/research/bind_battery_pass.py --battery <module> --spec research/specs/<family>_h5.yaml \
    --spec research/specs/<family>_h5_core.yaml --driver <block1.json> [--replication-driver <block2.json>] --driver-commit <sha> --seed-base <base1> [--seed-base <base2>]
```
(Flags as in the scripts' docstrings; `--seed-base` on the driver is the one documented for the cell seeds; confirm the exact driver flag spelling with `--help` before arming. A run is resumable with the same command; one run per `--cell-dir`; a record is never overwritten, so the new record has a new date in its filename.) Run them one at a time in the heavy slot; both are CPU-heavy.
- Then update the three red tests' expectations only through the new records, never by editing the key literals.

## 8. Ledger entry skeleton (lead writes it only after owner confirmation)

```
## 2026-12-10x (or the landing date): slot K, the key movers T9b, 442 plan 2, short interest and 747 land together; the job keys and the battery keys move (lead record, owner veto reserved)

Rule. Key movers land in one slot after step 7 with no ic_measure live or resumable (2026-12-10 02:00Z ruling). The slot's members: T9b S0 streaming (snapshot.py; migration 666), 442 plan 2 (feature_inputs.py and the plan 2 tasks; migrations 662, 665), short interest (dividends, panel, snapshot and six new modules; migration 660, tables short_interest and short_interest_publication), 747 tasks 5 and 6 (runner.py, segments; migration 664, a table disclosure only, no statistic changes).
Keys. rebuild_code_key <before> -> <after> (expected unchanged 13a8247b3f76). ic_measure job keys: monitoring <3a372057...> -> <final>, proposer <74bba613...> -> <final>, regime_volatility <f31a8a2e...> -> <final>. Battery code keys: daily_residual <old> -> <new>, seasonality <old> -> <new>; the two battery pass records are re-recorded (new files, commits <sha>, seed bases ..., sims ...).
Effect on the count. No cell is measured by this entry. Every completed ic_measure cell under the old job keys is discarded and rerun; no counted look is added, none is removed. The segment tables (747) are disclosures: the pooled statistic and the recipe hash do not move.
Disclosed trades. CalendarChangeRecord no longer carries the capture ids of a moved date (vulture offset). The member memory fixture recaptured at <sha>: column count <n>, L <value>, tau classes <tuple>.
Verification. Suite exit <n> at <sha>; lint_env_check exit 0; ratchets vulture 556, mypy 362; independent review <id>; triple measured on the pushed head.
```
Fill every angle bracket from measured output; nothing here is a result.

## 9. Order summary (one line each)

preconditions -> before-triple -> build merged head -> dry-run and apply 666, 662, 665, 660 (+B3c proof), 664 -> gates -> review -> push and ff the shared checkout -> after-triple -> recapture fixture and member-set file (after the rebuild) -> ic_measure rerun -> battery re-records (18 h GUESS) -> green suite -> ledger entry after owner confirmation.

## 10. Filled from reads on 2026-12-10 (flags from `--help`, nothing executed)

Key triple to record on the pushed head (section 5 command): rebuild 13a8247b3f76 (must not move), monitoring 559b0c5723da, proposer d70fa051e7b8, regime_volatility 047cc9a13168. Any other triple: stop, bisect by reverting one file at a time.

B3c writer (migration 660 tables): per logs/lead/landing-checklist-2026-12-05.md line 278: apply the migration, then `.venv/bin/python -m services.short_interest_writer --apply`; read back 312 current calendar dates and 0 rows available before the end of the publication day.

Battery driver flags (`e17_null_battery.py --help`, `bind_battery_pass.py --help`): driver `out --sims N --workers 6 --battery <module> --seed-base <base> --cell-dir <dir>` (`--cells`, `--sessions`, `--merge-only` exist; one `--cell-dir` per run; same command resumes). Binder: `--battery <module> --spec <yaml> [--spec <yaml> ...] --driver <block1.json> [--replication-driver <block2.json>] --seed-base <base1> [--seed-base <base2>] --driver-commit <sha> [--out-dir]`; `--spec`, `--driver`, `--replication-driver` and `--seed-base` repeat. Section 7 above is corrected to these spellings (a second seed-base block goes in `--replication-driver`, not a second `--driver`). Records now on disk: research/battery_passes/daily_residual_2026-11-21.json, seasonality_2026-11-21.json (family10_volume_shock_2026-11-24.json is not a K record).

### K re-measure route (lead ruling 2026-12-10): direct guarded `services.ic_measure --run-id <pinned> --tf <tf>` at the K head. No new pin, no new launcher.

Why it works (read 2026-12-10, quote again before running): the launcher judges the run's state, the module does not. `scripts/ops/ic_measure_launch.sh` refuses on `ic_preflight_judge` (`[ "$icm" != "completed" ]`, and `[ -n "$recorded" ] && [ "$head" = "$recorded" ]`: worktree HEAD must equal corpus_run.code_commit) and then runs `services.corpus_rerun --run-id "$RUN" --through ic_measure` (launcher line 103), not `services.ic_measure`. `services/ic_measure.py` has no `code_commit` reference at all and uses `--run-id` only as provenance (`run_id=self.args.run_id`, line 1825; the flag at 2266). A unit is skipped only when `completed_provenance_batch(read_conn, spec)` finds its `batch_key` (line 1365); `spec.code_key = job_code_key(job)` (line 2234) is in that identity, so a moved key is a new identity: computed and written with `replace_where`, replacing the prior unit (`prior_completed_unit` reports would_replace).

Executor checks (run in order, C0 first; any failure means stop and tell the lead, never bypass):

C0. Disk headroom and the table state (no manual decompress; corrected 2026-12-10 after the opus review, which showed the earlier C0 premise was wrong). Every replacing load of `services/ic_measure.py` targets one table: `TARGET_TABLE = "feature_ic_scores"` (line 157; `_spec` line 2228; `replace_where = {tf, symbol: POOLED_SYMBOL, regime_scope}` per job, line 2215); confirm with `grep -n "target_table\|TARGET_TABLE" services/ic_measure.py` (expect no other table). The module decompresses it itself: `execute_unit` writes through `write_session.connection()` (ic_measure.py:1374), which opens `compressed_hypertable_write_session(conn, TARGET_TABLE)` (1507; `decompress=True` by default, services/batch_support/write_session.py): it checks decompress headroom (`_assert_decompress_headroom`), pauses any compression job, decompresses every compressed chunk, and the precheck then runs on that connection and sees none. `write.close()` per tf (ic_measure.py:1719) recompresses every chunk and runs a bare VACUUM. A standalone call of `bulk_load._bulk_load_precheck` on a plain connection DOES report 1 overlapping compressed chunk (measured 2026-12-10, 12 of 12 pairs), but that is not what the real run does; the replace path already worked on this table (1d proposer and regime_volatility units of run 903dd334 are `superseded` by run 0380ad27). So no decompress step is owed and none is written.

The checks the executor runs, read-only, at K time (the scope-all measure adds chunks first):
```
psql -c "select pg_size_pretty(hypertable_size('feature_ic_scores')), count(*) from feature_ic_scores"
psql -c "select chunk_schema||'.'||chunk_name, range_start, range_end, is_compressed from timescaledb_information.chunks where hypertable_name='feature_ic_scores' order by range_start"
psql -c "select config_key, config_value from config_state where config_key like 'infra.compressed_hypertable_write_session.%'"
df -h <the disk_path value from that APR read>      # measured 2026-12-10: /, free floor 0.10
```
Measured 2026-12-10, before the scope-all measure: 1 chunk (2025-12-08 to 2026-01-07) compressed, 3,660 rows, 208 kB. If the K-time uncompressed size (`before_compression_total_bytes` from `chunk_compression_stats('feature_ic_scores')`) exceeds about 20 GB, or `_assert_decompress_headroom` would refuse (free space after the decompress below the APR floor), STOP and send the lead the numbers. Expected after a clean exit: every chunk compressed again (`is_compressed` true) and no jobs left paused. A killed process (SIGKILL, OOM) skips the session cleanup and leaves the table decompressed: recompress with `select compress_chunk('<chunk>', if_not_compressed => true)` per chunk, check `count(*)` unchanged, and re-enable any paused compression job (`select job_id, scheduled from timescaledb_information.jobs where hypertable_name='feature_ic_scores'`; none exists today). Expected total row count after the run: the sum of the new units' `row_count` (the replacing DELETE takes the whole (tf, POOLED, regime_scope) of each unit, so the table holds exactly the new units' rows).

Which units exist: `_DEFAULT_JOBS` is proposer and regime_volatility (ic_measure.py:173); monitoring runs only with members and the table has no `ic_measure.monitoring` rows today, so the monitoring job key moves without units to re-measure unless members exist at K time (check the C4 before-counts).

C1. The direct path does not refuse on the run state. From a worktree at the K head:
```
grep -n "code_commit" services/ic_measure.py                    # expect: no output
grep -n "completed_provenance_batch(read_conn, spec)" services/ic_measure.py   # expect: execute_unit only
grep -n "run_id" services/ic_measure.py | grep -n "args.run_id\|parse_run_id"  # expect: provenance use only
.venv/bin/python -m services.ic_measure --run-id <pinned> --tf 1d --dry-run   # read-only: expect would_replace per unit, no refusal
```
If the dry run refuses on step status or commit, stop: the fix is a one-flag change to that guard with an independent review, not a bypass.

C3. Guards stay on, including the three the launcher runs before its job: `hold_continuity_gate "$RUN"` (launcher line 79: the bars are still the ones the run's features were built from; a nightly between the pin and K would otherwise pair new-bar targets with old-bar features under the old run id; ic_measure's own `check_bar_digests` only compares within one process), `block2_gate` (line 83) and `run_resource_scope` (line 51). The executor wraps the direct command exactly as the launcher does, no weaker: `heavy_job_live` refusal (no corpus_rerun, ic_measure, ic_sweep_recorder or backfill live), `window_gate`, `host_gate`, `MEM_FLOOR_KB` from APR `infra.run_guarded.mem_floor_gib.ic_measure`, `GUARDED_STAGE=ic_measure run_guarded <out> .venv/bin/python -m services.ic_measure --run-id <pinned> --tf <tf>` per tf, one tf at a time, after `python -m services.corpus_rerun --quiesce` (timers held) and with the hold kept afterwards (KEEP_HOLD semantics: do not `--release` until the intraday recheck of C6 passes). The helper names are the launcher's (`scripts/ops/guarded_run_common.sh`; read lines 40-110 of the launcher and copy its preamble, do not retype it).

C4. Unit counts before and after, per (tf, job key). Before the run (the pinned run's units; table and columns from `provenance_batch`, `writer`, `tf`, `status`, `unit_key`, `run_id`):
```
psql -c "select target_table, tf, writer, status, count(*), count(distinct unit_key) from provenance_batch where writer like 'ic_measure.%' and status='completed' group by 1,2,3,4 order by 1,2,3" > before_units.txt
psql -c "select tf, count(*) from feature_ic_scores group by 1 order by 1" > before_rows.txt
```
After: same two queries to after_*.txt. Assert (a) per (tf, writer) the number of distinct completed `unit_key` is equal; (b) every unit_key of the before set now has its latest completed batch under the K code_key, the old row `superseded`: `select unit_key, batch_key, code_key, status, generation, run_id from provenance_batch where writer like 'ic_measure.%' order by unit_key, generation` and `code_key` of the newest completed row per unit_key equals `job_code_key(job)` of the K head (migration 578's guard does not block rows under an already-completed run); (c) the direct route skips corpus_rerun's `_step_ic_measure` checks (corpus_rerun.py:2121-2156: one completed row per unit_key owned by the run, POOLED lookaheads per horizon) and the d19 and canary steps, so also read the POOLED lookahead rows per horizon, count rows reaching oos_start (expect 0; the module refuses them) and state in the ledger record that the canary verdict predates K or rerun it; (d) row counts per tf equal, or each difference explained by a named K mover (a new APR computational key or inputs: name the key). An unexplained difference is the 746 finding: stop.

C5. research_run.code_commit is untouched: records stay at the pilot commit, so the 1d recheck under the recorded worktree keeps working. Check: `select distinct code_commit from research_run where run_group in (<sweep run_groups>)` equals the pilot commit before and after. The ledger entry (the lead's, after the owner-facing record exists) states that records after K carry the K job keys (provenance_batch rows), not research_run.code_commit.

C6. No sweep-record recheck belongs here (corrected after review). The K re-measure writes `feature_ic_scores` and `provenance_batch` only; `research_run` has one writer (the S6 ledger) and gets no new records, so there are none to recheck. `ic_sweep_recheck.py` refuses a worktree whose HEAD differs from `--code-commit` (`_require_worktree_at`, lines 420-429) and selects records by that commit, so it cannot be pointed at the K head; running 3c at the recorded worktree again would only repeat the pre-K proof. The K-head determinism proof is todo 746 (section 11).

## 11. Recheck steps after K lands (gap check, 2026-12-10)

- Step 3c (ic_sweep_recheck --tf, per tf, under the recorded code worktree) proves the RECORDED code reproduces the recorded sweep records. It does not prove the K-head code reproduces them. K edits panel.py, snapshot.py (T9b streaming), dividends and the short interest modules, which sit under the recorded panels.
- Therefore the one gap is the K-head determinism proof, which is todo 746 (replacement of the voided repro_frozen). Not covered by 3c, and no other step in this runbook closes it. T9b's evidence so far is the pinned golden hashes of test_snapshot_streaming.py only.
- Records bound to the old ic_measure job keys: discarded and rerun by section 7; a rerun is a new measurement, not a recheck, so no extra step is owed beyond comparing the rerun's counts with the old rows (counts only; values may legitimately differ only if a K mover changes inputs, which would itself be the 746 finding).
- battery_code_key records: re-recorded (section 7); the red tests test_recorded_battery_code_keys_are_unchanged and test_committed_records_are_current_passes are the check.
- member_memory_199 recapture (section 6): derived from the stored batches after the rebuild; its tests re-derive from the new file. No recheck beyond those tests.

## 12. Pointer: 746 replay capture (queued behind K)

Needs: a counted run to exist (after the pin), a quiet tree and a heavy slot the lead names; the todo's candidates are (a) capture a frozen run on a quiet tree then replay after edits (repro_frozen has no capture mode today) or (b) the sample-equality rebuild of ic_sweep_recheck.py, pointed at the K-head tree against the recorded sweep (the script refuses a worktree whose modules resolve elsewhere and reads --code-commit from the records; it does NOT accept a worktree at a different head: `_require_worktree_at` refuses when HEAD != --code-commit, so a K-head proof needs a changed or new tool, which is 746's decision). Plan doc: docs/plans/2026-12-05-determinism-proof-after-the-frozen-verdict-void.md (recommendation: capture first, rebuild to verify). The ledger entry is owner-confirmed in the lead's session.

## 13. Not measured (stays open)

Duration of any heavy step, and whether the merged K head passes lint_env_check and the full suite.
