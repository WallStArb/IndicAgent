---
status: pending
objective: O3
priority: P2
filed: 2026-12-13
source: owner approved ("yes cleanup", relayed by the watch session 2026-12-13)
claimable: true
claimed_by: indicagent-4b7f1e
claimed_at: 2026-12-14T09:18:34+00:00
---

# Retire the frozen unread APR keys and tables

`tests/unit/test_table_and_apr_key_readers.py` holds lists frozen on 2026-10-06 of tables and APR keys that nothing
reads (about 52 keys and 2 tables on main at filing). Shrink them.

For each name, before retiring it: check for a dynamically built name (prefix or f-string reads, JSON lists of key
names, `get_sync` with a variable), a reader outside `src/` and `services/` (dashboard, Grafana, alert rules, scripts),
and planned work that names it (todos, plans). Keep and say why, or retire by migration and drop it from the frozen list.

Run between heavy runs. A one-way drop (a table with rows, or anything not rebuildable) needs the owner's confirmation in
the lead's session; this approval does not give it.

## Done when

Every frozen entry is either retired or has a written reason to stay, and the lists are correspondingly shorter.
