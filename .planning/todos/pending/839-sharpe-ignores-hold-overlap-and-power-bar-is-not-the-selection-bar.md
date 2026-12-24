---
objective: O1
status: pending
priority: P1
filed: 2026-12-23
source: architecture review 2026-12-23, verified against code (logs/lead/review-claims-verify-1223.md)
claimable: false
---

# Sharpe ignores the hold overlap; the power gate is not at the selection bar

Both are true in code and neither moves the 442 run or selection. The code edits move pinned keys, so they wait for the 442 read.

- [ ] Before any confirmation span or test date is planned (phase 188): plan years from `t * sqrt(252 / n_sessions)`, never from `annualized_sharpe` or `resolution_years_80pct_power` (`timing.py`, `timing_persistence.py`, `evidence.py`). The stored Sharpe can be up to about 2.2 times too high at a five-session hold, so years to confirm up to about 5 times too short; the API and dashboard show it.
- [ ] After the read: overlap-correct the reported Sharpe.
- [ ] In the same year estimate, use half the measured Sharpe as the evidence framework asks; today the years use the full
      figure.
- [ ] After the read, by ledger entry: the power gate tests at 0.05/30 (about z 2.94) while selection is near z 4.
