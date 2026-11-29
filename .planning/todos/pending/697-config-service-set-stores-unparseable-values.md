---
objective: O1
status: pending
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
