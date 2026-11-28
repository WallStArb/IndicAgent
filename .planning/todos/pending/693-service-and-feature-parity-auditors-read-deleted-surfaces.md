---
objective: O1
status: pending
priority: P3
filed: 2026-11-28
source: indicagent-91, sudo operator step of 2026-11-28
---

# The service auditor and the feature parity auditor read deleted surfaces

## What

Measured 2026-11-28 when the STATE operator step "restart `service_auditor`" was run:

- `indicagent-service-auditor` treats every unit in `_DAG_ORDER` that is `inactive` as dead and restarts it, including the dormant streaming daemons (bar-replay, provider-merger, bar-aggregator, bar-auditor, the DLQ writer and the rest are disabled and inactive by design while no live feed exists). Its restart attempts failed only because the unit runs as bg (`Access denied` on `systemctl start`). Its freshness check calls `check_feature_pipeline_freshness()`, which reads the deleted `intelligence_features`; the daemon stopped itself 25 s after start. It is stopped and disabled again.
- `indicagent-feature-parity-auditor` (`services/feature_parity_auditor.py`) queries `intelligence_features`, which no longer exists (`to_regclass` is NULL). Its timer is installed but disabled and has never fired.

Musk step 2 first: delete both, unless a reader of their output exists. If the meta-monitor role is kept, it judges only enabled units and skips the dormant streaming set, and its freshness check reads `feature_vectors`. Deleting a unit updates `_DAG_ORDER`, `_AGENT_ID_TO_UNIT`, the `alert.lag.*` APR keys, `production/systemd/`, the installed copies (sudo) and every reference (repo-wide grep, vulture, `tools/lint_env_check.sh`).

## Done when

Neither unit can start a dormant daemon or read a deleted table; the repo and `/etc/systemd/system` agree; STATE's operator step list no longer names `service_auditor`.
