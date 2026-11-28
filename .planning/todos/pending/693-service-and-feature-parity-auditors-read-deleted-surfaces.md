---
objective: O1
status: pending
priority: P2
filed: 2026-11-28
source: indicagent-91, sudo operator step of 2026-11-28
---

# The service auditor and the feature parity auditor read deleted surfaces

## What

Measured 2026-11-28 when the STATE operator step "restart `service_auditor`" was run:

- `indicagent-service-auditor` treats every unit in `_DAG_ORDER` that is `inactive` as dead and restarts it, including the dormant streaming daemons (bar-replay, provider-merger, bar-aggregator, bar-auditor, the DLQ writer and the rest are disabled and inactive by design while no live feed exists). Its restart attempts failed only because the unit runs as bg (`Access denied` on `systemctl start`). Its freshness check calls `check_feature_pipeline_freshness()`, which reads the deleted `intelligence_features`; the daemon stopped itself 25 s after start. It is stopped and disabled again.
- `indicagent-feature-parity-auditor` (`services/feature_parity_auditor.py`) queries `intelligence_features`, which no longer exists (`to_regclass` is NULL). Its timer is installed but disabled and has never fired.

Decided 2026-11-28 (owner question "why wouldn't we want these services?"): the service auditor stays and is repaired; the feature parity auditor is deleted.

- Keep `service_auditor`: it is the only writer of `indicagent_service_up` (`SERVICE_UP_GAUGE`, `services/service_auditor.py`), which `ServiceDown`, the OTel export check and the stale-daemon rule in `production/alertmanager-rules.yml` read. With the unit stopped, Prometheus has no `indicagent_service_up` series, so all three rules are silently unable to fire. Repair: judge only enabled units (a disabled dormant daemon is neither down nor restarted), report and never restart, move the freshness check to `feature_vectors`, keep emitting the gauge; then re-enable the unit. `_DAG_ORDER` and `_AGENT_ID_TO_UNIT` stay where they are.
- Delete `feature_parity_auditor`: it compared the deleted v2.x `intelligence_features` with its successor; with one feature path left there is nothing to compare. Deleting it updates `_DAG_ORDER`, `_AGENT_ID_TO_UNIT`, its `alert.lag.*` APR key, `production/systemd/`, the installed unit and timer (sudo) and every reference (repo-wide grep, vulture, `tools/lint_env_check.sh`).

## Done when

The service auditor runs, emits `indicagent_service_up` for every enabled unit, restarts nothing and reads no deleted table; the feature parity auditor is gone; the repo and `/etc/systemd/system` agree; STATE's operator step list no longer names `service_auditor`.
