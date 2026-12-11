---
objective: O3
status: pending
priority: P2
filed: 2026-11-29
source: todo 686 hotspot report (lead indicagent-3d ruling 2026-11-29, scope 3)
claimable: true
---

# Refactor the D7 audit: one verdict core, two thin renderers

## What

`services/bar_reconciliation_audit.py` is the top hotspot in the code health report (`tools/code_health.py`, 2026-11-29, 90-day window). Its score is 603: 75 commits, 28 of them worded fix, repair or correct, on 3,113 lines with 48 SQL constants and 17 classes. Three functions run past 80 lines: `_verdict_report_1d` (174), `_verdict_report_intraday` (133) and `judge_name_intraday` (115). The two verdict reports are parallel copies, one per timeframe, so each fix has to be made twice.

## Scope

1. One pure verdict core per name, as functions over arrays with state at the edges. The 1d and intraday reports become thin renderers over that core.
2. SQL constants grouped by check. No check, threshold or fact shape changes.
3. Edit only in a detached worktree off `origin/main`. The file runs from the 06:00Z D7 timer, so it lands between runs. Todo 650 P2-3 adds D7's universe read (`capture_universe`); whichever lands second rebases onto the other.

## Done when

1. Equivalence proof, not just tests. D7 is an integrity audit. Replay at least the last 5 stored D7 runs: for each, the old and the refactored code run in dry-run mode on the same inputs and produce identical `integrity_monitor` facts (`monitor_type` bar_integrity, every subject, metric, value and `passed`). Where a run's inputs are unchanged since it ran, those facts also equal the stored ones. The proof script and its output are committed with the landing.
2. No function in the file runs past 80 lines. The file is under 2,300 lines.
3. The unit suite exits 0, and an independent review converges.

## Prediction (checked at the monthly retro, 2026-12-27)

In `tools/code_health.py`, the file's 90-day churn and its fix-worded commits both fall, and no escaped defect cites the refactor.

Claimable: outside every pin closure. A code change leaves `rebuild_code_key` at 487f4ab434df, and no IC sweep, IC measure or corpus rerun module imports the file (checked 2026-11-29).

## Status 2026-12-01 (code landed e1cb4c7c1; replay in two halves)

The refactor is on main. Done-when item 1 (the equivalence proof) is half done:

- 1d half, proven 2026-12-01 (`scripts/ops/bars/ops_d7_refactor_equivalence.py --runs 5 --reports 1d`, flag landed 8ec36cd65; lead e6 accepted four runs by materiality). Windows 2026-11-27, 11-25, 11-24 and 11-23: each 19,877 facts and 7,652 reads, 0 old-versus-new differences, and an identical ordered read sequence. The fifth stored run, window 2026-11-21, is a same-day rerun (first row 2026-11-21 11:14Z; its run start gives window 11-20), so the replay's pin check refused it and the process stopped after 2 h 36 min, with the JSON unwritten. The four summaries are in `logs/d7_refactor_equivalence_1d_2026-11-30.jsonl`. Caveat: the replay judges D7's 1,529 active names, not the 12,857 members `ops_member_verdicts_1d.py` judges; both run the same 1d core. Differences from the stored rows (report_age always; digest_fresh, lineage_missing, session_coverage, freshness_1d, proven_start_1d on the older runs) are changed inputs, not refactor findings.
- Intraday half and coverage_cache: not run. Read-only, about 8 to 15 h (estimated, none completed), and DB-heavy on `canonical_bar_lineage`, so it runs after the 698 battery, beside it (the battery reads no database), launched after the battery. Nothing counted reads intraday verdicts until a 5m run.

Open items, due before the full intraday replay:

1. DONE (2c1a38440, review fix 16e0cb7cf, on main; `wip/702-harness` holds the unrebased copies). Skip an unpinnable run (a rerun whose window the run start does not give) and record it as skipped, instead of raising `RuntimeError` from `_pinned`; read enough runs to still replay N. The first replay lost 2 h 36 min of evidence to this at its last run.
2. DONE (2c1a38440). Write the JSON after each run, not only at the end, so a late failure keeps every finished run.
3. Todo 721: the host gate's heavy-job list must name the replay before it runs beside the battery. DONE (`ops_d7_refactor_equivalence` is in `scripts/ops/heavy_jobs.txt`).

Items 1 and 2 are done on main (an unpinnable run is skipped and listed; the JSON is rewritten after every run).

## Launcher (2026-12-03, indicagent-68 for lead e2)

`scripts/ops/d7_replay_launch.sh <run|resume> <worktree> <label>` launches the replay under the host gate (guarded-run runbook; tests `tests/unit/test_d7_replay_launch.py`). The replay script gains `--resume` (keeps the finished runs of the `--out` JSON, takes the remaining windows from the stored runs at or before the newest replayed one, so a nightly D7 in between does not shift the set) and `--report` as an alias of `--out`, which the launcher's exit record reads. The launcher refuses while a counted corpus run is between its pin gate and its ic_measure (the heavy slot is the sweep's) unless the run is named abandoned. It edits no module a live run imports. The replay itself starts only when the lead frees the slot; the lead's runbook is `logs/lead/prep-702-replay.md`.

## Slot rules (lead e2, 2026-12-03; claim moved to indicagent-61)

- The intraday and coverage_cache replay (`--reports all`) needs no code. It takes the first free window of 15 h or more after the 698 battery and the 1d IC measure, which in practice means after the intraday stage. It never runs beside the battery or any other heavy job: one heavy job at a time, because of DIMM and Postgres contention, and it is an audit, not on the path to a counted test. A clean worktree is kept at `/home/bg/dev/indicagent-wt-702` for it.
- `wip/702-worktree-judge-fold` (d9089ed79) folds the d7 launcher's worktree judge into `scripts/ops/guarded_run_common.sh`. Every launcher an armed chain calls sources that file from the main checkout at call time, so it lands only in a window with no chain armed or running; the lead names that window.
- The runner gains `--abandon <run_id> --reason <text>` (retro 2026-12-03 (d), lead e2): it records a run as abandoned through the runner, the only writer of `corpus_run`, so the launchers' "unless the run is named abandoned" check reads a recorded state instead of an operator ack (an abandoned run stays `started` today), and `--release` can follow from it. `services/corpus_rerun.py` is imported by every armed chain and pinned run, so it lands in the same first quiet window as the judge fold above, never while a chain is armed.

## Parallel intraday loop: landing steps (fa616a for lead 476c92, 2026-12-11)

Why: the audit takes 5h50 (incremental) to 7h50 (full sweep) wall and gates every pilot resume; the serial per-name intraday loop is about 85% of it (plan: `logs/lead/audit-runtime-plan-1211.md`). Build: branch `wip/audit-parallel-1211`, N process workers read from an APR key, N=1 is the existing serial path, DB writes stay in main. The key is `infra.bar_integrity.intraday_workers` (int, default 1 at landing, range 1 to 4); the build adds `timings["load"]` so the next run measures the load share.

Land only in this order, one step per line, each with its exit code read:

1. Precondition: `systemctl is-active indicagent-bar-reconciliation-audit.service` is `inactive`, `pgrep -f services/bar_reconciliation_audit.py` is empty, no armed chain or waiter calls the audit (`pgrep -af 'chain|pilot'`), and the 06:00Z timer is more than 8 h away (`systemctl list-timers indicagent-bar-reconciliation-audit.timer`). Never land while the unit is firing or queued behind a nightly (its `After=` units); a Persistent catch-up counts as firing.
2. Equality proof first, on the branch head in a detached worktree: (a) the 50-name sample (10 failing, 10 `listing_end`, 10 with splits, 20 seeded random), full-sweep and incremental scopes, old head vs branch head at N=1 and N=4, dry run (no `_write_verdicts`); (b) one full-universe dry run old vs N=4 in a free heavy slot. Pass means: ordered fact lists identical (subject, check, metric, threshold, passed), `failing_by_check` and `passing_by_check` dicts identical, `recompute_failing` identical, N=1 and N=4 bit-identical on repeat; read the script's exit code and its summary line, never a tail. Record wall times. Any difference stops the landing.
3. Independent review (opus) of the diff, because a defect could move the pin gate; iterate to nothing material. Unit suite exit 0 (`-n 4` while a heavy job runs), `tools/check_glossary.py`, ruff, black, `tools/lint_env_check.sh` on the head.
4. Apply the APR migration live (next free number at the landing; the template is `production/migrations/450_bar_integrity_intraday_apr.sql`: `config_schema`, `config_state` and `config_history` rows in one transaction, `changed_by` `migration_<n>`, default 1) with `psql -f`, and commit the same file in the same breath. Verify with `SELECT config_value FROM config_state WHERE config_key = 'infra.bar_integrity.intraday_workers'` returning 1.
5. Land the code on main (rebase after `git fetch`, `git push origin HEAD:main` as its own step, CI read with `tools/ci_status.py --wait`). With the key at 1 the unit behaves as before, so the landing alone changes no verdict.
6. Raise the key to 4 through `ConfigService.set` (reason recorded in `config_history`) only between runs. The next unit run is the first parallel run: read its `report_intraday` timings (including `load`) and its exit status, and compare the failing-by-check dicts with the previous night's N=1 run. Expected wall about 2h (estimate); if the wall is not under 60% of the previous run, find out why before the next change.
7. Rollback: set `infra.bar_integrity.intraday_workers` back to 1 (APR write, no deploy, effective at the next run); no migration revert needed. If a run is still firing, wait for it; never edit the file or the key's effect mid-run. A code revert is a normal revert commit landed under steps 1 and 5.

Gates that stop a step: a verdict difference in step 2 (stop, no landing); the audit unit active or queued (wait); a pin gate or `ops_member_verdicts_1d` output moving after the first parallel run (set N=1, then investigate before anything else).

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-29, P2, claimable (lead ruling, from the todo 686 hotspot report). The top hotspot `services/bar_reconciliation_audit.py`: 75 commits in 90 days, 28 worded fix. One verdict core with two thin renderers. Done when an equivalence proof replays at least the last 5 stored D7 runs with identical facts. Prediction checked at the monthly retro on 2026-12-27.
