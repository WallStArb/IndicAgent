---
objective: O1
status: completed
priority: P1
filed: 2026-11-29
source: lead indicagent-3d, 2026-11-29 (follow-up to todo 697: one decoder, every reader)
claimable: false
---

# Every reader of a stored APR value decodes it by its schema type

Not claimable: built and committed on the re-pin batch in `/home/bg/dev/indicagent-wt-repin2` (head 976a52935, `rebuild_code_key` 150d22633f3c), and lands with that batch after the 1d IC measure (lead ruling 2026-11-29). It cannot land on main first: every reader it converts calls `decode_value`, which exists only on the batch (todo 697, `src/config/config_schema.py`, a closure file).

## What

An APR value is text in `config_state`; its type is `config_schema.value_type`. About 30 modules outside `src/config` read `config_value` and cast the text themselves (`float(row[0])`, `json.loads`, `== "true"`, `config_value::int`), each by its own rule, so a reader can disagree with the writer (`encode_value`, todo 697) and with every other reader.

## Scope

1. `src/config/apr_read.py`: `read_apr`, `read_apr_value`, their async siblings and `apr_int` select (key, value, value_type) and decode through `decode_value`; every raw reader in `services/`, `src/` and `scripts/` moves onto it.
2. `load_apr_dict_async` returns decoded values; `cfg()` returns them, lets the schema decide int or float, and raises TypeError on any other kind mismatch with the default.
3. Guards: `tests/unit/test_apr_read_boundary.py` (no new raw reader) and `tests/unit/test_apr_cfg_defaults.py` (every `cfg()` default matches its key's schema type, from the migrations).
4. Migration 634 retires `alpha.regime.equity_model_enabled` (unread since the IC engine was deleted in phase 186); applied at the batch push, after the IC measure.

## Done when

The batch is on main, migration 634 is applied, the suite passes, and the ledger line drafted in todo 692 names the final key. Built 2026-11-29: suite exit 0, `repro_frozen` bit-identical, independent review converged in two passes. Landing steps: `HANDOFF-repin-batch.md` in the batch worktree.

## Landed 2026-11-30 (re-pin batch, e0055dd4b)

The batch is on main (`apr_read.py`'s one typed read path, the guards against a raw reader and a mistyped `cfg()` default; lint fix f5354cc0b narrows `apr_int` by isinstance, which moved `rebuild_code_key` to 24513ef6740e). Migration 634 is applied live (state rows for `alpha.regime.equity_model_enabled` are gone, 4 history rows kept). The suite passed on the batch head (exit 0), `repro_frozen` was bit-identical, and the ledger line drafted in todo 692 names the final key (24513ef6740e; appended as ledger 2026-11-30a). Independent review converged in two passes on 2026-11-29.
