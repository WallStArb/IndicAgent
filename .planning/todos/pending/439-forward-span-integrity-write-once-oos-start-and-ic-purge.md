---
status: pending
objective: O1
priority: P0
filed: 2026-09-26
source: adopted unified design (todo 436), sections 11 and 12.2; Fable review items 1 and 8
---

# Forward-span integrity: make oos_start write-once and purge IC targets that cross it

## What

1. `snapshot.py` refuses research reads past `alpha.validation.oos_start`, but the key is a mutable
   APR value: one config write silently reopens the forward span. Add a DB trigger refusing updates
   to that key (a migration; commit it in the same breath as applying it).
2. `ic_engine` bounds rows by `bar_ts <= training_window_end`, so the forward returns of the last
   bars reach past the vintage end by up to the horizon. Purge IC rows whose target window ends at
   or after `oos_start`, and fix the bound. Lands with the next planned ic_engine recompute (phase
   186), never mid-run.
3. Record the 7 looks in `.planning/gate_look_log.jsonl` against the forward span in the ledger's
   disclosure section, as E18 requires.

## Done when

The trigger is live and tested, the IC bound excludes targets crossing `oos_start`, and the looks
are disclosed.

## Phase 186 ownership note (2026-09-27, plan-phase)

Part 2 (the IC purge) is owned by phase 186: plan 186-20 purges rows whose target window ends at
or after `oos_start` and 186-28 keeps the whole-table bound at zero after the fresh run. Parts 1
(the write-once trigger migration on `alpha.validation.oos_start`) and 3 (disclosure of the 7
forward-span looks) are deliberately NOT owned by phase 186 (checker-confirmed 2026-09-27); this
todo stays pending after 186 lands and needs a named owner - an early phase 187 plan is the
natural home for the trigger migration.

## Progress 2026-10-26

- Part 1 DONE: migration 506 (`trg_config_state_oos_start_write_once` on config_state) refuses
  UPDATE and DELETE of the key, ConfigService's upsert and a rename onto it, and
  `trg_config_state_no_truncate` refuses TRUNCATE config_state; a first INSERT stays allowed. Applied live and verified in rolled-back transactions (four refusals, other keys
  still update; value unchanged at 2025-12-24T05:15:00Z version 2). Tests:
  `tests/unit/test_oos_start_write_once_migration_contract.py`,
  `tests/integration/test_oos_start_write_once.py`.
- Part 3 DONE: the seven forward-span looks are disclosed in the ledger's section 5 with their
  run timestamps and gate ids; the eighth log row (todo 445) is in-sample.
- Part 2 stays with phase 186 (plans 186-20 and 186-28), per the ownership note above; this todo
  closes when those land.

## Raised to P0 (lead ruling, triage 2026-12-13)

Part 2 is a possible forward-span leak: 1d bars stamp 00:00Z and `oos_start` is 05:15Z, so the 2025-12-24 session is read in-sample. Needs a lead ruling, then a session-date bound.

## Ruling 2026-12-13 (lead, owner veto reserved)

Leak confirmed on the `ic_measure` path: one return in every 1d series of vintage_1 (runs 0380ad27 and 8432096a). Ledger 2026-12-13b holds the scope, the
no-re-record ruling and the trim-last check declared before results. Open: the date-floor bound (wip/439-oos-date-bound,
lands once 8432096a is not resumable), the trim-last check after `select_books`, `snapshot.py:1188` and the
`targets.py` docstring (after todo 746).

## 2026-12-13: session-date bound (wip/439-oos-date-bound)

`ic_measure.parse_oos` returns 00:00 UTC of the oos_start date, and the D-19 step uses it. Until
it lands, the measure path admits the 2025-12-24 session: 1d targets exit at its open.

Ledger 2026-12-14c supersedes the earlier ruling on record 8432096a and on the 1d rows ending
2025-12-24 00:00Z: both are archived, deleted and re-recorded from a head that contains this bound
(acceptance check: ledger 2026-12-14d).

Pins: corpus_rerun's apr_hash hashes the raw APR value and does not move. Identity snapshots and
sweep spec blobs now record 2025-12-24T00:00:00Z, so `ic_sweep_recheck.py` run from a tree with
this change refuses a record made before it.

Still open for after todo 746: `research/snapshot.py` accepts an end up to the instant (the specs
pass the date, so nothing reads past it today).
