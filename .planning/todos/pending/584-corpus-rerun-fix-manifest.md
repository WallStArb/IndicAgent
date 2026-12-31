---
status: pending
objective: O1
priority: P2
filed: 2026-11-01
source: lead orchestrator (indicagent-4f), owner sequence 2026-11-01: data -> all fixes -> corpus rerun -> ensemble research
---

# Intraday answer: rerun, sweeps and what must hold first

Absorbs 596, 794, 702, 748, 571.

## What it gets us

A counted answer on the 1h, 15m and 5m clocks: features stored for every intraday timeframe, each swept and read, and
families able to run on those clocks. The 1d half is done. This is the one todo for the intraday rerun (lead ruling
2026-11-29).

## Order and gates

- The owner put a daily book before intraday (2026-12-24), so this is P2. It waits on the daily book and on the data
  rebuild.
- The 1h and 5m data gate (K2.1) needs a dated pass or a named blocker by 01-15.
- ROADMAP plans 184-12 and 186-28 belong to this work.
- 596's load-ledger fix comes before the rerun (lead ruling 2026-12-31), because the rerun reads the answered windows it
  corrects. 571 and 702 wait on the intraday run itself; 794 and the 748 battery runs have their own gates below.

## Before launch

- [ ] The load-ledger fix of "From 596" is landed: `answered_windows_5m` credits only completed asks on the asked window.
- [ ] Intraday dry S0 build (row loss, chunk grid, feature timestamp matching on live data). ROADMAP 184-12: dry S0 on
      the rebuilt table; its intraday half follows this todo.
- [ ] `184-12` runs clean before any counted test with an input member (was todo 588 part C). The static-gate question
      is in [859](859-test-cadence-certified-shapes.md).
- [ ] Freshness gate: the latest 5m session is the latest NYSE session expected by now (804).
      `git show 204020db2:.planning/todos/pending/804-intraday-freshness-gate-latest-5m-session-is-the-expected-nyse-session.md`
- [ ] 32-name Massive 5m load (0 of 32 had raw bars in 2012-03).
- [ ] 20 Class A names excluded for splits, after the raw-kind cutover.
- [ ] Derivation's `partial_constituents` flag reads only IBKR SMART request windows as answered
      (`services/bar_derivation.py`, `_load_answered_windows`), so a no-trade 5m slot under Massive or Alpaca canonical
      flags its 15m and 1h bar partial. Read the same evidence as the audit (`answered_windows_5m`,
      `services/bar_integrity_intraday.py`) before the rerun reads the flag (was todo 567; how many bars carry it is not
      counted). After the fix of "From 596": until then that function counts the whole range of an applied Alpaca load as
      answered.
- [ ] AAOX: the split is recorded, but [650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) still holds a
      5m hole for 11-16 to 11-30 and says a November 5m load needs AAOX in `--exclude-file`.
- [ ] C6: recount n_looks per timeframe with `tools/sweep_nlooks.py` on the launch head and append an increment ledger
      entry before any intraday record.
- [ ] 15m memory (667 RSS and 1h chunk identity).
- [ ] Column screen on the intraday units (652).
- [ ] `bar_scrub` of the loaded and filled rows (597, now in
      [650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md)).
- [ ] Every intraday preregistration states, in its forward section, that the stored 15m open is not the auction print
      (2026 sample, 33 sessions, 233 names: pooled 90th percentile gap 18.26 bp against a 1.0 bp rule, median 0.0 bp;
      step 1 of todo 801, now in 457; `logs/lead/auction-hold-followon-1222.md`, with the by-vendor read of that scan).
- [ ] Storage plan decided ([844](844-post-442-feature-layer-batch.md)).
- [ ] Launch passes `--horizon` of the run that built the 1d units (`scripts/ops/corpus_pilot.sh --scope all`;
      `docs/operations/guarded-run-runbook.md`).
- [ ] Quiesce the blocking timers (`--quiesce`; `--release` after the run) and a last `--check` before the new run id.

Not re-verified from todo 770: 461 gap_z re-measure (a counted cell, never an ad hoc query), 471 transient, 631 held
678 names and its two held-rule follow-ups (identity from vendor ticker data; successor copies TPR, CB, SPGI, BRSL).
Full text: `git show 204020db2:.planning/todos/pending/770-intraday-pin-gate-5m-slot-coverage-and-data-holes.md`.

`scripts/ops/bars/run_609.sh` step s8 prints two line counts of this file by row status, and reads it by this path. The
count is not the check: the lead reads every row against git log.

## After the run

- [ ] C7: `scripts/research/determinism/ic_sweep_recheck.py --tf {1h,15m,5m}` PASS per timeframe after the records and
      before 4r.
- [ ] 1h, 15m and 5m sweeps read, one ledger entry each.
- [ ] ROADMAP 186-28: ic_engine re-scope close (D-35), the 186-14 fresh IC writer run on the rebuilt table, folded into
      this todo's intraday stage.

## Open, not preconditions

- [ ] (713) follow-up, after the freeze on the corpus_rerun closure: the since-the-pin-gate hold check inside
      `CorpusRerun.pin_checks` for the non-compute steps, so `--through ic_measure` run by hand is covered.
- [ ] (758) The intraday target axis from the calendar with the `dropped_off_grid_bars` refusal (B1d sweep until then).
      Take the axis from the calendar with an EXISTS probe at each end: the scan cost 31 to 36% of a panel build, about
      13 of 40 min at 5m (2026-12-03). Refuse any dropped off-grid bar, break modal-close ties to the latest close, add a
      local day, not 24 h (review 515fc0153; c3c163c84 is the commit not on main, branch removed 2026-12-30, held by
      the local ref `refs/keep/515fc0153`).
- [ ] (759) One IC pass per sweep (an IDEAS line would also do).
- [ ] Compute levers measured 2026-11-24, each moves the rebuild key or stored values, so each needs its own pin and a
      ledger line: SMC order-block scan (up to about 15% of compute, must be bit-exact), one shared pivot input (about
      7%), HMM warm starts (up to about 25%, breaks the expanding-prefix design), price percentile (2.5%).
- [ ] (186-31) `ic_measure` writes `.planning/corpus_manifests/ic_measure.json`, which nothing reads: delete the write or
      give it a reader. `ops_pilot_compute_gate.py` reads bars to `default_data_horizon()`; let it take the run's
      `--horizon`.

(776) Pilot only when the code key or factory config changes. Its signal check date of 2026-12-26 cannot be met;
restate it with the change.

- [ ] `corpus_pilot.sh` adoption path: same code key and factory config cites the source run; anything else pilots
- [ ] Today the pilot refuses adopted units, so a same-key run must supersede and recompute; remove that need
- [ ] A test for both branches
- [ ] Update `docs/foundation/corpus-run-lifecycle.md`, which says no flag skips a step
- [ ] Ledger line recording the ruling

## Kept from the pin history

- Lead ruling 2026-11-20: no prefix-sum port (`volume.py`, `price.py`) before a pin; the pilot's G4 `--drift` decides.
- 1d coverage of the pilot gates G1 to G5 is met by the 1d run; the 15m units and the G1-G3 screen on the pilot names
  were never run.

Old text of this todo: `git show fe1ec86f3:.planning/todos/pending/584-corpus-rerun-fix-manifest.md`. The earlier fix
and pin tables: `git show 940b5d2fa:.planning/todos/pending/584-corpus-rerun-fix-manifest.md`.

## From 596: the Alpaca 5m load ledger claims coverage nobody asked for

Gate: after the 442 read and its segment replay, and before the intraday rerun (lead ruling 2026-12-31; it used to wait for the
run). The reader switch and the `LOAD_COVERAGE_*` deletion happen together. It feeds `verdict_gate`, which sits on the corpus path. The truthful ledger is on main (migration 581, view
`ohlcv_ask_current`, read by `services/corpus_rerun_data_gate.py`) and the re-ask of all 1,529 names is recorded as
complete (21,439 complete asks). Canonical 5m is Massive to 2026-11-16, so only Alpaca-era sessions after it are
affected.

- [ ] `gap_plan` treats only completed answers as coverage, on the asked window. Rows written under
      the old semantics prove nothing and are never coverage; say so in the code and a test.
      Measure what D7 and the planner then report as holes, and report before and after.
- [ ] Rerun the 186-32 dry run and report the table.
- [ ] Step 3 (restatement review, reader switch, LOAD_COVERAGE_* deletion)
- [ ] the reader switch and the `LOAD_COVERAGE_*` deletion land together
- [ ] Done when: The ledger is truthful, gap_plan reads only completed answers, the re-ask is recorded, and the
      data gate's Alpaca era reports thin sessions as answer-complete on evidence (or as named holes).

Where the readers are today: `gap_plan.LOAD_COVERAGE_*` (`src/intelligence/bars/gap_plan.py`) is applied by
`answered_windows_5m` in `services/bar_integrity_intraday.py`, used by the D7 audit for the nightly `slot_coverage`
verdict and by the planner. Loads under the old semantics (251,116 rows at 2026-11-24) are credited with their whole
requested range.

Old text: `git show fe1ec86f3:.planning/todos/deferred/596-alpaca-load-ledger-claims-unasked-coverage.md`.

## From 794: the ask key carries the adjustment

Gate: the 20-name fill of ledger 2026-12-17e has run (the nightly change it needs is on main). Source: opus review
finding M2, ledger 2026-12-17e.

The resume rule of `scripts/ops/bars/ops_bar_nightly.py` (`_COMPLETE_ASKS_SQL`) keys on symbol, timeframe, source and
route. Migration 581 gives `ohlcv_request` and the `ohlcv_ask_current` view no adjustment column, and `route` is the
feed name (`SIP`, constrained to `^[A-Z_]{2,16}$`, read by universe membership). So a window answered `split` and a
window answered `none` look the same to `--skip-complete`. Stopgap on main: `--skip-complete` refuses, naming the
symbols, any name that holds a cutover record (`_refuse_skip_complete_over_records`), and `--as-traded` refuses
`--skip-complete`.

- [ ] Done when: a migration adds an `adjustment` column to `ohlcv_request`, the view groups and exposes it, the leaf
      writes it, the resume rule compares it, the
      stopgap refusals are removed with their tests, and a history re-ask with `--skip-complete` of a cut-over name
      skips only windows answered as traded.

Old text: `git show fe1ec86f3:.planning/todos/deferred/794-ask-key-carries-the-adjustment.md`.

## From 702: one verdict core for the D7 audit

The refactor is on main (e1cb4c7c1). What is left is proof and two acceptance items. D7 is
`services/bar_reconciliation_audit.py`, the top hotspot of the code health report when filed (75 commits in 90 days,
28 worded fix). Target shape: one pure verdict core per name, functions over arrays with state at the edges, the 1d and
intraday reports thin renderers over it; SQL constants grouped by check; no check, threshold or fact shape changes.
Edit only in a detached worktree off `origin/main`; the file runs from the 06:00Z D7 timer, so changes land between
runs.

- [ ] Equivalence proof, not just tests. D7 is an integrity audit. Replay at least the last 5 stored D7 runs: for each,
      old and refactored code in dry-run mode on the same inputs produce identical `integrity_monitor` facts
      (`monitor_type` bar_integrity, every subject, metric, value and `passed`); where a run's inputs are unchanged since
      it ran, those facts also equal the stored ones. The proof script and its output are committed with the landing.
      The 1d half is proven (four runs accepted by materiality, lead 2026-12-01;
      `logs/d7_refactor_equivalence_1d_2026-11-30.jsonl`; it judges D7's 1,529 active names). The intraday and
      `coverage_cache` replay (`--reports all`) has not run: read-only, about 8 to 15 h (estimated), DB-heavy on
      `canonical_bar_lineage`.
- [ ] No function in the file runs past 80 lines and the file is under 2,300 lines. Not met on main at this merge:
      2,304 lines; `execute` 89, `_grid_checks` 88, `_verdict_report_intraday` 88.
- [ ] The unit suite exits 0, and an independent review converges.
- [ ] Prediction for the 2026-12-27 monthly retro (no result recorded here): in `tools/code_health.py` the file's 90-day
      churn and fix-worded commits both fall, and no escaped defect cites the refactor.

Running the replay: `scripts/ops/d7_replay_launch.sh <run|resume> <worktree> <label>` under the host gate
(guarded-run runbook; `tests/unit/test_d7_replay_launch.py`; lead runbook `logs/lead/prep-702-replay.md`). The script
`scripts/ops/bars/ops_d7_refactor_equivalence.py` takes `--resume` and `--report`; it skips and lists an unpinnable run
and rewrites the JSON after every run. It takes the first free window of 15 h or more, never beside another heavy job
(DIMM and Postgres contention); it is in `scripts/ops/heavy_jobs.txt`. The launcher refuses while a counted corpus run
is between its pin gate and `ic_measure`; for an abandoned run it still takes the operator acknowledgement
`D7_REPLAY_SLOT_ACK=<run id>`. `services.corpus_rerun --close` now records a run as failed or completed.

Old text: `git show fe1ec86f3:.planning/todos/deferred/702-refactor-bar-reconciliation-audit-verdict-core.md`.

## From 748: 15m and 5m book certificates

Owner 2026-12-05: features and families include daily and intraday bars by default. The runner certifies only
60-minute books at a one-bar horizon with equal weight among intraday clocks, so a 15m or 5m book is refused at spec
load until E17 battery cells certify those routes, and an intraday finding there cannot become a tested strategy.

- [ ] Battery cells for the 15m book (15m source, 15m clock) and the 5m book (5m source, 5m clock), at the horizons the
      sweep declares (15m: 2, 5 and 10 bars; 5m: 6, 12 and 39 bars), equal weight first.
- [ ] The route admitted in the runner once its cells pass, one horizon at a time.
- [ ] The daily horizon from a 5m source (the slow route), beside the 1h and 15m to daily routes. The runner's source
      check and the battery's `f5m` cells already exist; check which certificate passed before building.
- [ ] Each certificate's seed bases declared before its block runs; the records bound in the same commit.
- [ ] Done when a family can be registered on 15m and 5m clocks without a spec-load refusal, and on the daily horizon
      from a 5m source.
- [ ] Owner 2026-12-22, relayed by the chief with the 442 all-timeframe waiver: "but we should look forvedge later at
      other tf if the concept applies". When the 442 book is read, test its concept on the intraday clocks where it
      applies, as a new counted preregistration.

Gates: the runner and battery code sit in pinned closures, so build ahead on a `wip/` branch and land in the re-pin
window after the scope-all stage's compute; battery runs take the heavy slot after the counted answer; a 15m or 5m
book's promotion needs positive net expectation, gross intraday results are not a promotion case.

Old text: `git show fe1ec86f3:.planning/todos/deferred/748-15m-and-5m-book-certificates.md`.

## From 571: reset the concept layer on the rebuilt corpus

Owner 2026-10-30: "yes reset it after the rebuild". The `active` feature concepts rest on `feature_ic` evaluations of
2026-09-24, on the old corpus and incomplete data. Accepted scope (lead, 2026-12-04): feature status now means data
quality, so nothing is demoted to `candidate` (no code path promotes it back); the pre-rebuild evidence is deleted and
`feature_lifecycle` re-judges on the rebuilt corpus. No compute, measure or recorder path reads a feature's status.

Lead ruling 2026-12-14 (owner veto reserved): do not apply yet. A real run then moved 127 of 288 active features to
`shadow_only` on 1d-only windows, 26 of them columns that 1d rows cannot populate. Run it after the intraday record,
with the 101 coverage failures diagnosed first. `feature_lifecycle --dry-run` does not show this (window 2 does not
see window 1). Prep: `logs/lead/571-apply-prep-1214.md`.

- [ ] Back up with `pg_dump -Fc` of `concept_registry`, `concept_evaluation`, `concept_gate`, `concept_transition_log`,
      `concept_recipe`, `concept_parent`, `concept_annotation` into `data/backups/reset-<date>/`; go on only if
      `pg_restore --list` shows 7 `TABLE DATA` entries. Use `~/.pgpass`.
- [ ] Apply `production/migrations/653_concept_evaluation_pre_rebuild_reset.sql` (deletes the 590 pre-rebuild rows,
      refuses unless they are exactly those, rerun is a no-op; the table has no trigger). It is on main.
- [ ] Run `services/feature_lifecycle.py --training-window-end 2025-09-25T05:15:00+00:00`, then
      `--training-window-end 2025-12-24T05:15:00+00:00`, earlier first, so a feature failing both is demoted at once
      (`feature.lifecycle.demotion_min_consecutive` = 2, lookback 90 days, both end at or before
      `alpha.validation.oos_start`). The read of 90 days of 1d rows takes the heavy slot.
- [ ] Done when no feature is `active` on an evaluation from before the rebuild (every governed feature's evidence is a
      `data_quality` row on the rebuilt corpus) and `concept_transition_log` shows any demotion. Intraday timeframes are
      judged on the lifecycle's next run after the scope-all feature_complete.

Old text: `git show fe1ec86f3:.planning/todos/deferred/571-reset-the-concept-layer-after-the-186-26-rebuild.md`.

## Done when

1. The boxes under "Before launch" are met.
2. The pilot passes gates G1 to G5 on every intraday timeframe.
3. The intraday rerun is launched at the new pin and writes into `feature_vectors`.
4. The 1h, 15m and 5m sweeps are read, one ledger entry each.
5. Every "From" section is done or refiled in another todo.
