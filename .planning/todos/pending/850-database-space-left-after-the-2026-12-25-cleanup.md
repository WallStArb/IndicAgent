---
objective: O1
status: pending
priority: P2
filed: 2026-12-25
source: owner cleanup request 2026-12-25 07:36 EST; inventory by 7ad43e (`logs/lead/cleanup-inventory-1225.md`)
claimable: false
---

# Database space left after the 2026-12-25 cleanup

Done 2026-12-25: empty indexes on compressed chunks rebuilt (database 222 to 211 GB), caches and four landed
worktrees removed. `feature_vectors` stays uncompressed: a pilot shrank two chunks by only about 17% (about 5 GB
over the table), and a compressed chunk makes `bulk_load` refuse the later rebuild.

- [ ] 11 GB of relation files with no `pg_class` entry (111 files, the large sets written 2026-11-12 19:41). Find the
      cause, then reclaim by a designed procedure with a backup first. Never delete by hand on a running cluster.
- [ ] `integrity_monitor` (1.7 GB) has no compression: a reviewed migration adds it.
- [ ] After the wide tape pull is verified ([830](830-tape-outputs-integrity-pass-before-the-archive-plan-ends.md)):
      delete the superseded narrow tapes (41 GB). Lossless zstd of the tapes stays with todo 737.
- [ ] After the 442 read: its rerun logs and masks (about 4 GB).
