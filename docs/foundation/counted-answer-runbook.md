# Counted-answer runbook: pilot to select_books

**Status:** current. Written 2026-12-12 against `scripts/ops/ic_sweep_launch.sh`, `scripts/ops/ic_measure_launch.sh`, `services/ic_sweep_recorder.py`, `tools/sweep_nlooks.py`, `scripts/research/stepm_null_battery.py` and `scripts/research/select_books.py`.
**See also:** `docs/foundation/look-counting.md` (what a look is and how the count is derived), `docs/plans/2026-09-26-unified-research-to-production-design.md` section 7 (the counting rules), `docs/plans/methodology-change-ledger.md` (the rules and the dated declarations), `docs/operations/guarded-run-runbook.md` (each launcher on its own), `docs/operations/corpus-rerun-runbook.md` (the run steps).

The counted answer for a timeframe is one `select_books --battery <record>` read over the vintage's counted attempts. This runbook gives the order that produces it, from a completed pilot to that read. A wrong order either miscounts looks or lapses the timer hold, and a lapsed hold needs a new run.

Values (run ids, counts, dates) are kept in `.planning/STATE.md` and the ledger. This doc names APR keys, launcher modes and function names. Ids and numbers below are marked as examples.

## Flow

```mermaid
sequenceDiagram
    autonumber
    participant L as Lead
    participant R as corpus_rerun and launchers
    participant G as Ledger on origin/main
    participant S as ic_sweep_recorder
    participant DB as research_run
    participant B as StepM null battery
    participant P as select_books
    L->>R: corpus_pilot.sh (pilot, pin_gate completes, timers held)
    L->>R: corpus_stage_launch.sh (through feature_complete)
    L->>L: tools/sweep_nlooks.py --exclude-recorded (read only)
    L->>G: entry declares "TF n_looks = N", pushed
    L->>S: ic_sweep_launch.sh record --features ... --declared-n-looks
    S->>S: refuses unless declared equals the batch
    S->>DB: record_sweep_block, one transaction per block
    opt an accepted battery record exists
        L->>P: select_books.py --battery record
    end
    L->>R: ic_measure_launch.sh (releases the timers on its clean exit)
    L->>B: ic_sweep_launch.sh battery (the attested block mean)
    B-->>L: record JSON, complete
    L->>P: select_books.py --battery record
    P->>DB: reads every counted attempt, writes nothing
    P-->>L: selection_set or a refusal
```

The hold opens when the run's `pin_gate` step completes and closes when the IC measure exits clean. Steps 1 to 4 below run inside it, because the recorder and the IC measure both read the bars and the features the run built. The battery and `select_books` read neither: a new battery runs after the release, and `select_books` runs as soon as the record is done and an accepted battery record exists, inside the hold or after it. The record comes before the IC measure (todo 774): it needs only `feature_complete` and the hold, and IC values inform no part of it (ledger 2026-12-04b item 2). The IC measure stays in the run, since `--close` needs it and `d19_bound` and `canary` read it.

Steps 3 and 4 are one tracked launcher, run right after step 1 once the ledger entry of step 2 is on origin/main:
`setsid -f bash scripts/ops/record_then_measure_launch.sh <run_id> <key_prefix> <sweep_worktree> [--tf <tf>] --ledger-entry <id> [--select <battery_worktree> <record.json> --last-sessions <h=date,...>] --declared-n-looks <INC> [--features <a,b,...>] --report <path.json>` (`--check` first, read only). It refuses unless entry `<id>` on origin/main declares `TF n_looks = N` with N equal to the vintage's recorded rows of the timeframe (this run's own at the sweep head apart) plus `<INC>`. It runs the record, and only on exit 0 (and N rows present) goes on. When an accepted battery record already exists, give it with `--select` and `--last-sessions` (step 6): the launcher refuses before the record unless that worktree's `select_books.py` takes `--last-sessions`, runs step 6 right after the record, requires the last stored session to be before `alpha.validation.oos_start` (the count is `select_books`' own check), then measures (a rerun repeats that verdict and does not read again), so the answer does not wait for the IC measure; a refused selection is logged, the measure still runs, and the exit code is 5. Without a record, leave `--select` out: the IC measure follows the record, then steps 5 and 6. A failed record leaves the timers held; a failed measure reruns with the same command, which does not measure a done record again. On a run that takes several records (intraday on scope `all`), run all but the last by hand (step 3) and give the last to this launcher.

## Preconditions of the whole flow

- Host `ubuntu1`, a clean origin/main checkout for the launchers (they run from the main checkout) and detached worktrees for the jobs.
- One heavy job at a time. Launchers refuse while the heavy slot is busy (`host_gate`, `heavy_job_live`).
- No raw load or bar derivation between the run's pin gate and the end of the record. `hold_continuity_gate` judges this from the run's own record (see failure modes).
- The pilot's launcher exited 0 and the run holds a completed `pilot` step and a completed `pin_gate` step.

## Before a book battery or pin: the rehearsal

Nothing is certified until a rehearsal with no real results passes on that code. Data rules fixed beforehand apply without asking. A fix that loosens a rule after a number was seen still comes to the owner. (Ledger 2026-12-24e.)

- This applies to a book test (`runner.run_book`). The sweep record in steps 1 to 6 has no rehearsal tool.
- `scripts/research/rehearse_book.py` runs the real book path on live inputs, read only, with seeded noise in place of both residual return arrays, and writes only to a scratch database it creates. It is a heavy job. `--through` stops after an earlier step, which is not a pass.
- The record is `research/rehearsals/<book>_<key>.json`. Only `passed: true` counts, and only for the code whose closure key it carries: a change to that code needs a new rehearsal.
- The narrow step's E17 static-size check reads real raw returns; the record keeps only whether it is within or exceeds the gate, never a number.
- For 442, the completed E17 certificate stands, but a rehearsal must pass at its final head before Part C launches.
- It does not cover the E17 static-size verdict at full width; the record says so under `not_rehearsed`.
- No launcher checks the record yet (design part 4, `docs/plans/2026-12-24-rehearse-before-certify-design.md`), so the lead reads it before a battery starts.

## 1. Stage through feature_complete

- Command shape: `bash scripts/ops/corpus_stage_launch.sh --check <run_id> <key_prefix>` (read only), then `bash scripts/ops/corpus_stage_launch.sh <run_id> <key_prefix>`. A stopped stage resumes with the same command.
- Preconditions: pilot completed at the run's `code_commit`, blocking timers quiesced (`timers_quiesced_gate`), APR `infra.feature_factory.workers` at the value the launcher gates on (`apr_value_gate`), `infra.run_guarded.mem_floor_gib.stage_1d` readable, member 1d verdicts inside the window the stage verdict deadline judges (`stage_verdict_deadline_judge`, APR `threshold.bar_integrity.report_max_age_hours`).
- Writes: `feature_vectors` rows through the rebuild, and `corpus_run_step` rows for `stage_1d` and `feature_complete`. It keeps the timers held on every exit.
- Failure modes: a stage verdict deadline refusal (`stage verdict deadline`) means the oldest member 1d verdict is past its window; the launcher states that a verdict refresh inside the hold would judge the uncaptured session missing, so the remedy is a new run (the scratch chain stops and does not retry it); a refusal from `hold_continuity_gate` means the hold lapsed (below).

## 2. Declare the look count in the ledger, before the record

This step has no launcher. The lead does it by hand, and it must be on origin/main before step 3 starts.

1. Derive the increment, read only, from the worktree at the run's pin:
   `.venv/bin/python tools/sweep_nlooks.py --tf 1d --exclude-recorded --json`
   It prints `new_looks`, the `--features` list, and any `partial` columns. Without `--exclude-recorded` it prints the full-batch `n_looks` instead (see the choice in step 3).
2. Append a ledger entry whose body contains a line of the form `TF n_looks = N`, where N is the vintage total for the timeframe after the record: the previous total plus `new_looks` (for example `1d n_looks = 1960`, an example value). The recorder is given the increment, not N (step 3). The entry names the run, the commit, the column list and the horizons. Do not edit older entries.
3. Commit, fetch, rebase and push the entry to origin/main as its own publish step.
4. Only then place the inputs the record chain reads: the declared total, the column list, and a marker naming the run and the entry id. In the scratch chain these are `logs/lead/increment_nlooks.txt`, `logs/lead/increment_features.txt` and `logs/lead/increment_ledger_written.ok` with the content `run=<run_id> entry=<id>`.

Why before: the recorder reads the declared count and refuses on a mismatch (step 3), but nothing in the recorder reads the ledger. `record_then_measure_launch.sh` (`--ledger-entry`) fetches and refuses unless the entry on origin/main declares the total that the recorded rows plus `--declared-n-looks` give; on a hand run of the record the operator keeps the order. A reader can confirm the order from the file's git history against the record's log time. See `look-counting.md`, "Ledger before read".

## 3. The record

- Command shape: `bash scripts/ops/ic_sweep_launch.sh --check --tf 1d record <sweep_worktree> <run_id>` (read only, reports every refusal), then
  `PGOPTIONS='-c idle_session_timeout=0' bash scripts/ops/ic_sweep_launch.sh --tf 1d record <sweep_worktree> <run_id> [--features <a,b,...>] --declared-n-looks <INC> --report <path.json>`
  `<INC>` is the increment, the ledger total minus the base total already recorded (in the chain `INC=$((N_LOOKS - BASE_N))`); it is the batch of the cells to record plus those already recorded, not the ledger line's N.
  The launcher runs `services.ic_sweep_recorder --tf 1d` in the detached sweep worktree. Run it from the main checkout. A job argument that sets `--tf` or `--run-id` is refused (`recorder_args_judge`); the launcher owns the timeframe and passes its run id to a record.
- Full versus increment:
  - A full record measures every measurable column at every APR horizon in `alpha.ic_measure.horizons` for the tf, two directions each. `--declared-n-looks` is then the full batch, which the launcher cross-checks against `tools/sweep_nlooks.py` at the worktree head (`sweep_nlooks_judge`) before any bar is read.
  - A `--features` record measures only the listed columns. `--declared-n-looks` is the batch of that subset, the increment, not the vintage total. The launcher's precheck judges it too (todo 775, `sweep_nlooks --exclude-recorded --features`): it refuses a wrong count, and a listed cell already recorded outside this record, before any bar is read. A row is this record's own only when this run wrote it at this head with this column list (`--resume-commit` and `--resume-run`); an earlier run's rows count as recorded. The launcher runs the sweep worktree's own tool, so the precheck cannot serve a run pinned before the commit that added `--resume-run`: that tool rejects the flag and the launcher refuses with no derived count.
  - Why a full record recounts: `block_spec` hashes `panels_key`, `features_key` and the sorted feature names into each block's spec. A record on a new run carries new keys, so its spec hashes differ from every earlier block, the spec-once guard does not fire, and every cell is recorded again as a new look. Use `--features` for any column set that is not wholly new.
- Preconditions (`sweep_preflight`): the run scope is `1d` or `all` for a 1d record (intraday only on `all`), `feature_complete` completed, the sweep worktree clean and an ancestor of origin/main and not a corpus run worktree, the worktree's `rebuild_code_key` equal to the run's recorded `code_key` (`sweep_key_judge`), `infra.run_guarded.mem_floor_gib.ic_sweep_recorder` readable, `hold_continuity_gate` passing, `host_gate`. The recorder itself refuses a dirty tree, an unpublished HEAD, and a HEAD that moved during the measurement.
- Writes: one transaction per block (one horizon and one direction) through `PostgresLedger.record_sweep_block`: one `research_run` row per column (kind `evidence`, mode `real`, the vintage from `alpha.research.vintage_id`) and its `research_run_series` row. Nothing else is written. `feature_ic_scores` is not touched.
- Resume: a block whose spec hash already has a real run is skipped and counted in the batch as "already recorded", so a rerun after a crash resumes block by block and declares the same batch. A rerun whose spec moved (`min_names`, `min_bar_fraction`, `--symbols`, `--start`, `--features`, the feature table) refuses before any write when a cell it would write was already recorded since the run was created, at any commit (todo 778). The refusal comes after the measurement. This refusal is not a licence to resume at a new head: for a `--features` record the launcher's precheck (todo 775) and `record_then_measure_launch.sh`'s ledger count still count a row as this record's own only at the same head.
- Failure modes:
  - Declared count mismatch: `declared n_looks D != the batch of B attempts (T to record, A already recorded; E21 rule 6 ...)` raised by `record_blocks` after the measurement and before the first write. Nothing is written. Amend the ledger entry (a new entry, pushed) and the declared inputs, then rerun. The launcher precheck catches this in seconds.
  - Spec already run: `LedgerRefusal "spec already run"` from `record_sweep_block` for a block that appeared between the plan and the write; the transaction writes nothing.
  - Hold lapse: `hold continuity` refusal at the launcher, or the recorder reading bars that moved (the launcher is the only guard).
  - Double look on a column: the recorder sees another spec only for cells recorded since its own run was created (todo 778), not for an earlier run's. The chain guards it by counting `vintage_1` evidence rows of the declared columns on `spec_path LIKE 'research/sweeps/1d_h%'` before a fresh record (must be 0) and requiring they all sit at the run's commit on a resume. Run the same read by hand if you do not use the chain.
  - A cell with no tested session is reported under `unmeasured` and records nothing, and adds no look. `sweep_nlooks` predicts the not-applicable and timestamp-only columns, not the data-dependent ones.
- After the record, check (the chain does): the vintage's counted attempts equal the declared total, the rows at the old code commit are unchanged, the rows at the new commit equal the increment, and the report's `batch_attempts` equals the increment.

## 4. IC measure, which releases the hold

- Command shape: `PREFLIGHT_ONLY=1 bash scripts/ops/ic_measure_launch.sh <run_id> <key_prefix>` (read only), then `bash scripts/ops/ic_measure_launch.sh <run_id> <key_prefix>`. The launcher of the flow above runs it after the record.
- Preconditions (`ic_preflight_judge`): run status `started`, scope `1d` or `all`, APR `alpha.ic.feature_block_columns` at its ruled width, `pilot` and `feature_complete` completed, `ic_measure` not yet completed, the worktree HEAD equal to the run's `code_commit`, the worktree's `rebuild_code_key` starting with the expected prefix, `infra.run_guarded.mem_floor_gib.ic_measure` readable, `hold_continuity_gate` passing, and a completed record of the run in the status file (`record_first_judge`, the sweep launcher's `ic_sweep record exit=0 run=<run_id>` line). `NO_RECORD=1` is for a run that takes no counted record. The gate sees one record, not every timeframe's.
- Writes: `feature_ic_scores` (through `services.corpus_rerun --through ic_measure`) and the `ic_measure` step. On a clean exit it releases the timers (`corpus_rerun --release`), so no record can run on this run afterwards. `KEEP_HOLD` is retired and refuses.
- Failure modes: a non-zero exit leaves the timers held and logs the resume command; resume with the same command. A failure never releases. If the release itself fails after a clean measure (exit 4), release by hand: `cd <repo> && .venv/bin/python -m services.corpus_rerun --release`.
- The per-cell values in `feature_ic_scores` inform no declaration and no column choice (ledger 2026-12-04b item 2 and 2026-12-12a item 8). The column list for the record comes from the registry rule and the recorded cells, never from an IC value.

## 5. StepM null battery at the attested block mean

- Command shape: `bash scripts/ops/ic_sweep_launch.sh --check battery <worktree> - <record.json>`, then `bash scripts/ops/ic_sweep_launch.sh battery <worktree> - <record.json> --sims 1000 --reps 500 --fwer 0.05 --studentize draw --seed-base 0`. The run id argument is `-`. The worktree is a detached, clean checkout at a commit on origin/main; the chain reuses one and logs its commit.
- The block mean is not a flag: the battery reads APR `alpha.selection.stepm.block_mean_sessions` when `--block-mean` is absent and records the value and its source. `select_books` refuses a record whose `block_mean` or `fwer` differs from APR.
- Preconditions: `battery_workers_judge` on APR `infra.stepm_battery.workers` (an integer from 1 to 24, appended last as `--workers`), `infra.run_guarded.mem_floor_gib.ic_sweep` readable, `host_gate`. No hold is required (the battery is synthetic and reads no bars).
- Writes: the record JSON at the path given, only at the end of the run, and a `<record>.partial.jsonl` of finished cells while it runs. The record carries `complete`, `sessions`, `stepm_sha256`, `block_mean`, `fwer`, `studentize`, `failures`, `horizons` and the pooled rate.
- Failure modes: the record is complete only when no `--cells` subset was given. A partial run is not an attestation. There is no resume from the partial file; a failed run is recorded, not tuned. A record produced on different StepM code, at a different APR fwer or block mean, at a session count other than the real panel length, or with failing gating cells is refused by `select_books` (`battery_refusals`).
- A completed record attests the StepM procedure, not a universe size: the code hash, block mean, fwer, studentization, panel length and the holding horizons simulated. It is therefore reusable across counts while the code and APR values hold.
- Reuse is automatic (todo 772): `battery` mode first runs `scripts/research/battery_reuse.py` on the battery worktree's code. A record at `<record.json>` that `battery_refusals` and `attested_horizon_refusals` (at the APR 1d horizons) accept, and whose battery module, `sims`, `reps`, `fwer`, `seed_base`, `studentize` and session count are the requested ones, is reused: the launcher logs its path and sha256, starts no job, skips the host gate and exits 0, and step 6 follows directly. Any other record is logged with its reasons, renamed to `<record>.refused.<time>.json` (its partial file too) and the battery runs. A record whose gating cells failed on this StepM code and APR refuses the launch, whatever seeds or counts are now asked for: a failure is recorded, not re-run (ledger 2026-11-28b). `--check battery` prints the verdict and moves nothing. The reuse needs the record's exact path, so a later run names the earlier record.

## 6. select_books

- Command shape: `scripts/research/select_books.py --battery <record.json> --declared-n-looks <N> --last-sessions 1=YYYY-MM-DD,5=YYYY-MM-DD,21=YYYY-MM-DD,63=YYYY-MM-DD [--vintage <id>]`, run with `PYTHONPATH` set to a clean worktree at an origin/main commit that takes these two arguments and whose `stepm.py` hashes to the record's `stepm_sha256` (a battery worktree from before them rejects them as unknown).
- Both values come from the ledger entry, typed from it and never derived from `research_run`: `N` is the entry's total `n_looks` (not the record's increment), and each date is the last stored session the entry declares for that holding horizon. The read refuses unless the counted attempts equal `N`, every attempt's stored series ends on exactly its horizon's date, and the horizons named are exactly the horizons present. A counted read without both arguments refuses before it opens the database. Standard output is the report; redirect it to a file. `--diagnostic` prints an unattested set marked `"result": false` with exit 3 and is never the counted answer.
- Preconditions (each is a refusal, `declaration_refusals`, `last_session_refusals`, `selection_refusals`, `battery_refusals`, `attested_horizon_refusals`, `record_length_refusals`): every counted attempt has a stored series, no counted attempt sits on another vintage, every counted attempt's concept carries an `is_control` flag, the battery record is complete and matches the StepM module hash and APR, the record's horizons include every attempt's holding horizon, and the record is not longer than the attempts' own union calendar. The read refuses with `selection is not a result: ...` and prints nothing else.
- Writes: nothing. The report carries `result`, `attempts`, `vintage`, `selection_set` and the controls. The `--select` path of the launcher also checks that no stored series reaches `alpha.validation.oos_start`; a hand read has no such wrapper. The nightly research ledger render computes no selection set.
- Reporting: the checks and the disclosure template of `logs/lead/prep-sweep-result-read.md` apply; the lead writes the ledger result entry from the report. A selection set is a candidate list, not a promotion (unified design 7.3).

## Known failure modes by name

- Hold lapse. `hold_continuity_gate` refuses when, since the run's completed `pin_gate`: a `bar_derivation_batch` started or finished, a canonical `ohlcv_load` row (other than a raw-only load) was written, any journal entry exists for a pinned blocking timer or its service, the pinned blocking timers differ from APR `infra.corpus_rerun.blocking_timers`, a blocking timer is not disabled and inactive, or the system journal does not reach back past the pin gate. The remedy is a new run; no flag overrides it.
- Stale marker. In the scratch chain the ledger marker must name the same run id as the chain's run (a marker left from an earlier run is ignored and the chain waits), and the heavy slot state file `logs/heavy_slot.state` must be under 600 s old for the chain to treat the slot as idle. The recorder and the launchers have no marker; this applies to the chain only.
- Double-look guard. See step 3. The recorder's own protection is spec-once only; the per-column guard is a chain query.
- Declared count mismatch. See step 3. Two checks: `sweep_nlooks_judge` in the launcher (full and `--features` records, before any bar is read) and `record_blocks` in the recorder (any record, after the measurement).
- Battery on the wrong code or at the wrong block mean. See step 5; the refusal appears at `select_books`, after the hours spent.

## What this runbook does not cover

The corpus run's own steps and gates (`corpus_rerun`, `pin_checks`, `d2_landed`), the intraday records (scope `all` only; their counts are separate ledger declarations), and the ledger result entry that follows the read.
