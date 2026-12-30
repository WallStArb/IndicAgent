---
objective: O1
status: pending
priority: P3
filed: 2026-12-19
source: owner reply to the chief on migration 689 ("yes fix it as jim.simkns and renaissance weould demand"); the chief's list of the weaknesses; lead ruling pending
claimable: false
gate: "a lead ruling on which items are worth their cost; applying migration 692 is in the 442 checklist"
---

# APR guard hardening: the weaknesses migration 689 states and does not close

Parked, not claimable until the lead rules. Migration 689 (todo 812) landed as built, a tripwire for careless writes. The owner's reply asked that its weaknesses be closed to the Simons and Renaissance standard; each needs a design, none is folded into 689.

1. Free-text `changed_by`: any writer can type `migration_999`. Options: require the label to name a migration file committed to the repository (the live audit `tools/check_apr_guard.py --live` already judges this after the fact); or write the label from a function only a migration runner calls.
2. Superuser, `session_replication_role = replica`, `ALTER TABLE ... DISABLE TRIGGER` and the `indicagent.config_history_rewrite` setting bypass the trigger. A database cannot refuse its superuser; the closing control is detection: a scheduled audit that alerts when a guarded key's history row has no committed migration, or a periodic hash of the guarded keys' current values recorded with each counted run (todo 813 records the values a run reads).
3. Keys outside the guard: `infra.*`, operational `ic_measure` keys (for example `alpha.ic.feature_block_columns`) and `threshold.bar_integrity.*` are deliberately unguarded because they move no counted result; the guard-seed test (`tests/unit/test_apr_guarded_keys.py`) pins the 247 against the code that reads them, so a new result-moving key added in code without a seed row fails CI.
4. The 135 of 254 legacy migration-labelled history rows written before the guard that name no committed migration: not judged by the audit; a one-off read could classify them.

Done when the lead rules which of these is worth its cost and each chosen one lands with a test.

## Status 2026-12-24

Landed: audit at run start (`run_spec`, `select_books`), `research/apr_guarded_values.json`, migration 690 (249 guarded
keys), the literal scan over every APR namespace. A live read-only audit shows 0 unexplained rows since the guard. Open:
apply 692 (in 442's checklist), 17 of 249 current values still unexplained (16 of 256 legacy rows), and pairing key with
value by row (not verified).

## Design and verdicts (4b7f1e, 2026-12-19; no migration; opus check found five defects in the first version, applied here)

Principle: the trigger is a tripwire against careless writes, and a database cannot refuse its superuser, so the closing control is a check at the point a counted run starts, comparing the current guarded values with what was committed. A record of the values alone detects nothing; the comparison does.

1. Free-text label and the audit that judges it. Verdict: do, in two steps. (a) Harden `tools/check_apr_guard.py`: a `migration_NNN` label counts only if that file writes the key with its value (an `INSERT INTO config_history` or `config_state` naming the key and the row's value), not merely mentions it; migration 689 lists all 247 keys in its seed, so today any row labelled `migration_689` passes for every key; a `history_backfill_NNN` label is limited to the keys that backfill touched; both regexes are anchored at the end (today `migration_689 anything` passes the trigger and the audit); a test forges `migration_689`. (b) Run the audit at the start of every counted run: `run_spec` real mode before the ledger, for every kind, and `select_books`. `scripts/ops/book_launch_check.py` reads git and committed files only and gates only ridge_multi runs, so it is the wrong place. A change to `run_spec` or `select_books` takes effect for runs certified after it lands. Cost: about 2 h each for (a) and (b), not measured. Writing the label from a runner-only function is never: every migration is applied as `postgres` with `psql -f`, so there is no caller identity to check.
2. The writer picks the row's timestamp, so a row written with a timestamp before the guard is filed as legacy and never judged. Verdict: batch. Judge by version: `config_guarded_key.guard_version` holds each key's highest version at guard time and the audit judges every row above it. It needs a migration, so it joins the migration that drops the three dead contribution keys (key-move batch plan). Until then the audit's legacy count is disclosed on every run.
3. Superuser, `session_replication_role`, `DISABLE TRIGGER` and the rewrite setting. Verdict: never block; do the comparison. The records that exist: feature keys reach the panel record through `provenance_batch.apr_hash` (`apr_hashes`), ic_measure keys the corpus `apr_hash`, the snapshot manifest the dividend dispute rule and `alpha.validation.oos_start`; `select_books` compares only `fwer` and `block_mean` against the battery record. Todo 813 adds two keys to the run record; it does not hash the guarded set and does not compare. Add: at real-mode start `run_spec` and `select_books` hash the current values of all guarded keys from `config_state` and refuse unless the hash equals a committed `research/apr_guarded_values.json` at the bind commit or a committed migration explains the difference. Both files are outside the pinned closures (to be confirmed with the closure check), so this moves no key. Cost: about 3 h, not measured.
4. Unguarded keys. Verdict: do two things, never widen further. `threshold.dividend_event.source_yield_rel_tolerance` and `threshold.dividend_event.noise_margin` are read at S0 (`snapshot.py` lines 133 to 134) and decide the dispute rule, and neither is guarded: the pinning test matches only `alpha.(selection|validation|research|ic).*` literals, so "pinned both ways" holds only inside that regex. Guard the two in the follow-up migration (owner-reserved to apply), and widen the test to any quoted dotted APR literal in research, statistics and measure with an explicit allow-list of unguarded keys (`infra.*`, `threshold.bar_integrity.*`, the operational `ic_measure` keys), so a new result-moving key fails CI. Cost: about 1.5 h plus the migration line.
5. Legacy migration-labelled rows. Verdict: classify only the ones that still matter. A legacy row that is a key's current value feeds every future run, whatever its date. Count the unexplained legacy rows whose version equals the key's current `config_state` version (a catalog-sized read, after 05:05Z); each is confirmed by hand or re-recorded in a committed migration; the rest stay disclosed by the audit's line. The counts disagree today (this todo says 135 of 254; the migration header and the tool say 129 of 244), so the count is re-taken once and used everywhere.

Not verified: the closure membership of `run_spec` and `select_books`, whether any path other than `psql -f` applies migrations, the live counts, every cost above.

## Audit hardening landed (2026-12-20), open items from three opus reviews

`tools/check_apr_guard.py` now judges a post-guard row by exact literals, migration number at or above 689, a repeat check on the number, and a missing-seed-key exit. Still open here: judge by version (guard_version) because the timestamp window and `config_guarded_key.created_at` are editable; pair key and value by VALUES row; accept a temp-table seed shape; handle backslash E strings.
