---
objective: O1
status: pending
priority: P2
filed: 2026-12-01
source: the 2026-11-28 "25-name" recorder check (lead indicagent-7c, prep by indicagent-6b)
claimable: false
---

# A repeated `--symbols` flag in the sweep recorder silently drops names

## What

`services/ic_sweep_recorder.py` declares `--symbols` as `nargs="+"` with no `action`. argparse keeps only the last occurrence of a repeated flag, so `--symbols A --symbols B ... --symbols Z` measures Z alone and says nothing. The 2026-11-28 recorder check was run that way with 25 names: it measured FDML only, `batch_attempts` 0, peak 404,480 kB, and was read as a 25-name point until 2026-12-01. A silent wrong answer where a loud refusal belongs.

## Scope

1. In `_parse_args`, `--symbols` gets `action="extend"` (every occurrence adds its names), or the parser refuses a repeated flag with a message naming it. One line either way; prefer `extend` so the 25-name command form works.
2. A test: a command line with `--symbols` repeated yields every name (or the refusal), and the single-flag form is unchanged.
3. Check the other `nargs="+"` flags in `services/` and `scripts/ops/` for the same shape (grep `nargs="+"` without `action`) and fix them in the same landing.

## Boundaries

`services/ic_sweep_recorder.py` is in the recorder closure and frozen from dry run A to the end of the sweep record, so this lands in the post-sweep re-pin batch (todo 723), not before. Build it ahead on a `wip/` branch only.

## Done when

- The flag keeps every repeated occurrence or refuses it, with the test, on main after the sweep record has ended.
- Every other `nargs="+"` flag found by scope 3 is either safe or fixed.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-01, P2, not claimable (lead indicagent-7c, from the recorder memory check prep): `--symbols` in `services/ic_sweep_recorder.py` is `nargs="+"` with no `action`, so a repeated flag keeps only the last occurrence and drops every other name silently (the 2026-11-28 "25-name" check measured FDML alone). One-line fix (`action="extend"` or refuse) with a test; the recorder is frozen until the sweep record ends, so it rides the post-sweep batch (723).
