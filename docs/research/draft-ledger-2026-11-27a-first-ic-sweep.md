# Run commands: the first IC sweep

Status: record. The declarations are in `docs/plans/methodology-change-ledger.md`: 2026-11-27a (cell list and n_looks, amended by 2026-12-03i to 1624), 2026-11-29b (sweep cells recorded through S6) and 2026-11-30b with 2026-12-03c (the sweep-scale StepM check). This file keeps the run commands that `scripts/ops/ic_sweep_launch.sh` and todo 670 point to. Ledger 2026-11-27a dropped the rehearsal the draft described (full dry run, volume pilot split, block-for-block compare, 100 and 200 name memory fit); the recorder's memory floor is APR `infra.run_guarded.mem_floor_gib.ic_sweep_recorder` (34 GiB, migration 639). The draft text is in git history: `git show 9bc8020be:docs/research/draft-ledger-2026-11-27a-first-ic-sweep.md`.

## Rules for every step

- Heavy steps run through `scripts/ops/ic_sweep_launch.sh` (todo 690) from the main checkout: host gate, DIMM watchdog, one heavy job, the MemAvailable floor per mode (todo 719). `dry-run` and `record` refuse unless the stage still holds the blocking timers and `ic_measure` has not completed, and never quiesce or release them. The 670 check and the battery need no hold. `--check` lists every refusal without running anything.
- The job runs in a detached sweep worktree with a clean tree whose HEAD is pushed (the commit its records cite), never a corpus run worktree. Move it only when no job is running in it. The IC measure runs in the corpus run's own worktree at the run's `code_commit`.
- `PGOPTIONS='-c idle_session_timeout=0'` keeps a read connection alive across hours-long panel builds (todo 704, `docs/operations/guarded-run-runbook.md`).
- A real run refuses a dirty tree, a moved HEAD, an unpublished commit and absent bar digests (`bar_digests_absent` in `logs/ic_sweep_recorder.log`).

Placeholders: `<RUN>` run id, `<KEY>` its code key prefix, `<SWEEP>` the sweep commit, `<DATE>` UTC date, `<SEED>` the declared 670 seed base. `PY=/home/bg/dev/indicagent/.venv/bin/python`.

## Commands

Sweep worktree, created once:

```
cd /home/bg/dev/indicagent && git fetch -q
git worktree add --detach /home/bg/dev/indicagent-wt-sweep <SWEEP>
cd /home/bg/dev/indicagent-wt-sweep && ln -s /home/bg/dev/indicagent/.env .env && ln -s /home/bg/dev/indicagent/logs logs
```

Sweep-scale StepM check (todo 670; about 1.6 h on 4 cores; settings are ledger 2026-11-30b as changed by 2026-12-03c). It runs on the null cells alone over 5,842 sessions; `baseline_without_null_cells` is null and there is no `select_books` read to reproduce:

```
cd /home/bg/dev/indicagent
setsid -f bash scripts/ops/ic_sweep_launch.sh stepm-check /home/bg/dev/indicagent-wt-sweep - \
  logs/research/stepm_checks/sweep_scale_<DATE>.json --seed-base <SEED> --cells 1220 --sessions 5842 --workers 4
```

Recorder memory check (light, outside the launcher; pass every name after one `--symbols`, since a repeated flag keeps only the last, and each report must show `batch_attempts` above 0):

```
cd /home/bg/dev/indicagent-wt-sweep
/usr/bin/time -v $PY -m services.ic_sweep_recorder --tf 1d --dry-run --run-id <RUN> --symbols <names, space separated> \
  --report logs/ic_sweep_dry_<N>_<DATE>.json 2> logs/ic_sweep_dry_<N>_<DATE>.time
```

Full dry run and record:

```
cd /home/bg/dev/indicagent
PGOPTIONS='-c idle_session_timeout=0' setsid -f bash scripts/ops/ic_sweep_launch.sh dry-run \
  /home/bg/dev/indicagent-wt-sweep <RUN> --report logs/ic_sweep_dry_<DATE>.json
PGOPTIONS='-c idle_session_timeout=0' setsid -f bash scripts/ops/ic_sweep_launch.sh record /home/bg/dev/indicagent-wt-sweep <RUN> \
  --horizons <list> --declared-n-looks <N> --report logs/ic_sweep_record_<DATE>.json
```

After a record, rows equal the declared attempts, every completed row has one series, and `n_sessions`, `span_start` and `span_end` equal its series. Recorder steps run before the IC measure (the launcher refuses them once `ic_measure` has completed).

IC measure memory check, then the measure (it releases the timers on a clean exit). The symbols file holds exactly 25 names, one per line; extrapolate the peak to the full grid at width 16 (todo 471: about 15 GiB plus the interpreter) and set `infra.run_guarded.mem_floor_gib.ic_measure` through `ConfigService.set` to cover the larger of that projection and the `stage_1d` peak, with a `config_history` reason giving both numbers:

```
cd /home/bg/dev/indicagent
RSS_CHECK=1 RSS_SYMBOLS_FILE=<file> setsid -f bash scripts/ops/ic_measure_launch.sh <RUN> <KEY>
grep rss logs/family10_run_status.txt | tail -3
PREFLIGHT_ONLY=1 bash scripts/ops/ic_measure_launch.sh <RUN> <KEY>
PGOPTIONS='-c idle_session_timeout=0' setsid -f bash scripts/ops/ic_measure_launch.sh <RUN> <KEY>
```

## One change the ledger does not record

IC overlap (8d13df5e0): `src/intelligence/measure/ic.py` strided overlapping targets over flattened (bar_ts, symbol) rows, so at horizon h > 1 a kept row overlapped others in time and `n_independent` was overstated (synthetic null, 1,260 sessions and 63 names: horizon 63 rejected 10.7 percent at the 5 percent level before, 2.7 percent after; horizon 1 bit-identical). The stride now keeps bars whose grid row is a multiple of the horizon, so every `ic_measure` IC value and p-value at h > 1 changed, intraday included. Still open: the p-value treats names within one kept session as independent.
