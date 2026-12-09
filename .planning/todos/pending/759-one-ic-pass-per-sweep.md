---
objective: O1
status: pending
priority: P3
filed: 2026-12-09
source: carried item of todo 723, lead 3e 2026-12-09 (from the 2026-12-05 planning review, indicagent-3b)
claimable: false
claimable_after: the scope-all pin (it moves ic_measure job keys; no key move before it)
---

# One IC pass per sweep: record the per-session series once and derive the measure's outputs

## What

`services/ic_measure.py` and `services/ic_sweep_recorder.py` both rebuild the panels and call the same `session_rank_ic`; the measure keeps only `feature_ic_scores` and the recorder keeps the per-session series as counted attempts. Measured on 1d: 5.1 h for the measure and about 3.3 h for the record; the intraday records are about 89 h. Record the series once and derive the measure's outputs (proposer, term structure, monitoring) from them.

## Done when

- A design note and a proof that the derived scores equal the measured ones (bit-identical on a tf that fits).
- One panel build and one IC pass serve both the record and the measure; the job keys move and are recorded; independent review.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-09, P3, not claimable until after the pin: one IC pass per sweep; record the per-session series once and derive the measure's outputs from it (5.1 h measure plus 3.3 h record on 1d, about 89 h on the intraday records). Needs a design and a bit-identity proof. Carried from todo 723.
