---
objective: O1
status: pending
priority: P3
filed: 2026-12-09
source: carried item of todo 723, lead 3e 2026-12-09 (workers ruling 2026-12-05, indicagent-3b, lead 45)
claimable: false
claimable_after: the scope-all pin (it moves ic_measure job keys; no key move before it)
---

# Launcher pins for ops-tunable APR keys read the schema bounds, not a literal

## What

The launchers' `apr_value_gate` pin is the defect class: a ruled APR value cannot reach a pinned literal. `infra.feature_factory.workers` was raised to 8 and both launchers would have refused the pilot and the stage. For any key that is an ops tunable rather than a pre-registered constant, replace the literal with a schema-bounds read (`apr_int` already bounds through `config_schema`). Workers is done (d1ee0d8b8: the launchers gate the ruled count 8); the class is the rest.

## Done when

- Every ops-tunable key the launchers pin is read through its `config_schema` bounds, with a test per launcher.
- Pre-registered gate constants stay literal (exempt).
