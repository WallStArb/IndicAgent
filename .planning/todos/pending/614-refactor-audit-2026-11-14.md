---
status: pending
objective: O3
priority: P2
filed: 2026-11-14
source: lead audit 2026-11-14 (read-only worker, claims 1 and 2 re-verified at source by the lead), executed under the owner's standing licence to rewrite
---

# The one batch of key-moving code edits

Absorbs 818, 823, 344, 839, 730. Also carries ROADMAP plan 187-18 and the held slot-subset branch.

What it gets us: the edits that move pinned keys or job keys land once, together, instead of voiding records one at a
time, and the known silent-wrong-answer and naming faults are fixed.

Order and gates:

- Lands under rules A and B (`PRIORITIES.md`).
- Each landing gets `/simplify`, review and the SOP gates. Research and statistics edits pass `tools/gate.py`. One ledger
  entry for the batch.
- Feature-layer edits go with [844](844-post-442-feature-layer-batch.md).
- Row 21 (e), data-layer dashboard panels, stays deferred by the owner.

Done when: the batch has landed, `tools/gate.py` passes, one ledger entry records it, and each row below is landed or
struck with a reason.

## Next `ic_measure` key move

- [ ] Row 1, before any further `ic_measure` run: `measure.chunked` computes values but is in none of the three
      `ic_measure` job keys, so an edit would leave old units adopted (silent wrong answer). Hash it and guard the `src`
      imports.
- [ ] (665) `feature_names` still reads the dormant `FeatureVector` and only warns (`ic_measure.py`): refuse a registry
      column the table lacks, identical result on 1d. Fits 844.

## Next research key move

- [ ] (439) `research/snapshot.py` still compares an end with the 05:15Z instant of `oos_start`, so an end between 00:00Z
      and 05:15Z passes the forward bound; confirm the 14-day checks were recorded.
- [ ] (757) The panel store writes to one fixed temp directory (`research/store.py`), so two builds in one output
      directory delete each other's files; land only with a battery-key move.
- [ ] (838) A held session with no observed target scores 0 instead of missing. The fix (15a139270) was reverted on main
      by df905ba8e. It moves the E17 and Part C keys, so it needs a new capture, a ledger line and a Part C batch; it cannot
      ride the 442 rerun without voiding the E17 pass.

## Writer closure

- [ ] (727) The macro basket reader (`read_macro_basket`) takes one as-of date. No basket member swap until it requires
      history coverage and reads membership by date.
- [ ] (815) `bar_kind` selection ranks by CVR `sort_order`: add an explicit precedence field, order pinned for 22 codes.

## Any time

- [ ] Row 20: four dead keys still in `config_state` (`cross_asset.window_bars`, `macro.window_bars`,
      `alert.lag.cross-asset`, `alert.lag.macro-compute`): one retirement migration, then drop the two `RUNTIME_DEFAULTS`
      entries and seed rows.
- [ ] (656 task 4 leftover) Delete `_LIVE_BUILD_ONLY` (`tests/integration/baseline.py`), its stub and
      `tests/integration/test_live_build_only_migrations.py` (migration 605 is under the baseline cutoff, so it never
      replays).
- [ ] (656 leftovers) Unit test of the file list `regenerate_integration_baseline.py` writes (the roles fixture is not one
      of them), and a `gotchas.md` note on the test-cluster harness model.
- [ ] Held branch `refs/keep/9185d87c6` (family 1 slot subsets and the tie-break fix, which includes a data-order defect)
      lands in this batch; its state, review gap and open owner question are in
      [457](../deferred/457-family1-slot-subsets-through-the-runner.md), which then only runs it.

Full row texts of 439, 665, 727, 757, 815, 838: `git show 204020db2:.planning/todos/pending/<id>-*.md`; the landed table:
`git show 940b5d2fa:.planning/todos/pending/614-refactor-audit-2026-11-14.md`.

## From 818: APR guard hardening

A database cannot refuse its superuser, so the trigger is a tripwire and the closing control is the check where a counted
run starts. Landed: the audit at run start (`run_spec`, `select_books`), the comparison with
`research/apr_guarded_values.json`, migration 690, the literal scan over every APR namespace, and the judge-by-version
code (migration 692 and `tools/check_apr_guard.py`; its docstring still calls judge by version open).

- [ ] "Open: apply 692 (in 442's checklist), 17 of 249 current values still unexplained (16 of 256 legacy rows), and
      pairing key with value by row (not verified)."
- [ ] "Still open here: judge by version (guard_version) because the timestamp window and `config_guarded_key.created_at`
      are editable; pair key and value by VALUES row; accept a temp-table seed shape; handle backslash E strings." The code
      for judge by version exists; applying 692 turns it on. Temp-table seeds and E strings fail loud today.
- [ ] "Count the unexplained legacy rows whose version equals the key's current `config_state` version (a catalog-sized
      read, after 05:05Z); each is confirmed by hand or re-recorded in a committed migration; the rest stay disclosed by the
      audit's line." The source counts disagree (135 of 254 against 129 of 244 legacy rows), so re-take the count once and use
      it everywhere.
- [ ] "Done when the lead rules which of these is worth its cost and each chosen one lands with a test."

Ruled never: writing the `changed_by` label from a runner-only function (every migration is applied as `postgres` with
`psql -f`, so there is no caller identity to check). Not verified: whether any path other than `psql -f` applies
migrations.

Old text: `git show fe1ec86f3:.planning/todos/deferred/818-apr-guard-hardening.md`.

## From ROADMAP plan 184-11: IC term structure by lag

- [ ] The record is built and wired (`runner.py` imports `term_structure_lag`), and no decision reads it. Rule in this batch:
      keep it with a named reader, or delete it with its APR key (migration 685). Default: delete if no reader is named.

## From 823: rename `vintage` to `search_span`

Owner 2026-12-22 via the lead: "vintage_1" is context-free and fails the Renaissance test. No research code, spec literal,
column or glossary entry should say `vintage` for the span before `alpha.validation.oos_start`; the name is
`search_span`, pairing with `forward_span`. The glossary keeps one note that ALFRED uses "vintage" for revision
snapshots.

Surface (a grep of 2026-12-22, not a full audit): `factor_spec: Literal["vintage_1"]` (`research/spec.py`),
`FACTOR_SPECS` (`runner.py`), its use in `null_battery.py`, `null_battery_overnight_intraday.py`,
`null_battery_daily_residual.py`, `factors.py` (`VINTAGE_1`), `scripts/research/generate_combined_feature_spec.py`,
`scripts/research/determinism/workloads.py`, `factor_spec: vintage_1` in 18 files under `research/specs/`; prose and
identifiers in `ledger.py` (request and run records, `charged_book_tests(vintage)`, SQL on `research_run.vintage`),
`book.py`, `null_battery_persistent_h5_stepm.py`, `null_battery_stepm.py`, `battery_pass.py`, `power.py`, `combiner.py`,
`pod.py`, `select_books.py`, `run_spec.py`, `stepm_null_battery.py`, `render_research_ledger.py`,
`src/api/routes/research.py`; and the glossary `vintage` entry with its references.

- [ ] Spec hashes: renaming `vintage_1` moves every recorded spec hash unless the hash input keeps the old string or the
      model accepts both through an alias normalized before hashing. Decide which, with a test that a recorded spec still
      hashes to its recorded value.
- [ ] Determinism proof: `tools/gate.py` on the head, every committed capture bit-identical.
- [ ] A ledger entry (it touches the hash input path).
- [ ] Stored rows: `research_run.vintage` holds the old string. Either a migration plus the alias plan, or the column
      keeps its name with a mapped read; state which and why. A column type change on a compressed table needs the VACUUM.
- [ ] No live fingerprinted run imports a touched module; land in a batch that already forces a rerun if it moves a
      closure hash (820).
- [ ] Add `vintage` to the banned terms in `tools/check_glossary.py` only after the rename lands.
- [ ] Rule each other vague name in the same closure: `VINTAGE_1` / `FactorSpec()` in `factors.py` (the 252-session
      window, 21-session refit, 5 components setting; `default_factor_spec` or `search_span_factors`); `book_v1` (the first
      frozen ridge book spec, a suffix with no v2); `kappa_0.5`, `kappa_0.2`, `kappa_0.5_static` (null battery scenarios;
      say what is varied); `at_03` (all leg standard deviations 0.3; `leg_sd_030`); `s1` and `legs_s1_leg_stress` (the
      scenario residualizes through `runner.compute_residuals`; `residualized`); `h5`, `h26` in spec names and
      `null_battery_persistent_h5_stepm` (horizon in sessions; spell `horizon_5` in new names).

Gates: determinism proof, independent review (hash input path and ledger), `tools/lint_env_check.sh`, full suite, glossary
check.

Old text: `git show fe1ec86f3:.planning/todos/deferred/823-rename-vintage-to-search-span.md`.

## From 344: one NYSE calendar for intraday slots

`_slots_nyse` (`src/core/bar_normalizer.py`, used by the gap planner `gap_plan.py` and the corpus rerun data gate) builds
its own calendar (`_NYSE_CAL`, `pandas_market_calendars` `.schedule()`), while `_slots_nyse_daily` uses
`MarketCalendar`. The two definitions of trading days can disagree with nothing to sync them.

- [ ] With no corpus run live (`src/core` is in counted closures): add a `MarketCalendar` accessor for
      a day's (market_open, market_close), point `_slots_nyse` at it keeping its half-day detection, remove `_NYSE_CAL`
      (leave `_FUTURES_CAL_CACHE`), and prove identical slots.

Old text:
`git show fe1ec86f3:.planning/todos/deferred/344-bar-normalizer-slots-nyse-should-reuse-marketcalendar.md`.

## From 839: overlap-corrected Sharpe and the power bar

Both are true in code and neither moves the 442 run or selection. The code edits move pinned keys (rule A). The date-planning boxes of 839 are in
[745](745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md).

- [ ] Overlap-correct the reported Sharpe.
- [ ] By ledger entry: the power gate tests at 0.05/30 (about z 2.94) while selection is near z 4.

Old text: `git show fe1ec86f3:.planning/todos/pending/839-sharpe-ignores-hold-overlap-and-power-bar-is-not-the-selection-bar.md`.

## Remove legacy_cards as one piece (2027-01-01, lead; rule A)

- [ ] `legacy_cards.py`, `ledger.import_legacy_card`, `scripts/research/import_legacy_cards.py`, their tests, and the
      `legacy_verdict` branches in `render_research_ledger.py` and `research_stage.py`. `research_run` has no `legacy_verdict`
      row. Keep the 27 cards in `docs/research/summary-cards/` and the frozen captures. If anything reads those rows, stop and
      tell the lead.

## From 730: a repeated `--symbols` flag keeps only the last

The recorder half is landed (`services/ic_sweep_recorder.py` uses `action="extend"`), and the daily-family timing call
goes through the tested, hashed `overlap_sessions_for`.

- [ ] (725) The same flag in `services/ic_measure.py` still has `nargs="+"` with no `action`: refuse or handle it there as
      the recorder does (it was left out to keep job keys, so it goes with the `ic_measure` key move above).
- [ ] Every other `nargs="+"` without `action` in `services/` and `scripts/ops/`
      (`dividend_event_writer --sources`, `ops_hmm_refusal_screen`, `ops_pilot_compute_gate --units` and the bar ops
      scripts): extend or refuse a repeat.

Old text: `git show fe1ec86f3:.planning/todos/deferred/730-battery-code-key-pins-runner-overlap-sessions.md`.

## ROADMAP 187-18: split the research package and rename

Plan: `.planning/phases/187-research-core-recipe-book-selection-construction/187-18-PLAN.md`; the newer design draft
`187-18-DESIGN-DRAFT.md` in the same folder has the module map (seven modules, not the plan's three) and order. Renames
follow unified design section 15 (`signals.py` and `SignalSource` to `predictors.py`, todo 430 step 4). The glossary's
`predictor` entry names the class `Predictor`, which wins over the design's `PredictorSource`. Lead ruling 2026-12-17: not in that key-move batch, no counted test waits on it; parked, not retired. A pure move
of `runner.py` still moves the persistent and E17 hashes and re-keys every fingerprinted run once.

- [ ] Do it with the 823 rename, in the same window but never in the same commit: the split first, then the renames.
- [ ] Write `tools/check_pure_move.py` (compares `ast.dump` per top-level name, old file against new package, and fails on
      a name in both or neither); move bodies verbatim, one commit per module, every old import path still resolving.
- [ ] Retarget the tests that monkeypatch `runner` attributes to the defining submodule (a patch on a re-export does not
      reach the call site; add an assertion that each patched name is looked up there). This is the main cost and risk.
- [ ] Spec YAML keys (`signal:`, `MemberSpec.signal`) are not renamed, so no spec hash moves; replace the `SignalSource`
      glossary exemption with a dated `MemberSpec.signal` one and lower the baseline. `_RemappingUnpickler` remaps
      (module, class) pairs, not only modules; load every pickled artifact under `logs/research/`, at least one per renamed
      class.
- [ ] Parity after every commit: `tests/unit/research/test_spec_hashes_pinned.py`,
      `scripts/research/backfill_attempt_series.py --compare-all`, `tools/gate.py`, full suite. `runner.py` is about 4,100
      lines, so re-measure the draft's line map first.
