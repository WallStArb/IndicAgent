---
objective: O1
status: completed
priority: P1
filed: 2026-11-28
source: lead indicagent-9b, 2026-11-28 (a set of alpha.ic_measure.horizons stored a Python repr)
claimable: false
---

# ConfigService.set stores values their type cannot parse back

Not claimable (lead indicagent-3d, 2026-11-29): the fix is built in /home/bg/dev/indicagent-wt-697 and lands only inside the re-pin batch (its modules are in `rebuild_code_key`'s closure), after the 1d IC measure. indicagent-b9's claim is released by the lead.

## What

`ConfigService.set` (`src/config/config_service.py`) stored `str(value)`. A Python dict for a `json` key landed as its repr (`{'5m': [6, 12, 39], ...}`), which `json.loads` cannot read; the cache parse after the commit then raised, so the bad row was already durable. `validate_value` accepted any value for `json`. The same hole let a bool reach an `int` or `float` key (`str(True)` is `True`, which `int()` cannot read) and let NaN pass every range check.

Measured 2026-11-28 against the live database: every current `config_state` row parses as its type (19 json, 11 bool, 350 int, 143 float). `config_history` holds three json versions that do not parse, all since overwritten: `infra.pilot_gate.names` v2 (2026-11-26 00:06Z), `alpha.regime.coverage_auditor.known_exceptions` v3 (2026-11-26 14:56Z), `alpha.ic_measure.horizons` v2 (2026-11-28 18:04Z). Three hits in three days, so it is mechanized, not documented. `ConfigService.set` is the only code path that writes `config_state` (migrations seed directly; todo 696 owns the stored-value guard).

## Scope

1. One `encode_value(value, value_type) -> str` in `src/config/config_schema.py`: json non-str values are encoded with compact separators; a json str must parse and is stored unchanged (no double encoding); int refuses bools and non-integers; float refuses bools, NaN and infinity; bool takes a bool or true/false/1/0; str keys take a str. A refusal raises `ValueError`.
2. `validate_value` judges the type through `encode_value`; `ConfigService.set` stores its output in `config_history`, `config_state` and `config_outbox`, so the string validated is the string stored.
3. Unit tests: every type's accepted and refused values, the round trip, and `set` with a fake pool (a dict is stored as JSON in all three tables; a repr string is refused before any write).

## Boundary

`src/config/config_service.py` and `config_schema.py` are in `rebuild_code_key`'s import closure, so the fix moves the code key and lands only inside a re-pin batch, never beside a run that adopts units at the current key.

## Done when

The fix is on main inside a re-pin batch, the suite passes, and an independent review converged.

## Closed 2026-11-28 (indicagent-b9)

`encode_value(value, value_type)` in `src/config/config_schema.py` is the one place a value becomes its stored string: json non-str values are encoded compactly (NaN refused), a json str must parse (NaN and Infinity constants refused) and is stored unchanged; int refuses bools and non-integers; float refuses bools, NaN, infinity and overflow and stores `repr(number)`; bool stores lowercase; str keys take a str. `validate_value` judges the type through it and returns the string on `ValidationResult.encoded`, which `ConfigService.set` stores in `config_history`, `config_state` and `config_outbox`, so the string validated is the string stored. A revert to one of the three repr versions is refused before any write.

Replay of all 493 `config_history` rows through the new encoder (independent reviewer, read only): the three repr versions are refused; 42 float values would be stored in canonical form on a re-set (`10` as `10.0`, `0.000001` as `1e-06`), none changing value; every reader found casts before use, and `repro_frozen` reads APR from the frozen snapshot, not live `config_state`. The second decoder is retired in the same todo (lead ruling 2026-11-28): see the follow-up below.

Gates: unit suite exit 0, ruff, black, glossary, `tools/lint_env_check.sh` exit 0; independent review converged in two rounds. In the code key closure: alone this commit moves `rebuild_code_key` from 487f4ab434df to 6e56c4bb4ca8; combined with a re-pin batch the key is computed after combining.

## Follow-up 2026-11-28 (indicagent-b9, lead ruling): one decoder

`decode_value(text, value_type)` beside `encode_value` in `src/config/config_schema.py` is the one typed reader: `ConfigService` (its `_parse_value` method is deleted), the batch loader `load_config_service_sync` (`services/batch_support/db.py`) and the Kafka consumer (`ConfigConsumerMixin._parse_config_value`, deleted) all call it. Text its type cannot parse raises `ValueError`, never falls back to the raw string; bool follows the writer's rule (`true`/`false`/`1`/`0` in any case; the writer stores only `true` or `false`, so raw-text readers that compare to `true` stay right); float refuses NaN and infinity; json refuses the NaN and Infinity constants; an unknown value type raises.

Behaviour changes, each measured against the live database (none fires on current `config_state` or on any `config_history` bool row):
- Consumer: a bool `yes` was true; it now fails to parse. A value that does not parse was cached as the raw string; it now goes to the existing `parse_failed` path (`CONFIG_STALE_TOTAL{reason="parse_failed"}`, a warning) and the last good value stays cached. An unknown `value_type` was read as a string; it now fails the same way. A missing value is still None.
- `ConfigService.get`/`get_all` and the batch loader: a bool outside the four forms read as false and now raises; a stored NaN or infinite float or a NaN json constant now raises. These are loud at load time by design; `encode_value` keeps any of them from being written through `set`.
- Consumer users: `BaseDaemon.get_config` readers (`services/service_auditor.py` reads two int/float keys) see no change for valid values.

Not covered (fresh review 2026-11-28, left to the lead to rank): readers that cast raw `config_value` text themselves, outside `decode_value`: `load_apr_dict_async` with `cfg()` (`services/batch_support/db.py`, `services/batch_support/config.py`), `services/batch_support/write_session.py`, `services/complete_bar_gate.py`, `services/cross_sectional_regime_model.py`, `scripts/ops/bars/ops_bar_nightly.py`, `scripts/ops/bars/ops_bar_load.py`, `scripts/ops/alpha/ops_dependence_length_diagnostic.py`. None misreads today's data (537 `config_state` rows decode, 0 fail). Three pending `config_outbox` rows carry the repr values; if the publisher runs, the consumer now counts them as `parse_failed`.
