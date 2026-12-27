---
status: pending
objective: O3
priority: P3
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
  reads them by the prefix in `alpha.regime.groups`. Kept in `_KEEP_KEYS`. They retire with that code under
  [858](858-macro-and-sector-regime-layer.md), and the 789 item below with them.
- Both tables kept (`_KEEP_TABLES`); nothing was dropped.
- The frozen lists are empty and their machinery is deleted.
- `ic_math.SharpeWindowConfig` has no constructor in the repo, so its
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

## Status 2026-12-24

- 676 is applied after the 442 read (lead ruling); all 34 keys are still in `config_state`. Its earlier holds (select_books,
  trim-last, 746 replays) are met or lapsed. 691 (3 keys) also waits for the read, by its header.
- 672: `ohlcv_revision_load_id_fkey` is still `ON DELETE CASCADE`.
- 531: `remediation_ledger` and `market_data_5m` no longer exist, so drop them from that item; `integrity_monitor`,
  `dlq_events` and `instrument_metadata` still need glossary entries or a rename; verify then drop
  `parity_certification_state` (one-way, owner).

## Merged from todo 789: `alpha.commodity_regime.ts_proxy_threshold`

Migration 320 seeds it, the live database has no row in `config_state`, `config_schema` or `config_history`, and
`src/intelligence/regime_signals/commodity_momentum_ts.py:115` falls back to a hardcoded 0.25 (APR violation). The
commodity group is listed in `alpha.regime.groups`, so the key is used.

1. Find why the live row is absent (reset, retirement, or a migration never applied).
2. Re-seed it by a new migration and read it without a default (a missing key fails loudly); retire key and literal only
   if the group is found unused.
3. Remove the `.get(..., 0.25)` fallback; add a test that the signal refuses a missing threshold. Check the import closure
   of any pinned run first.
