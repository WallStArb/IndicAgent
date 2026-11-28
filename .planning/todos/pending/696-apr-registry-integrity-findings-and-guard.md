---
objective: O1
status: pending
priority: P2
filed: 2026-11-28
source: registry audit 2026-11-28 (owner question "are the registries all sound?")
claimable: true
claimed_by: indicagent-61
claimed_at: 2026-11-28T18:10:35+00:00
---

# APR integrity: four findings and a standing guard

## What

Measured 2026-11-28 against the live database. ITR, CVR, SCH and UCR came back clean (no tag outside `tag_vocabulary`, no tag on an unknown symbol, no overlapping validity per (symbol, tag) or per (symbol, scheme), no classification code outside `classification_node`, every active instrument classified, no human ITR row expired, UCR status and `enabled` agree, every active feature concept has a `feature_vectors` column, every stored equity regime label is in its CVR namespace). APR has four findings:

1. `alpha.rates_regime.inverted_threshold` holds 0.33 while its own `config_schema` bounds are [-5, 0]. The code default in `src/intelligence/regime_signals/curve_credit.py` is also 0.33. Either the bounds or the value is wrong; it bears on todo 481 (the rates curve label's slope sign). `ConfigService.set` would refuse this value today, so the seed bypassed the bound.
2. `alpha.regime.groups.signal_tag_filter` has a `config_schema` row and no `config_state` row. It is a field inside the `alpha.regime.groups` JSON (migration 331), not a key, so the schema row is an orphan.
3. `threshold.bar_integrity.tradier_admission_min_agree_share` is read by `scripts/ops/bars/ops_d191q_arbitration.py` and is not seeded, so the script runs on its hard-coded default without a recorded value.
4. 182 of 533 `config_state` keys have no `config_history` row, against "every write is recorded in config_history". They are seeds older than that convention.

Minor: two spellings of the string type (`str` 10 keys, `string` 2 keys: `infra.alpaca.data_feed`, `alpha.validation.oos_start`).

## Scope

1. Decide item 1 with todo 481 (the sign convention decides which side is wrong); fix by migration with a `config_history` row and the reason.
2. Delete the orphan schema row of item 2 by migration.
3. Item 3: seed the key with the value the script uses, or delete the read if the Tradier path is retired (check the vendor matrix first).
4. Item 4: one migration writes a `config_history` row for each key without one, `changed_by = 'history_backfill_696'`, value = the current value, reason stating the seed predates the convention (no invented timestamps: use the migration's own time).
5. Normalize `string` to `str` if `ConfigService` treats them alike (check first).
6. Guard (mechanize): an integration test, or a check in an existing auditor, that fails when a `config_state` value is outside its schema bounds or does not parse as its `value_type`, when a schema row has no state row or the reverse, or when a state key has no history row. `tests/unit/test_table_and_apr_key_readers.py` already covers key readers; this covers values.

## Done when

The four findings are fixed by recorded migrations and the guard fails on a seeded fake of each class.
