---
objective: O2
status: pending
priority: P3
filed: 2026-12-23
source: logs/lead/cleanup-code-1223.md (LATER list)
claimable: true
---

# Database setup script is broken and unsafe to repair in place

`scripts/infrastructure/setup/infrastructure_db_setup.sh` resolves its root to `scripts/`, finds no migrations and exits 1.
Do not only fix the path: its default target is the live database, where it would then replay every migration.

- [ ] Delete it, or rewrite it to require an explicit, empty target.
- [ ] Update `docs/development/setup.md`, `docs/operations/operations-database.md` and `docs/operations/operations-infrastructure.md` to match.
