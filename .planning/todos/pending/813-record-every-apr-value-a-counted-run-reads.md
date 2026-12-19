---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: opus registry table-or-file review (2026-12-19, `logs/lead/registry-table-vs-file-review-1219.md`)
claimable: false
---

# Record every APR value a counted run reads

Parked, not claimable until the lead rules. Timing: key-move batch (`runner.py` is hashed whole in the persistent closure, so the edit waits).

Gap: `ContributionConfig` is read from APR and not visibly recorded with a run; `seed`, `samples` and `cluster_corr` look unused (unverified). Change: record every APR value a counted run reads in the run record, contribution settings first, and delete any key that is unused. Done when a counted run carries every APR value it read and a test pins the list. Reference: `docs/foundation/adaptive-parameter-registry.md`, "Storage decision".
