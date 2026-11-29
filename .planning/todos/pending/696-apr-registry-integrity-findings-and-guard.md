---
objective: O1
status: pending
priority: P2
filed: 2026-11-28
source: registry audit 2026-11-28 (owner question "are the registries all sound?")
claimable: false
---

# APR integrity: four findings and a standing guard

Not claimable (lead indicagent-3d, 2026-11-29): items 2, 4 and 6 landed in 0254e9c5b (migration 632) and item 3 is not a defect; item 1 waits on todo 481 and item 7 rides the re-pin batch in /home/bg/dev/indicagent-wt-repin2, so nothing can advance now. indicagent-b9's claim is released by the lead.

## What

Measured 2026-11-28 against the live database. ITR, CVR, SCH and UCR came back clean (no tag outside `tag_vocabulary`, no tag on an unknown symbol, no overlapping validity per (symbol, tag) or per (symbol, scheme), no classification code outside `classification_node`, every active instrument classified, no human ITR row expired, UCR status and `enabled` agree, every active feature concept has a `feature_vectors` column, every stored equity regime label is in its CVR namespace). APR has four findings:

1. `alpha.rates_regime.inverted_threshold` holds 0.33 while its own `config_schema` bounds are [-5, 0]. The code default in `src/intelligence/regime_signals/curve_credit.py` is also 0.33. Either the bounds or the value is wrong; it bears on todo 481 (the rates curve label's slope sign). `ConfigService.set` would refuse this value today, so the seed bypassed the bound.
2. `alpha.regime.groups.signal_tag_filter` has a `config_schema` row and no `config_state` row. It is a field inside the `alpha.regime.groups` JSON (migration 331), not a key, so the schema row is an orphan.
3. `threshold.bar_integrity.tradier_admission_min_agree_share` is read by `scripts/ops/bars/ops_d191q_arbitration.py` and is not seeded, so the script runs on its hard-coded default without a recorded value.
4. 182 of 533 `config_state` keys have no `config_history` row, against "every write is recorded in config_history". They are seeds older than that convention.

Minor: two spellings of the string type (`str` 10 keys, `string` 2 keys: `infra.alpaca.data_feed`, `alpha.validation.oos_start`).

## Scope and outcome

1. Held for todo 481 (lead ruling 2026-11-28): the sign convention decides whether the value or the bound is wrong. The guard of item 6 already refuses any new write outside [-5, 0].
2. Done (migration 632): the orphan schema row is deleted.
3. Not a defect: migration 550 retired the key with the Tradier arm on purpose and recorded that `ops_d191q_arbitration.py` resolves it to its equal default (0.9). The script itself was deleted on 2026-11-29 (lead ruling: no Tradier rows remain, so it could only refuse), which closes this item.
4. Done (migration 632): 187 history rows written (`changed_by = 'history_backfill_696'`; 186 when first measured), one per `config_state` row without a history row of its own key, version and value.
5. Skipped: one of the two `string` keys is `alpha.validation.oos_start`, pinned by the corpus `apr_hash` and write-once; `ConfigService._parse_value` treats `str` and `string` alike, so the spelling has no effect.
6. Done (migration 632): `trg_config_state_validate_insert` and `_update` (schema row, type, bounds, allowed values on every write), the deferred `trg_config_state_history_required` (the state row is its key's newest history row, same version and value), and the deferred `trg_config_schema_consistent` and `trg_config_state_removed` (schema and state rows exist together, also across a delete or rename, and the value fits the schema). `tests/integration/test_config_state_guard.py` refuses a seeded fake of each class. Migration 632 also removes `config_history`'s 1-year retention (every current value needs its history row).
7. In the re-pin batch (lead ruling 2026-11-28; `src/config/` is in `rebuild_code_key`'s closure): `ConfigService.set` takes its version past the key's newest history row and reports a guard refusal as `ConfigValidationError`; `revert_key` reads the newest row of a version; the agreement test (what `validate_value` stores, the trigger accepts) joins `tests/integration/test_config_state_guard.py`. The int, json and bool rules are todo 697's `encode_value`. This todo closes when the batch lands.

Pinned-key check (2026-11-28): `pinned_apr_keys` gives 46 keys; the only one this todo names is `alpha.validation.oos_start`, left untouched. `apr_hash` covers values only, so history rows cannot move it.

Follow-up for the lead to rank (review of migration 632): `config_history`'s primary key is `(timestamp, config_key, version)`, so a version does not name one value: 75 (key, version) pairs carry more than one row on 2026-11-28 (`alpha.regime.groups` v12 holds three values). The guard passes if any of them matches the state, and nothing refuses an UPDATE or DELETE of history. Making (key, version) unique needs a decision on the 75 pairs first.

## Done when

The four findings are fixed by recorded migrations and the guard fails on a seeded fake of each class.
