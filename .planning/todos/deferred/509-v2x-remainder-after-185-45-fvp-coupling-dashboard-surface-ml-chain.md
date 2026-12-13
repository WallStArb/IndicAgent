---
status: deferred
gate: "owner call on `shadow_registry`; lead keeps it until the first book freeze"
priority: P3
filed: 2026-10-07
source: plan 185-45 (pre-registered rules 3 and 4: candidates kept because a live surface still reads them, or found but not named)
owner: owner call on the dashboard surface and the ML batch chain; the rest is mechanical once those are decided
---

# v2.x remainder after 185-45: the `shadow_registry` owner call

Plan 185-45 removed the I8 AI stack and every v2.x service, unit, script and table with no consumer
(archive: git tag `archive/v2x-ai-stack-2026-10`). Every mechanical item of this todo is done; the
I7 residue (CI step, pre-commit check 3, `check_plugin_invariants.sh` regime-type, the trading
allowlist lines and the `scan_binary_patterns.py` entry) was deleted 2026-12-12. The history of the
closed items is in git.

## Open: owner call on `shadow_registry`

`shadow_registry` holds 36 rows of I7 plugin enrollment settings and has no code reader (its readers
were deleted in item 2). Owner call: drop it or keep it (owner-action-sheet item 8); the lead keeps it until the first book freeze (STATE.md). Until the call,
it stays in `_KEEP_TABLES` in `tests/unit/test_table_and_apr_key_readers.py`. Dropping it is one
migration plus removing that entry. `roll_events` is the other `_KEEP_TABLES` entry that cites this
todo; it waits on the futures decision, not on this call.

The stored procedure `weekly_db_maintenance` still runs `ANALYZE setup_performance` (the table was
dropped in migration 521; the procedure is unscheduled). Drop that line in the same migration.
