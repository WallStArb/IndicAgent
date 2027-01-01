---
paths:
  - "src/**"
  - "services/**"
  - "scripts/**"
  - "production/migrations/**"
---

# Adaptive Parameter Registry (APR)

All tunable numeric values live in `config_state` under `<domain>.<concept>.<param>`, read via `ConfigService.get(key, default=X)`. Hard-coded thresholds, weights, periods, or counts in `src/` or `services/` are an architecture violation. Spec: `docs/foundation/adaptive-parameter-registry.md`.

**Namespaces:** `threshold.*` · `weights.*` · `feature.*` · `regime.*` · `roll.*` · `ui.*` · `alpha.*` · `infra.*` · `alert.*` · `cross_asset.*` · `macro.*` (`ConfigService.OPS_PREFIXES` is authoritative). **Lifecycle:** seed → user/operator preference → ml_learned → user_override; every write is recorded in `config_history` with `changed_by` and `reason`.

**Adding a parameter:** (1) INSERT into `config_schema`, `config_history` and `config_state` in one migration transaction (the migration 632 guard refuses a state row that is not its key's newest history row; template in the APR spec, Step 1) (`value_type` is `int`, `float`, `bool`, `str`, `string` or `json`; `integer`/`text` make `ConfigService.set` raise; a JSON document read as a raw string is `str`); (2) load via `ConfigService.get()` at init; (3) remove the hard-coded constant. The description notes provenance (`[initial_estimate]`, `[conventional]`, `[rca_analysis]`, `[user_preference]`) and whether it is an ML learning target.

**Also APR:** seeds that affect output (`alpha.hmm.random_state`; warn that changing it invalidates downstream outputs), behavioral lists (JSON via `json.loads(cfg.get_sync(key, default_json))`), infrastructure constants (`infra.*`), operator-visible switches. **Exempt:** service identity, schema identifiers, statistical concept definitions (the `5` in `momentum_z_5`), derived values, mathematical constants, DAG topology, pre-registered gate constants (declared in a dated design-doc table before the run they judge, changed only by a dated amendment; an operator-tunable gate threshold invites tuning after seeing results).

**Gradient naming:** tunable calibration params use scale qualifiers (`return_fast` + `alpha.ic.lookahead.fast = 1`), not numbers; change the APR key, no migration. Spec: `docs/foundation/naming-system.md §7`.

**Migrate what you touch (owner 2026-12-31):** a non-APR numeric threshold, weight, period, or count in `src/` or `services/` is migrated when your change touches its line; a new one goes straight to the registry. Harness tools under `tools/` may keep plain constants for their own numbers; a value already in the registry is read from it. Module-level and plugin-dataclass patterns are in `docs/reference/gotchas.md`.
