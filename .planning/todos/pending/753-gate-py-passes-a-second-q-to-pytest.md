---
objective: O3
status: pending
priority: P3
filed: 2026-12-06
source: wt-gateq cleanup triage, lead 1f ruling 2026-12-06
claimable: false
---

# gate.py passes a second -q to pytest, so its logs end without the summary line

## What

`tools/gate.py` passes `-q` on the unit step (line 157) and the integration step (line 206) on top of the `-q` in pytest.ini's addopts. Two `-q` hide the summary line, so a step's log cannot be judged by its last line, against the rule to judge a run by its summary or exit code. The fix is written on `origin/wip/gate-summary-line` (commits 4c1638ff8 and f1be08176: no step passes a second `-q`, and the test holds every pytest step); it does not cherry-pick onto main alone because its `tests/unit/tools/test_gate.py` change rests on the todo 656 stack.

## Scope

- [ ] Remove `-q` from both pytest steps in `tools/gate.py`.
- [ ] `tests/unit/tools/test_gate.py` holds that no pytest step carries a second `-q` and that a step running `.venv/bin/pytest` directly counts as a pytest step.

## Gates

- Not claimable until a worker is free (lead ruling); a harness change passes the Done-Coding SOP and an independent review.
- Land it with todo 656 if that stack lands first, otherwise rebase the two commits onto main.

## Done when

`tools/gate.py` unit and integration logs end with pytest's summary line, and the test fails if a step adds a second `-q`.
