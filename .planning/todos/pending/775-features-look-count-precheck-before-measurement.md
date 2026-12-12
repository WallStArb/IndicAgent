---
objective: O1
status: pending
priority: P1
filed: 2026-12-12
source: speed plan draft 2026-12-12 (logs/lead/speed-plan-draft-1212.md, git-ignored; figures below are copied from it and were not re-measured)
claimable: false
---

# Refuse a wrong --features increment before measuring

## End state

`ic_sweep_launch.sh --check` refuses a `--features` record whose declared n_looks differs from the derived new looks, in seconds. Today the launcher skips `sweep_nlooks_judge` with `--features`, so a mismatch shows only after the measurement.

## Scope

- [ ] Land `sweep_nlooks --exclude-recorded` from `origin/wip/incr-looks-1212` (4cf9cc4c1)
- [ ] The launcher derives the new looks for a `--features` record and judges the declared count
- [ ] A test: a wrong increment is refused by `--check`

## Gates

Done-Coding SOP with independent review (launcher and counting). Lands between runs.

## Expected hours saved

3.3 h per mismatch avoided (one of two records so far hit one).

## Risk

Strengthens ledger-before-read; the ledger entry is still pushed by the lead before the read.

## Owner ruling

None.

## Signal and check date

Zero count refusals after a measurement. Check 2026-12-19.
