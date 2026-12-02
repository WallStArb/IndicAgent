# Real-panel gate for launcher, column-screen and open_tf diffs

**Status:** design only (lead indicagent-e2 ruling 2026-12-02); build after the counted sweep launches (todo 726).
**Source:** harness retro 2026-12-02, todo 685.

## Problem

Two guards passed their unit tests on hand-fed values and failed on the first live run, each costing hours of heavy slot: dry run A (2026-11-29, `idle_session_timeout` after a 9.5 h `open_tf` panel build, todo 704) and the pilot of run 3b16402a (2026-12-01, the column screen's dividend_yield guard compared stored rows with bars; fixed in 2d30e83ca). `scripts/ops/guarded_run_common.sh` is the top escaped-defect hotspot (7 escaped, `tools/code_health.py` 2026-12-02). The pilot is the first live run of a re-pin batch's gate code; a gate should be the first.

## Rule

`tools/gate.py` runs one real-panel step when the diff touches any of: `scripts/ops/corpus_pilot.sh`, `scripts/ops/guarded_run_common.sh`, `scripts/ops/corpus_stage_launch.sh`, the column screen (the module `services/corpus_rerun.py` calls for G1 to G3), `services/corpus_pilot_sample.py`, or `open_tf` and `build_target_panels` in `services/ic_measure.py`. The step runs the pilot's column screen and the first symbol chunk of `open_tf` on a fixed 25-name set, read-only, against the live database. It fails the gate on a refusal, a raise or a budget breach; it never skips silently.

## The 25-name set

- Source: current `universe_membership` members at the pinned seam date, 1d scope, the stage 2 point-in-time liquidity rule (never a name chosen or dropped on returns, history shape or a previous failure; instrument onboarding SOP).
- Order: the pilot's own pre-registered rule (`pilot_sample`: at least `PILOT_MIN_BARS` tradeable bars, `sha256(symbol + gate id)`), taken from the first 25 instead of 65, with the gate id a constant string so the set is the same for every diff. A name leaves the set only through a written data-quality rule (todo 512), never because it made the gate red.
- The set is recomputed when the pin moves and its hash printed in the step log, so a changed set is visible.

## Runtime and resource budget

Budget to be measured before the build, not guessed: the 25-name recorder check (todo 725) and the 1d panel build (about 17 min for the full universe since 701) bound it. Target: 15 min wall and under 4 GiB RSS for 25 names. The step runs under the guarded launcher with the host thermal cap on and one worker. A breach fails the step with the measured numbers; the budget lives in APR (`infra.gate.real_panel.*`, seeded by migration), not in code.

## Heavy slot

The step takes the heavy-job slot (`scripts/ops/heavy_jobs.txt`; one heavy job at a time). When the slot is held (a corpus run, a sweep, a battery) the gate waits up to a stated limit, then fails with "heavy slot busy: <holder>", not skips. A launcher fix therefore waits for the slot, which is the point: that is when it can break a live run. Docs-only and test-only diffs never reach the step.

## Where gate.py invokes it

`build_steps` in `tools/gate.py` adds the step after `lint_env_check` and before the full suite, so a lint red stops it early. `classify` gets the path list above. The step's result is one more entry in `logs/gate/<stamp>_<head>/result.json`. The module that implements it is a script under `scripts/ops/`, not code under `src/`.

## Gates and prediction

- Build gates: Done-Coding SOP; independent review; a planted failing case (the 3b16402a dividend_yield defect replayed at the commit before 2d30e83ca) must turn the step red.
- Signal it should move: live-only failures of a pilot or dry run per re-pin (two in five days; target 0) and `fixes <sha>` commits on `scripts/ops/` files. Check 2026-12-27; revert if neither moves.

## Not in scope

The corpus run itself, the recorder, anything in a pin closure. The step reads; it writes no stored row and holds no run's hold.
