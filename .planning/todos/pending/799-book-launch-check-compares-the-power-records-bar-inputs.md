---
objective: O1
status: pending
priority: P2
filed: 2026-12-18
source: opus re-evaluation of the 442 power study (logs/lead/power-study-opus-reeval-1217.md), lead ruling 2026-12-18
claimable: false
---

# Launch check, gate and power-study tooling before the next power study

Absorbs 787, 795, 829.

What it gets us: a counted book run cannot start on a bad or stale input, the gate shows that added research lines ran,
and a power study prints its pace and runs faster with identical results.

Order and gates:

- After the 442 read. `book_launch_check` is in the E17 key, `power.py` is in the persistent-hash closure and the runner in
  the E17 closure, so these edits move pins: land them in a key-move batch, built in a detached worktree off
  `origin/main`, never in place while a study runs.
- Before the next power study.

Done when: the launch check refuses each listed bad input in a test, and the power study prints progress.

## Due before the 442 bind, by hand

This one does not wait for the read.

- [ ] Compare `budget_m` and `screen_alpha` with the power record (APR read 30 and 0.05 on 2026-12-23, matching), and
      check the record's `power_code_key`. Trap: the lead ruled 2026-12-23 that a differing key did not block 442 and
      needed no rerun, but the launch check has refused a differing key since; the rebuilt 442's new power study settles it.

## Launch check: the power record's bar inputs

`scripts/ops/book_launch_check.py` now refuses a record made by other power code (`power_code_key`), another scope
(universe, mask, target) or another `memory_sessions`. It does not compare `screen_alpha` or `budget_m`, so if APR
`alpha.research.screen_alpha` or the budget changes before the counted run, the record silently describes a different
test.

- [ ] Before editing, rule in the ledger whether a changed bar voids the record (likely yes, rerun the study). A ledger
      entry carries the amendment; this one tightens, so the owner relay rule for loosening does not apply.
- [ ] The check also refuses a record whose bar inputs (`screen_alpha`, `budget_m`) differ from the run's, with its own
      refusal line and test. The record must carry them (`PowerRecord` in
      `scripts/research/generate_combined_feature_spec.py`).
## Launch path checks (rehearsal of 2026-12-23, `logs/lead/442-writeside-rehearsal-1223.md`)

- [ ] The launch check refuses a missing Part C record, a missing registration entry and the owner's hold, each on its
      own. Nothing on the `book-run` path reads the Part C record, the registration entry or the owner's hold (rehearsal at
      cd838941f).
- [ ] `ic_sweep_launch.sh --check book-run` runs the APR guard audit that `run_spec` runs at launch and the memory gate,
      so a clean check cannot still be refused. `--check` reaches the host `mem_gate`; what it misses is the guard audit,
      and confirm whether the runner's own book memory budget is meant too.
- [ ] `rehearsal_refusals` in `book_launch_check.py`, checked at the battery head and at the book run: refuse without a
      `research/rehearsals/<book>_<key>.json` record that passed at the closure key being run (ledger 2026-12-24e;
      `docs/plans/2026-12-24-rehearse-before-certify-design.md`, part 4). Until it lands the lead checks it by hand.

## run_spec synthetic defaults (487)

`--synthetic-names` defaults to 30 and `--synthetic-sessions` to 400. Both fail against real specs: the plant's
participation ratio (family 1: 60) is not attainable with 30 names, and the panel ends before `scoring.trading_start`, so
every member is refused as "not measurable".

- [ ] Before building the panel, check that names can express the participation ratio and that the span covers
      `trading_start` with a minimum of scored sessions; exit 2 with both constraints and the minimal values. No other
      default behaviour changes (deriving spans would silently change panel content).
- [ ] Print the member-level refusal reason (`_static_refusal` text lands only in the evidence dict).

A working invocation is `--synthetic-names 233 --synthetic-sessions 1500`. Full text:
`git show 204020db2:.planning/todos/pending/487-run-spec-synthetic-defaults-cannot-express-spec-gates.md`.

## Run memory budget (681)

The per-run cgroup peak, textfile, Grafana panel and alerts are landed. Open:

- [ ] `guarded_run_common.sh` still carries a 40 GiB floor in code (`MEM_FLOOR_KB`): no default, every launcher reads its
      APR key or refuses (`logs/lead/memory-floor-proposal-1222.md`). Land only when no guarded job is running.
- [ ] Part D: a budget section in `docs/operations/operations-infrastructure.md` with rows for kernel and OS, Postgres,
      the other containers, one heavy job (measured peak at 4 workers, and the per-worker slope from an 8-worker run when
      the owner raises workers), one transfer and headroom; one measured peak per workload (pilot, `stage_1d`, IC measure,
      battery block, unit suite), never estimated. Peaks include page cache, and Postgres memory is its own row.
- [ ] Rule the `MemoryMax` cap (APR `infra.run_resource.memory_max_bytes`, from the measured peak), or drop it to an
      IDEAS line.

Full text:
`git show 204020db2:.planning/todos/pending/681-per-run-memory-peak-from-the-run-cgroup-and-a-host-memory-budget.md`.

## From 787: the gate shows that added research lines run

`tools/gate.py` fails a changed line or function that no capture ran. Added lines are printed as a count and not judged
(`tools/gate_coverage.py`), so a new branch inside a function that ran passes although no workload takes it.

- [ ] "`scripts/research/determinism/replay.py` records the lines the changed tree executes (`lines_out`)."
- [ ] "The gate fails an added executable line under `src/intelligence/research/` or `statistics/` that no replay ran,
      unless waived. The check takes effect one landing after it lands, since the base tree's replay tool runs the gate."
- [ ] "Count as added only lines that are new, not modified lines that ran."
- [ ] "Inserting or reordering positional parameters of a function whose body ran raises no need (review 4 of 779, N3):
      an unchanged positional call then binds differently."
- [ ] "Two guards passed unit tests on hand-fed values and failed on their first live run (2026-12-02:
      `idle_session_timeout` after a long `open_tf` build; the column screen's dividend yield check, fixed in 2d30e83ca).
      If that shape recurs, run the pilot column screen and the first `open_tf` chunk on a small fixed name set in
      `tools/gate.py`. A gate for it was designed and dropped (todo 726)."
- [ ] "No workload runs the 1d open-to-open branch of `panel.forward_returns` (`closes` is None): the workload panels are
      intraday and take the close-exit branch. Only Arm 1's 1d record covers it."

Old text: `git show fe1ec86f3:.planning/todos/pending/787-gate-show-added-research-lines-run.md`.

## From 795: one progress line per power-study replicate

A 442-study IC ran about 9 h with no output, so a slow run could not be told from a stall. Measured 2026-12-18: about 66
min a wave at 3 workers, 55 to 60 min of front end per IC.

- [ ] `estimate_power` (or the study's loop over outcomes) prints one flushed line per consumed replicate: replicates so
      far, passes, failures, the pass target (`need`) and elapsed seconds, plus one calibration-end line with its seconds.
      Counts and time only, never a statistic that could be read as a look. It must not touch the outcomes list, the verdict
      or any recorded field; a unit test pins verdict and `outcomes` with and without the print. Either edit `power.py`
      when a pin move is allowed, or print from `scripts/research/combined_features_power_study.py` after checking it is in
      no pinned closure. Under 1 h (not measured).

At 66 min a wave, 21 failures cost 7 to 8 waves, 80 passes 27 waves (about 30 h) and 100 replicates 34 waves (about 37 h).

Old text: `git show fe1ec86f3:.planning/todos/deferred/795-power-study-per-replicate-progress-line.md`.

## From 829: bit-identical speedups

The verdict rule already stops at the earliest verdict-preserving point, so the saving is in code, not the
preregistration. No output bit changes. In this order (the first two need no profile):

- [ ] Build the 14 GB member mask and the 4-panel calibration once per study, not once per IC (`write_member_masks` is
      called inside `runner._member_power_problem`; the calibration reps depend only on the seed). Cache
      `_row_ranks(combined)` across bisection steps. Saves about 1 h an IC.
- [ ] Cancel running replicates once an IC is decided: `power.estimate_power` ends with
      `pool.shutdown(wait=True, cancel_futures=True)`, so running ones finish uncounted. Saves up to one wave an IC.
- [ ] Profile one replicate (cProfile, one worker, reduced shape, heavy slot free), then take in the order it shows: share
      the seed-independent moment counts (`cnt`, `n_a`; whether the pair counts are seed independent is unconfirmed),
      which also frees about 0.9 GB a worker; vectorize `MemberRows.rows` per row; draw the null shocks once
      (`null_shocks` runs twice per replicate); joint ICs per seed only with equivalence shown.

Excluded because they change bits: float32 accumulation, BLAS X'X, cached normals. Proof: rerun three seeds of the 0.005
report's recorded `outcomes` at full shape and require `float.hex` equality, plus array equality on the prefix arrays at a
reduced shape; `tools/gate.py` replays only committed captures, which may not execute the power path, so this replay is the
proof. Any edit changes `power_code_key`. Estimates are not profiled: the moment kernel dominates, member generation is
second, HAC is negligible.

Old text: `git show fe1ec86f3:.planning/todos/deferred/829-power-study-bit-identical-speedups.md`.

## Power study memory guard (796)

Step 5 refused 4 workers twice (43.0 GiB needed, 40.7 available), about 10.75 GiB a worker
(`combined_features_power_study._check_resources`, from `runner._book_memory_budget(..., after_s0=True)`). Private
memory per worker cycles between about 3.6 and 9.9 GB, so 4 workers at the peak hold about 40 GB: do not size the guard
down on the low reading.

- [ ] Measure a full run with a 1-minute private-bytes log (`smaps_rollup` Anonymous per worker plus MemAvailable) over at
      least one calibration and one replicate cycle; record the peak per worker and the MemAvailable low, and check whether
      the shared mask cache is in the estimate. Change the estimate only if it differs from the measured peak by more than a
      few GiB, with a test pinning the new term and an opus review before it can lower a refusal. About 1 h.

Full text:
`git show 204020db2:.planning/todos/pending/796-power-study-memory-guard-counts-shared-mask-pages-per-worker.md`.
