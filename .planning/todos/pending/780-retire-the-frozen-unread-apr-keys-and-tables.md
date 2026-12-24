---
status: pending
objective: O3
priority: P2
filed: 2026-12-13
source: owner approved ("yes cleanup", relayed by the watch session 2026-12-13)
claimable: false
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

## Result (2026-12-13, indicagent-4b7f1e)

- 34 keys retired by `production/migrations/676_retire_unread_apr_keys.sql`. HOLD: apply only after
  select_books, the trim-last check and the 746 capture and replays (lead ruling 2026-12-13).
- 17 `alpha.{equity,rates,commodity,fx}_regime.*` keys are live: `cross_sectional_regime_model`
  reads them by the prefix in `alpha.regime.groups`. Kept in `_KEEP_KEYS`.
- Both tables kept (`_KEEP_TABLES`); nothing was dropped.
- The frozen lists are empty and their machinery is deleted.
- Seen, not changed: `alpha.commodity_regime.ts_proxy_threshold` has no `config_state` row, so the
  code default 0.25 applies; `ic_math.SharpeWindowConfig` has no constructor in the repo, so its
  windowed-Sharpe function may be dead (research code, needs the determinism proof to touch).

## Merged from todo 531 (2026-12-23): 531: Schema relations with live readers and no glossary entry: gloss, rename, or drop

drop table; gloss `integrity_monitor`, `dlq_events`, `remediation_ledger`, `instrument_metadata`; `market_data_5m` = D-191-H

Full text: `git show 204020db2:.planning/todos/pending/531-schema-names-without-glossary-entries-rename-or-gloss.md`.

## Merged from todo 672 (2026-12-23): ohlcv_revision.load_id cascades on delete of an ohlcv_load row

NOT VALID then VALIDATE, quiet window

Full text: `git show 204020db2:.planning/todos/pending/672-ohlcv-revision-load-fk-cascade-to-restrict.md`.

## Merged from todo 813 (2026-12-23): Record every APR value a counted run reads

apply 691 after the read; check the `apr_guarded_keys` test list at apply

Full text: `git show 204020db2:.planning/todos/pending/813-record-every-apr-value-a-counted-run-reads.md`.
