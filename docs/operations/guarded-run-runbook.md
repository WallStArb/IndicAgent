# Guarded heavy runs: block 2 rerun, family 10 counted runs, corpus pilot (scope 1d)

Scripts in `scripts/ops/`: `guarded_run_common.sh` (host gate, DIMM watchdog, RSS log: `rss_mb` goes into `logs/family10_dimm_temp.log` every 20 s), `family10_block2_rerun.sh`, `family10_launch.sh`, `corpus_pilot.sh`. Each passes `bash -n`. Output, worktrees and the operator file `memtester_clean` live under `logs/guarded_run/` (override with `GUARDED_RUN_DIR`). Why they exist: the 2026-11-23 DIMM overheating (117 C) corrupted memory and killed the family 10 counted runs (`.planning/STATE.md`, ledger 2026-11-24b).

## Order (lead ruling 2026-11-24)
1. Block 2 rerun to `block2 compare: IDENTICAL [] commit=<sha>` in `logs/family10_run_status.txt` (the sha is `BLOCK2_COMMIT`).
2. This pilot (65 names, 4 workers, DIMM watchdog), done before the 04:40Z Alpaca nightly (23:40 EST).
3. Four family 10 counted runs. 4. If the pilot passed, `stage_1d` after the counted runs, on the same pin, `--through feature_complete` and no further until todos 670 and 671 exist (ledger 2026-11-24f).

## Facts checked
- `sudo -n true` exits 0 on this host, so `--quiesce` (`sudo -n systemctl disable|stop`) and `--release` work.
- The six blocking timers (APR `infra.corpus_rerun.blocking_timers`) are all enabled now: alpaca-nightly
  (next 23:42 EST that day), bar-derivation-daily (00:20 EST), bar-derivation-grid (00:45), bar-reconciliation-audit
  (01:00), dividend-event-writer-yahoo (01:30), regime-coverage-auditor (01:00). Nothing fires before 23:42 EST,
  so a pilot started in the morning needs no quiesce for timing, but the pin gate refuses an enabled timer, so
  it is still quiesced and released.
- `--quiesce` records the enabled and active set in `logs/corpus_rerun_quiesce.json`, refuses while a corpus
  rerun, ic_measure or rebuild process is live, keeps the first record on a repeat; `--release` restores
  exactly that set. Once the run's pin gate has completed, the launcher keeps the timers quiesced on every pilot exit, clean or not (a watchdog abort is 143), and logs `timers held by run <id> (pilot exit=<rc>)` (todo 718): the pin gate opens the hold `hold_continuity_gate` judges, and a release would lapse it, so the sweep and the IC measure would refuse the run. The hold ends at the run's IC measure (its clean exit releases) or at `--release` when the run is abandoned. A pilot that stops at the data or pin gate opened no hold window, so the launcher releases a hold it took itself; an unreadable pin-gate status holds. A TERM to the launcher itself exits from `run_guarded`'s trap (143) without that line; the timers stay held.
- `infra.feature_factory.workers` is 12 (version 1, no `config_history` rows). It is a throughput key: not in
  `rebuild_apr_keys()`, so it is not pinned and may be set before or after `--new-run`; the pilot reads it
  live (`corpus_rerun.py:1404`). `ConfigService.set(key, value, changed_by, expected_version, reason)` validates
  against `config_schema` and writes `config_history`.
- Disk: write path is `/` with 1,467 GB free of 1,875 GB (19 percent used); `max_disk_fraction` 0.70,
  `disk_reserve_bytes` 50 GB, `bytes_per_row_uncompressed` 1379 (the pilot replaces it with the measured figure).
- `--new-run --plan-only --data-gate-scope 1d` printed nothing in 3 minutes (31 s CPU, DB-bound while block 2
  runs) and was killed; it is the first step of `--new-run` anyway, so do not rerun it alone while a heavy job is
  live. The 1d-first data gate took about 2 minutes on an idle host (run a4f6ad40).
- `rebuild_code_key()` on main today: `09708ae249f2`. The pin uses `--commit <sha>`: use an explicit SHA of main
  after the last closure edit; a docs-only commit does not move the key (checked: 79f6ec662, fc0df3189, cf7fa4a67,
  ea0dcba05 left it unchanged).

## Pre-flight (the launcher enforces the items marked *)
1. `block2 compare: IDENTICAL` (or a hand-written `ACCEPTED`) for `commit=<BLOCK2_COMMIT>` in the status file *: the last comparison line carrying that commit decides, a line without the pin or for another commit never counts, and a later DIFFERENT withdraws an earlier pass (a new rerun that differs needs its own ruling).
2. `memtester_clean` present *; no memtester, no other heavy job *; `/proc/sys/kernel/tainted` is 0 *; no
   segfault, Bad page, Bad swap or GPF in this boot's kernel log *; both DIMM sensors at 60 C or less *; 40 GB
   available *.
3. `infra.feature_factory.workers` = 4 *, and `alpha.ic.feature_block_columns` = 16 *: the run pins the IC block width at `--new-run` and `ic_measure_launch.sh` refuses any other, so it is set before the pilot (todo 471), never after; the pilot launcher reads both back and refuses otherwise. The lead sets it, with a reason:
   `ConfigService(dsn).set("infra.feature_factory.workers", 4, changed_by="indicagent-ee",
   reason="DIMM thermal budget: 4 workers until a measured run holds both DIMMs under 85 C (2026-11-23 fault)")`
   (a one-line async script; the write is reversible by setting 12 and is recorded in `config_history`).
4. Clock: `host_gate` refuses a start between 01:00 and 05:00Z and while the service of a blocking timer runs (the service is read from systemd: the dividend timer starts a template instance of the dividend event writer, whose name does not follow from the timer's, so a 06:30Z start refuses while it runs; `NOW_H` injects the hour in tests) *. Every launcher then quiesces the blocking timers for the run: the pilot holds them for the run on every exit once its pin gate has completed (todo 718), and the IC measure holds them on failure (a resumed run needs the bars unchanged), the family 10 launcher and the block 2 rerun release them on any exit (`hold_timers`, an exit trap), because a counted run or a battery is not resumable. The pilot's own length is unknown
   (the last one took 10 minutes for 25 names).
5. Main checkout fast-forwards cleanly and `rebuild_code_key()` starts with the expected prefix *.
6. Thermal cap is on (`systemctl is-active indicagent-host-thermal-cap` = active).
7. Member 1d verdicts are fresh *, and taken after the nightly capture: `ops_capture_delivered.py` refuses ("wait for the nightly capture") while the last completed session's 1d bars are missing or under 90% of the session before it, because a verdict taken in that gap fails session_coverage for every name under 1,000 sessions and the data gate then refuses them (pilot 0e020c5a, 2026-11-25; todo 675). Freshness: the pin gate (`d2_landed`) refuses when the latest verdict of a member is older than `threshold.bar_integrity.report_max_age_hours` (30 h; `verdict_gate.load_report_max_age_hours`). The launcher counts the stale members (read-only SQL, `verdict_preflight` in `guarded_run_common.sh`) and prints the refresh command. The 06:00Z bar-reconciliation audit judges active names only; dead members' verdicts come from `scripts/ops/bars/ops_member_verdicts_1d.py --apply` (about 1.8 h measured 2026-11-25 (the judging checks sum to 47 min; the rest is the per-name reads; the report logs a progress line with an ETA about every 5% of names), one DB connection; `--symbols` does not narrow its whole-table lineage scan, so a one-name run still takes about 10 minutes), which has no timer: the owner of record is the operator of a pilot or stage launch, who runs the command the preflight prints (lead ruling 2026-11-24; a timer would join the quiesce set and the verdicts only matter right before a pin). Any pause of more than 30 h between the refresh and the pin gate repeats the refusal (pilot 7c5612f0, 2026-11-24: 11,350 of 12,857 members at 61.4 h).
8. Free disk comfortably above `disk_reserve_bytes` plus the plan's peak; the plan prints the table.

## Run
`setsid -f bash scripts/ops/corpus_pilot.sh <expected_rebuild_code_key_prefix> [commit_sha]` (the key prefix is `rebuild_code_key()` on the pinned commit). It: quiesces; `--new-run --data-gate-scope 1d`;
reads the run id; runs `--run-id <id> --through pilot` from the run's worktree (the corpus run walks only `--through feature_complete` until todos 670 and 671 exist: ic_measure cells count as attempts under E21, ledger 2026-11-24f) under `run_guarded` (watchdog:
STOP at 92 C, CONT at 80 C, TERM and ABORT at 100 C or 20 minutes paused); writes `rss_mb` of the whole process
group every 20 s; holds the timers for the run on every pilot exit once the run's pin gate has completed (todo 718), and releases them only on a failure before that (a failed quiesce or `--new-run`, no run id, no worktree, a data or pin gate refusal), and then only a hold it took itself: when `logs/corpus_rerun_quiesce.json` already exists before its own quiesce (a successor run inside an earlier run's held window), it never releases and logs "timers held: the hold predates this launch"; the IC measure's clean exit releases that hold (the timers are `Persistent`, so a release fires every missed run at once). Status lines go to
`logs/family10_run_status.txt`; the pilot's output to `logs/corpus_pilot_<run id>.out`; run log
`logs/corpus_rerun.log`.

Resume the same run (same pin): `setsid -f bash scripts/ops/corpus_pilot.sh --resume <run_id>`. It repeats the status-file, workers, host, nightly-window and verdict preflights, refuses unless the run's worktree HEAD equals the `code_commit` recorded in `corpus_run` (a read-only query), quiesces again (a gate refusal may have released the timers; a repeat keeps the first record), runs `--run-id <id> --through pilot` from the run's worktree under the watchdog, and then decides as a new run does (todo 718): a completed pin gate holds; a gate refusal releases only a hold this resume took, never a record that existed before it (an earlier run's window, or this run's own hold kept because its pin-gate status was unreadable). Output: `logs/corpus_pilot_<run id>_resume.out`.

## Ticker ends: record the listing end first
An active member whose ticker ends (a merger, a rename, a delisting) needs a `listing_end` row before its 6th missing session: the 1d verdict judges it to the last completed session until then, and `proven_start_1d` turns false once session coverage over the proven span falls under the floor (BKH, 2026-11-24: passed with 5 trailing sessions missing, 0.99914; failed with 6, 0.99897), which refuses the data gate. `listing_end` is written by a migration only (append-only; pattern in migrations 609 and 616; reasons acquired, merged, taken_private, delisted). Then re-judge the name with `ops_member_verdicts_1d.py --symbols <name> --apply`. Todo 673 plans the nightly guard.

## Read after it ends
- `corpus_run.measured`: `pilot_seconds_1d_unit`, `extrapolated_seconds.stage_1d`, `pilot_bytes_per_row_1d`,
  `compression_ratio_measured`, `pilot_db_load`, `pilot_hmm_written_share` (todo 661 disclosure), and
  `summary.gates` (G1-G3, G4-G5, G6-objects).
- Peak `rss_mb` and the peak DIMM temperature from `logs/family10_dimm_temp.log` (the measurement that decides
  workers 4 versus 8).
- Pilot timing is a pessimistic bound (disclosure, run eca9e854, 2026-11-26). The pilot measures the whole pilot across resumes:
  seconds are the stage calls alone (the sample's setup is outside), the divisor is units loaded, and a stage_1d projection runs over
  every planned 1d unit. Two biases remain, both upward: a failed unit's compute stays in the numerator, and each stage call ends
  with a fixed `compression_bound` replan of about 600 s (todo 682) spread over the units that call loaded. On eca9e854 the
  recorded figures were written by the older code on the run's pin and are invalid: `pilot_seconds_1d_chunk` 16.5 and
  `extrapolated_seconds.stage_1d` 8,477 s divided one resumed invocation's 9 loaded units' time by all 63 chunks (units_total 63,
  units_skipped 54, units_loaded 9); `pilot_bytes_per_row_1d` 1,174.99 and `pilot_stored_per_spool` 0.4423 read the resumed
  invocation alone and understate by 10.7 and 10.9 percent (run-level maxima: 1,315.27 and 0.4962). The measured steady rate was 8
  units per 6.5 minutes at 4 workers; with the two fixed tails and setups taken out the replay gives 46.3 s per unit and about 6.8 h
  for 515 units, against 9.6 h from the recorded method. `compression_ratio_measured` (1.2426, a scratch-hypertable copy of the
  pilot rows) and the gates are sound. The corpus_run row is not edited.

## Abort and rollback
- Any pilot exit once the run's pin gate has completed, a watchdog abort included: the launcher keeps the timers quiesced (`timers held by run <id>` in the status file). A data or pin gate refusal releases a hold the launch took and says so (`no completed pin gate ... fix the cause, then --resume`). The run's IC measure releases them on its clean exit; abandoning the run instead, `services.corpus_rerun --release`; confirm with
  `systemctl is-enabled indicagent-alpaca-nightly.timer` (expect enabled) and that `logs/corpus_rerun_quiesce.json`
  is gone.
- A killed pilot resumes with `--run-id <id> --through pilot` (completed units are skipped); follow the worker-kill
  procedure in `docs/reference/gotchas.md` first so no orphaned worker holds a connection.
- A pilot failure that needs a rebuild-module edit: fix, new pin and run id (the old run does not resume), repilot
  before the counted runs (lead ruling).
- Workers back to 12 (`ConfigService.set(..., 12, reason=...)`) only after the owner confirms the cooling fix.
- `systemctl disable --now indicagent-host-thermal-cap` is not part of this rollback.

## Block 2 rerun and the four family 10 counted runs
- `setsid -f bash scripts/ops/family10_block2_rerun.sh`: the verification rerun of battery block 2 (seed base 12,000,000, commit 48a65742d, 1,000 simulations per cell, `--battery src.intelligence.research.null_battery_volume_shock`); seeds are by position, so the worker count does not change a result. It compares every field except `seconds` with `logs/e17_family10_s12m/block2.json` and writes `block2 compare: IDENTICAL` or `DIFFERENT [fields]` plus `commit=<sha>` (the pin) to `logs/family10_run_status.txt` through `scripts/ops/block2_compare.py`. A ruling to accept a difference is appended by hand in the same form, after the last DIFFERENT: `<UTC stamp> block2 compare: ACCEPTED commit=<sha> (<ledger entry>)`. The battery code a counted run uses is held to the bound record by the runner's own `static_gate` (the battery key), not by this line. It charges nothing.
- `setsid -f bash scripts/ops/family10_launch.sh [spec ...]`: needs the IDENTICAL line, then the host gate, the commit-equality check against `c0832b091`, `repro_frozen`, then the primary spec and the core spec one at a time under the watchdog. A rerun with a spec argument resumes at core. The four dead attempts of 2026-11-24 are charged `failed` rows with no result, so they do not use up the spec hash (`ledger.py` RESULTLESS_FAILURE_SQL).
- Neither family 10 spec can be replayed after the fact (both declare `total_return`), so the host must be cool and clean before they start.

## First IC measure at the scope-1d pin (todo 471)
- `setsid -f bash scripts/ops/ic_measure_launch.sh <run_id> <expected_rebuild_code_key_prefix>` drives the corpus run's `ic_measure` step (`services.corpus_rerun --run-id <run_id> --through ic_measure`) under the DIMM watchdog, with output in `logs/guarded_run/ic_measure_<run_id>.out`. It is a new launcher that sources `guarded_run_common.sh` and uses its `apr_floor_kb` for the APR floor; the same landing replaces that file's `free -g` memory test with `mem_gate` (MemAvailable in kB against the floor, exact GiB in the message; the ic launcher's floor is its APR key, see below).
- Until todo 704 lands, launch with `PGOPTIONS='-c idle_session_timeout=0'` in the environment (for example `PGOPTIONS='-c idle_session_timeout=0' setsid -f bash scripts/ops/ic_measure_launch.sh ...`). `open_tf` holds its read connection idle while the panels build, which takes about 8.5 h on the 1d corpus, and the database's 60 min `idle_session_timeout` closes it. Dry run A was lost this way on 2026-11-29.
- Preflights (all refuse loudly, status file): the run's recorded scope is 1d (so only 1d is measured); `alpha.ic.feature_block_columns` reads 16 from APR (never a flag; the live value was 32 on 2026-11-25; the lead sets 16 through `ConfigService` with a recorded reason after the four family 10 runs and before `--new-run`, because the run pins it; no launcher or worker writes it); `pilot` and `feature_complete` are `completed` for the run and `ic_measure` is not; the run worktree HEAD equals its recorded `code_commit` and `rebuild_code_key()` starts with the expected prefix; no corpus run, `ic_measure`, sweep recorder or rebuild process is live, and then `host_gate` (with its heavy-job list, the MemAvailable floor from APR and the 01:00 to 05:00Z window), the block 2 line (IDENTICAL or ACCEPTED, ledger 2026-11-24g) and the hold continuity check. `PREFLIGHT_ONLY=1` runs only the database, worktree, floor, window, live-process, hold-continuity and user-scope checks (it says so in its last line; the block 2 line, DIMM, kernel and timer gates are not run) and refuses with the `no user scope` message on a host that cannot give the run its scope. Timers are quiesced before the run and released after exit 0; on any other exit they stay held and the log says how to resume.
- Hold continuity, not freshness (todo 713): the measure reads the bars the run's features were built from, so it is judged on the run's record and never on capture or verdict freshness, which a hold spanning a session close cannot meet (the held nightly does not capture the session, and the 30 h verdict window lapses). `hold_continuity_gate` in `guarded_run_common.sh` refuses unless, since the `started_at` of the run's completed `pin_gate` step (which found the timers quiet before the first feature was computed): no timer the run pinned (`infra.corpus_rerun.blocking_timers` in its `apr_values`, which must still equal APR) or the service it triggers has an entry in the system journal (a release, a manual start or a firing each logs one; the journal must hold an entry from before the pin gate, or an empty read proves nothing); no `bar_derivation_batch` row started or finished and no `ohlcv_load` row other than a raw-only load was written (every canonical write logs one, a hand-run's alike; about 1 s of index-only read); and every blocking timer is disabled and inactive now. On a pass it writes `hold continuity ok` with the pin-gate time to the status file. A lapse cannot be repaired by re-quiescing: the bars may have moved under the features, so start a new run. The verdicts were judged by the pin gate when the run started; neither the measure nor the recorder reads them. Run be3a2921 and b226f775 refuse it (the 2026-11-28 23:05Z release); run 903dd334 passes.
- `corpus_pilot.sh --check [--resume <run_id>]` prints every refusal a launch would meet, read-only and all at once: the host gate (segfault, DIMM, MemAvailable, disk, window, timers), the two APR keys, verdict freshness, then the runner's own `services.corpus_rerun --check` (with `--resume`: the run's pin checks, the pinned APR keys that moved since `--new-run`, and the stored units that would block the stage's units; without it: the main checkout must be at origin/main with no uncommitted tracked edits, since the check plans batch keys from the checked-out code and the launch pulls first, then `--new-run --check`, the data gate, d2_landed, the span plan's disk budget and the same blockers; only completed units block, a started or failed row holds no rows). It changes no state (no status line, no timer change, no run row; the runner's own log gains its startup lines) and exits 1 on any refusal. `PREFLIGHT_ONLY=1` belongs to `ic_measure_launch.sh` only: set on `corpus_pilot.sh` it launches the real pilot (run 04db3930, 2026-11-26). `ic_measure_launch.sh` runs the checks that read the database and the worktree, prints to the terminal and exits; it touches no timer and writes no status line. `RSS_CHECK=1 RSS_SYMBOLS_FILE=<25 names>` instead runs `ic_measure --tf 1d --dry-run` on those names under the watchdog and logs the peak `rss_mb` at the live width, then stops; record it in todo 471.
- The launcher's MemAvailable floor is APR `infra.run_guarded.mem_floor_gib.ic_measure` (migration 623, seed 40, integer 8 to 512), read before the host gate like the stage's; set it through `ConfigService` from the measured `stage_1d` and IC peaks, never below the measured peak. The timers stay held on every failure path (a failed quiesce included; the status file says `timers held: run <id>` with the resume command) and are released only by a clean exit of the IC measure (lead ruling 2026-11-27: restated bars between `feature_complete` and the IC measure would split the IC inputs from the features).
- Ledger 2026-11-24f holds the corpus chain at `feature_complete` until the sweep-cell writer (todos 670, 671) exists; this launcher does not lift that, so do not start it before the lead records the first IC pass and its cell count.

## The one-heavy-job registry (todo 721)
`host_gate` refuses while a Python interpreter runs a command on `scripts/ops/heavy_jobs.txt` (one extended-regex fragment and its reason per line); `HEAVY_JOB_RE` in `guarded_run_common.sh` is built from that file, and `tests/unit/test_heavy_job_registry.py` fails when a job a launcher runs under `run_guarded` is missing from it or an entry matches no script. An unreadable or empty file makes every Python process count as heavy, so every launch refuses. Add a new long job to the file in the commit that adds the job. The narrower regexes in `ic_measure_launch.sh` and `family10_launch.sh` check only their own predecessors and stay as they are.

## Watchdog behaviour (fail closed, tested in `tests/unit/test_guarded_run_watchdog.py`)
- A poll that cannot read both DIMM sensors as numbers stops the group (`watchdog STOP: DIMM sensors unreadable`); three such polls in a row kill it (`ABORT ... DIMM sensors unreadable for 3 polls`, rc 143). A valid reading of 80 C or less resumes a stopped group; a pause over 20 minutes kills it.
- A kill is TERM, then KILL after 30 s if the group still has a live member, then a check that the group is empty (`watchdog escalated to KILL`, `ABORT ... still has live members after KILL`).
- `host_gate` also refuses while a corpus run, the feature rebuild, the sweep recorder or the member verdict refresh is live.

## Run-exit line (todo 704, tested in `tests/unit/test_guarded_run_exits.py`)
Every `run_guarded` job appends one JSON line to `logs/harness/run_exits.jsonl` under the primary checkout (found through `git rev-parse --git-common-dir`; `GUARDED_RUN_EXITS` overrides it). `end` is `exited`, `watchdog_kill`, `signalled` (a launcher TERM, INT or HUP) or `pgid_unreadable`; a SIGKILL or OOM kill of the launcher itself leaves no line. The line holds the stage, workload, run id, host, the job's exit code (`job_exit_code`) and the code `run_guarded` returns (`exit_code`; a launcher may map it further), start and end UTC, the output file, and the declared report: the job's last `--report <path>` or `--report=<path>` argument, resolved against the job's working directory, with `report_exists` and `report_ok` (a non-empty file written since the job started). A job without `--report` records null and is never judged on it (the IC measure today). Dry run A died at 09:45Z on 2026-11-29 and nobody saw it for 4.5 h; `tail logs/harness/run_exits.jsonl` now shows how every recent run ended. A job that exits 0 without a fresh, non-empty declared report is logged as `ERROR stage ... exited 0 but its declared report ... is missing, empty or older than the job` and `run_guarded` returns 73; this is the only exit code the watcher changes. The watcher adds no preflight and needs no python, jq or git: a line it cannot write is logged as `WARN run-exit line not written` and the job's code stands. Strings are recorded byte by byte: a byte at or above 0x7f becomes `\u00XX`, so a non-ASCII path reads back as its Latin-1 view and never matches the real path as text. `--check` and `PREFLIGHT_ONLY=1` start no job and write no line.

## Memory peak of each run (todo 681)
- Each guarded launcher re-executes itself in a transient systemd user scope (`systemd-run --user --scope -p MemoryAccounting=yes`), so the cgroup holds every process of the run, pool workers and orphans included. `run_guarded` reads the scope's `memory.peak`, `memory.swap.peak`, `oom_kill` and leftover processes after each job, on a normal exit, a watchdog kill and a launcher TERM, INT or HUP, and writes one status line (`run_resource workload=... stage=... memory_peak_gib=... oom_kill=... leftover_processes=... max_c=...`) plus `/var/lib/node-exporter-textfile/run_resource_<workload>_<stage>.prom` for node_exporter.
- Dependencies: a running systemd user manager. `loginctl show-user bg -p Linger` must read `Linger=yes` (enabled 2026-11-27), because with `Linger=no` the manager stops when the last session closes and takes the run's scope with it. The textfile directory must be writable by the launcher user.
- `corpus_pilot.sh --check`, `corpus_stage_launch.sh --check` and the `PREFLIGHT_ONLY=1` forms of `ic_measure_launch.sh` and `family10_launch.sh` (all through `scope_gate` in `guarded_run_common.sh`) also probe a throwaway user scope (`run_resource_scope_check`: the scope starts, `memory.peak`, `memory.events` and `cgroup.procs` are readable, the textfile directory is writable) and reports a failure as `REFUSED: no user scope with memory accounting ...`; fix the named cause (user manager, linger, directory permissions). The `run_id` label is the launcher's validated run uuid, or its start stamp when it has none, never the ambient `RUN`.
- Refusals are loud and happen before the job starts: no user manager answering, no `memory.peak` in the new scope, or an unwritable textfile directory exits 3 with the reason in the status file. A report that fails after the job is logged as `WARN run_resource_emit failed` and never changes the job's exit code.
- Reading it: the peak includes page cache, so it is an upper bound on resident need. `memory_peak_bytes` is the scope's running maximum, so a launcher with several jobs (`family10_launch.sh`) reports an exact first stage and an upper bound for later ones; the one-job launchers (`corpus_pilot.sh`, `ic_measure_launch.sh`, `family10_block2_rerun.sh`) are exact. `oom_kill` counts the kernel OOM killer only. Exit code 143 is a TERM (the watchdog, including its KILL escalation, the launcher's own signal trap, or an operator); 137 with `oom_kill=0` is a SIGKILL from elsewhere (systemd-oomd, `cgroup.kill`). A nonzero `leftover_processes` is an orphaned worker.
- The host memory budget built from these peaks is in `docs/operations/operations-infrastructure.md` (Host memory budget); the cells for a heavy job and an I/O transfer fill in as the first real runs report.

## One-time live smoke of `hold_timers` (first quiet window after the pilot)
`hold_timers` and the service lookup behind `timers_gate` were tested against fakes only. Run this once, between 12:00 and 22:00Z, with no pilot, IC measure, rebuild or counted run live (about 10 seconds; the six timers are off for that long, none of them is due in this window).

Before: every blocking timer enabled and active, the dividend timer mapping to its template instance, and no record file.
```bash
cd /home/bg/dev/indicagent
for u in $(PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -tAc "select json_array_elements_text(config_value::json) from config_state where config_key='infra.corpus_rerun.blocking_timers'"); do echo "$u $(systemctl is-enabled $u) $(systemctl is-active $u) -> $(systemctl show -p Triggers --value $u)"; done
ls logs/corpus_rerun_quiesce.json
```
Expected: six lines `<timer> enabled active -> <service>`, and `ls` reports no such file.

The smoke (status lines go to the terminal):
```bash
NOW_H=12 bash -c 'source scripts/ops/guarded_run_common.sh; STATUS=/dev/stdout; window_gate; timers_gate; hold_timers; echo "-- while held:"; for u in $(blocking_timer_units); do echo "$u $(systemctl is-enabled $u) $(systemctl is-active $u)"; done; ls logs/corpus_rerun_quiesce.json; exit 0'
```
Expected, in order: `quiesce`; `quiesced 6 timers; the prior set is in <repo>/logs/corpus_rerun_quiesce.json`; `-- while held:`; six lines `<timer> disabled inactive`; the record file path; then the exit trap prints `timers released (exit trap)` and `released: [...]` naming all six timers. Drop `NOW_H=12` if the real hour is already inside 05:00 to 24:00Z.

After: repeat the Before loop. Expected: six `enabled active` lines, and `ls logs/corpus_rerun_quiesce.json` reports no such file.

Failure branch (optional): repeat the smoke with `fail smoke-failure` in place of `exit 0`. Expected: the same release lines, `ABORT smoke-failure` in the output and exit code 3.

If a timer is left disabled: `.venv/bin/python -m services.corpus_rerun --release`; as a last resort `sudo systemctl enable --now <timer>` for each of the six. The smoke appends its status lines to the terminal only; nothing else is touched. Record the result in this section's commit message or the status file.

## Corpus stage launcher (stage_1d and feature_complete)

`setsid -f bash scripts/ops/corpus_stage_launch.sh <run_id> <expected_rebuild_code_key_prefix>` walks the run's
`stage_1d` and `feature_complete` steps (`services.corpus_rerun --run-id <run_id> --through feature_complete`) under the DIMM
watchdog in one user scope with the `run_resource` gauges (workload `corpus_stage_launch`, stage `stage_1d`); output in
`logs/corpus_stage_<run_id>.out`. `bash scripts/ops/corpus_stage_launch.sh --check <run_id> <prefix>` lists every refusal a
launch would meet, read-only: the run-side gates, the two APR keys, the quiesced timers, the host gate, verdict freshness, the user-scope and report-directory probe and
`services.corpus_rerun --run-id <run_id> --check --step stage_1d` (the first step only; a refusal specific to `feature_complete` shows at launch).

- Refuses unless: the run's scope is 1d, the pilot step is completed, `feature_complete` is not, the run worktree HEAD equals
  `corpus_run.code_commit`, the worktree's `rebuild_code_key()` starts with the given prefix, block 2 compared IDENTICAL,
  `infra.feature_factory.workers` is 4, `alpha.ic.feature_block_columns` is 16, every blocking timer is disabled and
  inactive (masked is refused: the host gate wants a loaded unit) (run `python -m services.corpus_rerun --quiesce` first; the launcher never quiesces, so the bars stay unchanged
  under the run), and the host gate and verdict freshness pass (the 01:00 to 05:00Z window applies).
- The MemAvailable floor is APR `infra.run_guarded.mem_floor_gib.stage_1d` (migration 622, seed 40), read before the host gate. The shared 40 GiB floor was sized for 16-worker batteries; the idle host reads
  38.6 to 40.7 GiB because Postgres holds 15 GiB of shared memory, and the pilot at 4 workers peaked at 1.90 GiB in its cgroup.
  Change it through `ConfigService` with a `changed_by` and `reason`.
- The timers stay held on every exit (lead ruling 2026-11-27). On exit 0 the status file says "stage_1d complete, timers held for
  ic_measure, release after it": `ic_measure_launch.sh` reads the same rows, re-quiesces (the first record is kept) and releases on
  its own clean exit, so no bar is restated between `feature_complete` and the IC measure. The nightly then backfills two or three
  days of Alpaca bars. On any other exit the launcher logs the resume command (the same command; the runner resumes the run);
  abandon a run with `python -m services.corpus_rerun --release`. A watchdog abort is 143.

## IC sweep launcher (todo 690)

`setsid -f bash scripts/ops/ic_sweep_launch.sh <mode> <sweep_worktree> <run_id|-> [job args]`, from the main checkout, runs one heavy step of the first counted 1d sweep (todo 671's checklist) under the host gate and the DIMM watchdog in one user scope (workload `ic_sweep_launch`, stage `ic_sweep_dry_run`, `ic_sweep_record` or `ic_sweep_stepm_check`); output in `logs/guarded_run/ic_sweep_<mode>_<run id or stamp>.out` (the mode as typed, `dry-run` and so on), peak `rss_mb` in the status file. Modes: `dry-run` (`services.ic_sweep_recorder --tf 1d --dry-run`), `record` (`services.ic_sweep_recorder --tf 1d` with `--horizons` and `--declared-n-looks`) and `stepm-check` (`scripts/research/stepm_sweep_scale_check.py`, run id `-`). `--check` before the mode lists every refusal and runs nothing.

- Until todo 704 lands, launch with `PGOPTIONS='-c idle_session_timeout=0'` in the environment (for example `PGOPTIONS='-c idle_session_timeout=0' setsid -f bash scripts/ops/ic_sweep_launch.sh dry-run ...`). `open_tf` holds its read connection idle while the panels build, which takes about 8.5 h on the 1d corpus, and the database's 60 min `idle_session_timeout` closes it. Dry run A was lost this way on 2026-11-29.
- The job runs in `<sweep_worktree>`: a detached worktree, never a corpus run worktree, with clean tracked files and a HEAD that is an ancestor of origin/main (the commit the records cite).
- `dry-run` and `record` read the stored features and the bars, so they run inside the window the corpus stage holds, after `feature_complete` and before the IC measure (lead ruling 2026-11-28). They refuse unless the run's scope is 1d, `feature_complete` is completed, `ic_measure` is not, and the hold has been unbroken since the run's pin gate with every blocking timer disabled and inactive now (`hold_continuity_gate`, as for the IC measure; no capture or verdict freshness check); the launcher never quiesces or releases (only `ic_measure_launch.sh` releases). `stepm-check` reads no bars and needs no hold.
- The MemAvailable floor is per mode (todo 719). `dry-run` and `record` read APR `infra.run_guarded.mem_floor_gib.ic_sweep_recorder` (migration 639, 34, the IC measure floor: they build its 1d panels); set it from the recorder's own peak in the launcher's `peak_rss_mb` once a full dry run completes, never below it (a 25-name projection ran about 2x under the real IC measure peak, todo 471). `stepm-check` and `battery` read `infra.run_guarded.mem_floor_gib.ic_sweep` (migration 626); set it from their measured `peak_rss_mb`. Both through `ConfigService` with a reason. The `stepm_sweep_scale_check` process counts as a heavy job for every launcher's one-heavy-job gate.
- Two dry-run reports compare with `cmp`: each block's spec hash and a SHA-256 of its cell series are in the report, so any changed IC value, session, cell or spec input compares different.
