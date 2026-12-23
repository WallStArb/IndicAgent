---
objective: O2
status: pending
priority: P2
filed: 2026-12-23
source: lead pages logs/lead/1m-loader-plan-1222.md and 1m-load-readiness-1222.md
claimable: false
---

# Land the 1m bar cache loader and load the 233 names

The loader is built on `wip/1m-loader-ready` (migration 694, split adjustment, loader, checks): not landed, not applied, not run.

- [ ] Rebase, settle the migration number, independent review, land.
- [ ] Apply the migration and load in a quiet window (not beside a heavy job).
- [ ] Verify the loaded rows against the archive files; splits recorded after the load rebuild the affected names.
