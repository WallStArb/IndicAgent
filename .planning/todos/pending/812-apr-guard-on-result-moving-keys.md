---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: opus registry table-or-file review (2026-12-19, `logs/lead/registry-table-vs-file-review-1219.md`)
claimable: false
---

# APR guard on result-moving keys

Parked, not claimable until the lead rules. Timing: now (a migration only; the review did not verify that no pinned closure is touched). It is a migration, so it needs an independent review and its own go before it is applied.

APR stays a table (`docs/foundation/adaptive-parameter-registry.md`, "Storage decision"). Real gap: some `config_history` rows were written directly with no diff and no review. Change: a list table of guarded keys (the roughly 255 keys that move results) and a trigger that refuses a non-migration write to them, with no new `config_schema` column (`ConfigSchemaEntry(**row)` and `config_schema.py` are in the persistent closure). First check the design against the migration 632 guard (`production/migrations/632_apr_integrity_guard.sql`: value validation and the history-required trigger) for conflict and overlap; the review left that unverified. Done when the list table, trigger and a test that the list matches the keys the code reads are landed and an independent review is clear.
