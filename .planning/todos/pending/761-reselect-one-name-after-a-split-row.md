---
objective: O1
status: pending
priority: P3
filed: 2026-12-09
source: lead 3e 2026-12-09 (SITM, the third operator split-row route after SNDK and VIXM; harness retro candidate, a failure shape seen twice)
claimable: false
claimable_after: the scope-all pin (it edits scripts/ops, not a pinned closure, but the pilot is waiting on the SITM route)
---

# One CLI to reselect a single name after an operator split row

## What

After an operator split row (`--apply-rows`), the 1d derivation is a CLI (`bar_derivation --stage daily --apply`), but re-selecting canonical 5m for one name has no CLI. SNDK needed a hand-written copy of `ops_source_policy.write_and_reselect` (about one session with its review); SITM (2026-12-09) needs the same again. Add `--reselect-name SYMBOL --timeframes ...` to the owning tool, built on `write_and_reselect`, with the `ops_selection_gate --compare --symbols` check as its exit condition and a refusal while a corpus run or ic_measure is live.

## Done when

- The CLI exists with a test on a fixture name (split row, then reselect, then compare passes).
- The operator route in todo 649's runbook names it instead of "write a script".
- Independent review (it writes canonical bars).

## Prediction

The next split row needs no hand-written script and takes under 30 minutes end to end.

## Progress

2026-12-10 (0f, build-ahead on wip/0f-761-r1210, not landed): `ops_source_policy --reselect-name SYMBOL --valid-from D [--timeframes ...] [--apply]` built on `reselect_series` (dry run by default, live-writer refusal, unknown-symbol refusal, gate exit code); tests in `tests/unit/scripts/test_ops_source_policy.py`; step 7 runbook names it. Open: independent review, landing after the freeze, then close this todo.
