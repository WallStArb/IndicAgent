---
status: pending
objective: O3
priority: P2
filed: 2026-11-14
source: lead audit 2026-11-14 (read-only worker, claims 1 and 2 re-verified at source by the lead), executed under the owner's standing licence to rewrite
---

# Refactor audit: open rows

## What

The 2026-11-14 audit's rows are landed or struck (table in history). What is left is grouped by the window that can take
it. Each landing gets `/simplify`, review and the SOP gates.

## Next `ic_measure` key move

- Row 1, before any further `ic_measure` run: `measure.chunked` computes values but is in none of the three `ic_measure`
  job keys, so an edit would leave old units adopted (silent wrong answer). Hash it and guard the `src` imports.
- (665) `feature_names` still reads the dormant `FeatureVector` and only warns (`ic_measure.py`): refuse a registry
  column the table lacks, identical result on 1d. Fits [844](844-post-442-feature-layer-batch.md).
- [ ] (from todo 730) refuse or handle `--symbols` `extend` in `ic_measure.py`, as the recorder does.

## Next research key move

- (439) `research/snapshot.py` still compares an end with the 05:15Z instant, so an end between 00:00Z and 05:15Z passes
  the forward bound; confirm the 14-day checks were recorded.
- (757) The panel store writes to one fixed temp directory, so two builds in one output directory delete each other's
  files; land only with a battery-key move.
- (838) A held session with no observed target scores 0 instead of missing. Reverted on main (df905ba8e), kept on
  `wip/tail-zero-a7`. It moves the E17 and Part C keys, so it needs a new capture, a ledger line and a Part C batch; it
  cannot ride the 442 rerun without voiding the E17 pass.

## Writer closure

- (727) The macro basket reader takes one as-of date. No basket member swap until it requires history coverage and reads
  membership by date.
- (815) `bar_kind` selection ranks by CVR `sort_order`: add an explicit precedence field, order pinned for 22 codes.

## Any time

- Row 20: four dead keys still in `config_state` (`cross_asset.window_bars`, `macro.window_bars`, `alert.lag.cross-asset`,
  `alert.lag.macro-compute`): one retirement migration, then drop the two `RUNTIME_DEFAULTS` entries and seed rows.
- (656 task 4 leftover) Delete `_LIVE_BUILD_ONLY`, its stub and `tests/integration/test_live_build_only_migrations.py`
  (migration 605 is under the baseline cutoff, so it never replays).
- (656 leftovers) Unit test of the file list `regenerate_integration_baseline.py` writes (the roles fixture is not one of
  them), and a `gotchas.md` note on the test-cluster harness model.

Row 21 (e), data-layer dashboard panels, stays deferred by the owner. Landing window for anything that changes the 442
panel or canonical data: the rule in `PRIORITIES.md`.

## Done when

Each row is landed or struck with a reason.

Full row texts: `git show 204020db2:.planning/todos/pending/<439|665|727|757|815|838>-*.md`, and the landed table in
`git show 940b5d2fa:.planning/todos/pending/614-refactor-audit-2026-11-14.md`.
