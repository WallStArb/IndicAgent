---
objective: O1
status: pending
priority: P3
filed: 2026-12-15
source: review 3 of todo 779 (condition of its landing)
claimable: false
---

# Gate: show that added research lines run

## What

`tools/gate.py` fails a changed line or function that no capture ran (todo 779). Added lines are printed as a count and
not judged (`tools/gate_coverage.py`), so a new branch inside a function that ran passes although no workload takes it.

## Scope

- [ ] `scripts/research/determinism/replay.py` records the lines the changed tree executes (`lines_out`).
- [ ] The gate fails an added executable line under `src/intelligence/research/` or `statistics/` that no replay ran,
      unless waived. The check takes effect one landing after it lands, since the base tree's replay tool runs the gate.
- [ ] Count as added only lines that are new, not modified lines that ran.
- [ ] Inserting or reordering positional parameters of a function whose body ran raises no need (review 4 of 779, N3):
      an unchanged positional call then binds differently.

## If it happens again

Two guards passed unit tests on hand-fed values and failed on their first live run (2026-12-02: `idle_session_timeout`
after a long `open_tf` build; the column screen's dividend yield check, fixed in 2d30e83ca). If that shape recurs, run the
pilot column screen and the first `open_tf` chunk on a small fixed name set in `tools/gate.py`. A gate for it was
designed and dropped (todo 726).

## Known gap (2026-12-13 probe)

No workload runs the 1d open-to-open branch of `panel.forward_returns` (`closes` is None): the workload panels are
intraday and take the close-exit branch. Only Arm 1's 1d record covers it.
