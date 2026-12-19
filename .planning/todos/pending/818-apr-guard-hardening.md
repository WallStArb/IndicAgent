---
objective: O1
status: pending
priority: P3
filed: 2026-12-19
source: owner reply to the chief on migration 689 ("yes fix it as jim.simkns and renaissance weould demand"); the chief's list of the weaknesses; lead ruling pending
claimable: false
---

# APR guard hardening: the weaknesses migration 689 states and does not close

Parked, not claimable until the lead rules. Migration 689 (todo 812) landed as built, a tripwire for careless writes. The owner's reply asked that its weaknesses be closed to the Simons and Renaissance standard; each needs a design, none is folded into 689.

1. Free-text `changed_by`: any writer can type `migration_999`. Options: require the label to name a migration file committed to the repository (the live audit `tools/check_apr_guard.py --live` already judges this after the fact); or write the label from a function only a migration runner calls.
2. Superuser, `session_replication_role = replica`, `ALTER TABLE ... DISABLE TRIGGER` and the `indicagent.config_history_rewrite` setting bypass the trigger. A database cannot refuse its superuser; the closing control is detection: a scheduled audit that alerts when a guarded key's history row has no committed migration, or a periodic hash of the guarded keys' current values recorded with each counted run (todo 813 records the values a run reads).
3. Keys outside the guard: `infra.*`, operational `ic_measure` keys (for example `alpha.ic.feature_block_columns`) and `threshold.bar_integrity.*` are deliberately unguarded because they move no counted result; the guard-seed test (`tests/unit/test_apr_guarded_keys.py`) pins the 247 against the code that reads them, so a new result-moving key added in code without a seed row fails CI.
4. The 135 of 254 legacy migration-labelled history rows written before the guard that name no committed migration: not judged by the audit; a one-off read could classify them.

Done when the lead rules which of these is worth its cost and each chosen one lands with a test.
