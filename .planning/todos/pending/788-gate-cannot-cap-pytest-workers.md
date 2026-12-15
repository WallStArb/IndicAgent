---
objective: O1
status: pending
priority: P3
filed: 2026-12-15
source: landing of todo 779 beside the StepM battery
claimable: false
---

# The gate cannot cap pytest workers under a heavy job

## What

`tools/gate.py` runs the unit suite with `-n auto`, and `tests/conftest.py` `pytest_xdist_auto_num_workers` returns half
the cores (12 on ubuntu1) and overrides `PYTEST_XDIST_AUTO_NUM_WORKERS` (measured: 4 set, 12 created). Under a heavy job the standing limit is `-n 4`, and the gate has no option for it.

Workaround (measured 2026-12-15, 12 workers without it, 4 with it):

    PYTEST_ADDOPTS=--maxprocesses=4 .venv/bin/python tools/gate.py

## Scope

- [ ] A `--workers` option on the gate, or the conftest hook honouring `PYTEST_XDIST_AUTO_NUM_WORKERS`.
