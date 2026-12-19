---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: opus registry table-or-file review (2026-12-19, `logs/lead/registry-table-vs-file-review-1219.md`)
claimable: false
---

# bar_kind explicit precedence field

Parked, not claimable until the lead rules. Timing: after the 442 counted read (`src/intelligence/bars/selection.py` is in the persistent closure).

Selection uses the CVR `sort_order` as bar precedence (lowest wins within a vendor) while the column is documented as display order. Change: an explicit precedence field for `bar_kind`, read by `selection.py` and `services/ohlcv_ingress_contract.py`, and `sort_order` back to display only. Done when selection reads the new field, the ordering is unchanged for today's 22 codes (a test pins it) and the doc is updated.
