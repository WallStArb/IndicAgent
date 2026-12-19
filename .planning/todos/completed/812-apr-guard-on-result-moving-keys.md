---
objective: O1
status: completed
completed: 2026-12-19
priority: P2
filed: 2026-12-19
source: opus registry table-or-file review (2026-12-19, `logs/lead/registry-table-vs-file-review-1219.md`)
---

# APR guard on result-moving keys

Parked, not claimable until the lead rules. Timing: now (a migration only; the review did not verify that no pinned closure is touched). It is a migration, so it needs an independent review and its own go before it is applied.

APR stays a table (`docs/foundation/adaptive-parameter-registry.md`, "Storage decision"). Real gap: some `config_history` rows were written directly with no diff and no review. Change: a list table of guarded keys (the roughly 255 keys that move results) and a trigger that refuses a non-migration write to them, with no new `config_schema` column (`ConfigSchemaEntry(**row)` and `config_schema.py` are in the persistent closure). First check the design against the migration 632 guard (`production/migrations/632_apr_integrity_guard.sql`: value validation and the history-required trigger) for conflict and overlap; the review left that unverified. Done when the list table, trigger and a test that the list matches the keys the code reads are landed and an independent review is clear.

## Landed 2026-12-19 (4b7f1e)

Migration `production/migrations/689_apr_guarded_keys.sql` applied live with `ON_ERROR_STOP` (247 guarded keys, trigger `trg_config_history_guarded_writer` on `config_history`). Owner confirmation via the chief, 2026-12-19 (the chief did not give a clock time; the chief's turn ended at 17:27 host time): first reply "yes if its what jim simons would demand" (exact, relayed second-hand by the lead and confirmed by the chief, who marked it conditional and ambiguous and went back to the owner); second reply after the chief described the step in plain terms (247 keys, a `config_history` trigger needing a migration label with a reason or the rewrite bypass, a tripwire not a boundary, a superuser can bypass, a free-text label, `infra.*` not covered, two opus reviews, a rolled-back dry run, undo by dropping trigger, table and function): "yes fix it as jim.simkns and renaissance weould demand". The chief read "yes" as confirming the step as described and "fix it" as a direction to close the listed weaknesses; sequencing was left to the lead and this session, so 689 applied as built (a tripwire now) and the hardening is todo 818, not folded in.

Live checks: `tools/check_apr_guard.py --live` exit 0 ("0 history rows on guarded keys since the guard; 0 not explained", disclosure 135 of 254 legacy migration-labelled rows not judged); in a rolled-back transaction a guarded write by `someone` is refused, one by `migration_689` with a reason passes, and an unguarded `infra.*` key write passes. Undo: `DROP TRIGGER trg_config_history_guarded_writer ON config_history; DROP FUNCTION fn_config_history_guarded_writer(); DROP TABLE config_guarded_key;`.
