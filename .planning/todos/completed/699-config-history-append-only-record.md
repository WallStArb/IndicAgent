---
objective: O1
status: completed
priority: P2
filed: 2026-11-28
source: review of migration 632 (todo 696); lead indicagent-9b ruling 2026-11-28
claimable: true
---

# config_history becomes the append-only APR record

## What

`config_history`'s primary key is `(timestamp, config_key, version)`, so a version did not name one value, and nothing refused an UPDATE or DELETE of the record. Measured 2026-11-28 on the live database (698 rows): 74 (key, version) pairs held more than one row (the review counted 75 before todo 696's backfill), and one key's versions fell back in time.

| Class | Pairs | Rows | Cause | Ruling |
|---|---|---|---|---|
| Identical duplicates (value, changed_by, reason; seconds to minutes apart) | 69 (63 of 2 rows, 6 of 3) | 75 extra | A seed migration re-applied: migrations 132, 196, 214, 223, 260, 261, 266, 267, 268, 324, 350 and 376 guarded their `config_state` INSERT with ON CONFLICT DO NOTHING, but not their `config_history` INSERT, whose `NOW()` timestamp is in the key | Collapse to the first row (75 rows deleted) |
| Later note at an unchanged value | 4 | 8 | Migrations 265, 274, 311 and 404 recorded a description fix or a retirement at the version they found | Both rows stay (two events); the later is renumbered |
| Conflict: different values under one version | 1 | 3 | `alpha.regime.groups` v12: gsd-executor-172-07 wrote v11 and v12 without moving the state row's version, then migrations 331 and 331_amend took v12 from the stale state row | All kept, renumbered |
| Version falls back in time | 1 key | 1 | `infra.ic.max_unrouted_symbols`: claude-session-428fc597 wrote version 1 after version 13 (2026-09-17) | Renumbered |

The baseline regenerator did not cause any (its seed dumps load into indicagent_test only).

## Outcome (migration 633, applied live)

1. Identical duplicates collapsed: 75 rows deleted, 698 to 623.
2. Renumbered: 11 rows over 6 keys. Within a key, rows in timestamp order take max(own version, previous new version + 1). A rising key is untouched. Each moved row's reason ends with "[renumbered from vN, todo 699]"; timestamp, value and changed_by never change. Compressed chunks refuse an UPDATE of `version`, so a renumbered row is copied, deleted and inserted back. Nothing whose value differs is deleted.
3. `config_state` follows its key's newest history row: 5 state versions moved (`alpha.regime.groups` 13 to 15, `infra.ic.max_unrouted_symbols` 14 to 15, `feature.hmm.n_components` 3 to 4, `alpha.ic.cross_sectional_bootstrap_threads.5m` 2 to 3, `infra.ibkr.venue_fallback.store_bars` 1 to 2). No value changed; `apr_hash` reads values only. `config_outbox` keeps its versions (transport).
4. Guard:
   - `trg_config_history_version_rises` (BEFORE INSERT): a new row's version is above every version of its key; a per-key transaction advisory lock serializes concurrent writers, including two first writes with no state row to lock.
   - `trg_config_history_append_only` (BEFORE UPDATE OR DELETE) and `trg_config_history_no_truncate`: refused unless the transaction sets `SET LOCAL indicagent.config_history_rewrite = '<todo id>'`.
   - Reads are untouched; compressing and decompressing a chunk passes (tested).
   - Bypass justification: correcting the record itself, as this migration does, must rewrite rows, and it should be a reviewed migration naming its todo. Nothing else needs a rewrite: a key is retired by deleting state and schema and keeping history (migration 632), tests and the baseline restore only insert. SET LOCAL ends with the transaction. The guard catches mistakes, not a determined superuser (a chunk-level TRUNCATE or drop_chunks bypasses it; disclosed in the migration header).
5. `tests/integration/test_config_history_append_only.py` covers each refusal, the bypass scope, compression, and the invariant (one row per version, rising with time). The ic_measure integration teardown retires its seeded keys in one transaction (state and schema), which the 632 guard requires.

No code in `rebuild_code_key`'s closure changed. `ConfigService.set` writes above the key's newest version wherever a state row exists (on main state + 1, which the 632 guard keeps newest). For a retired key (history kept, no state row) `set` cannot write anyway (it needs a schema row, and the 632 guard keeps schema and state together); a re-seed is a migration, and the re-pin batch's `set` already takes max of state and history + 1.

Migration 632's header "Reverse" note (DELETE the backfill rows) now needs the bypass.
