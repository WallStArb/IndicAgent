---
objective: O1
gate: "the owner starts the service auditor (sudo)"
priority: P2
filed: 2026-11-28
source: indicagent-91, sudo operator step of 2026-11-28
claimable: false
---

# The service auditor and the feature parity auditor read deleted surfaces

Not claimable (lead indicagent-3d, 2026-11-29): the code landed in f66723c94 and the service auditor repair in 127955ee6; only the owner's sudo steps remain (owner action sheet, section 9). The stale claim of indicagent-61 (session ended) is released.

## What

Measured 2026-11-28 when the STATE operator step "restart `service_auditor`" was run:

- `indicagent-service-auditor` treats every unit in `_DAG_ORDER` that is `inactive` as dead and restarts it, including the dormant streaming daemons (bar-replay, provider-merger, bar-aggregator, bar-auditor, the DLQ writer and the rest are disabled and inactive by design while no live feed exists). Its restart attempts failed only because the unit runs as bg (`Access denied` on `systemctl start`). Its freshness check calls `check_feature_pipeline_freshness()`, which reads the deleted `intelligence_features`; the daemon stopped itself 25 s after start. It is stopped and disabled again.
- `indicagent-feature-parity-auditor` (`services/feature_parity_auditor.py`) queries `intelligence_features`, which no longer exists (`to_regclass` is NULL). Its timer is installed but disabled and has never fired.

Decided 2026-11-28 (owner question "why wouldn't we want these services?"): the service auditor stays and is repaired; the feature parity auditor is deleted.

- Done 2026-11-28: `service_auditor` is repaired and report only. It judges enabled units whose systemd `Type` is not `oneshot` and whose `Restart` is not `no` (one batched `systemctl show` per cycle, with a timeout that kills a hung child), exports `indicagent_service_up` and `indicagent_service_restarts` (systemd `NRestarts`) through `unit_snapshot_gauge` in `src/observability/metrics.py`, and writes `down`, `degraded` and `recovered` rows to `service_health_events`. It restarts nothing, publishes nothing to Kafka, writes no heartbeat, and no longer reads `intelligence_features`. Alerts: `ServiceDown` and the new `ServiceCrashLooping` aggregate `max by (unit)`; the new `ServiceUpAbsent` fires when the series is gone. `MetricsStaleByAgent` and `OTelExportFailure` were deleted: neither could ever fire (label joins on labels the gauge never had; `otel_export_validation_total` is a one-shot startup counter). APR keys `infra.service_auditor.check_interval_seconds` and `degraded_checks` (migration 629). Removed as dead: `_ONESHOT_UNITS`, `BaseDaemon._send_alert`, `topic_health_events` and `topic_health_events_dlq` with their provisioning, the restart and stall metrics and their Grafana rule and panel. A test requires `Restart=always` or `on-failure` on every daemon unit except the finite `indicagent-bar-replay`.
- Finding, deferred (lead 2026-11-28; alerting is deferred while nothing runs on a live feed): `services/alert_monitor.py` (dormant) consumes `alert.requests`, which no code produces since `_send_alert` went. No producer is built now; decide delete or producer when alerting resumes.
- Done 2026-11-28: `feature_parity_auditor` deleted (module, test, unit and timer files, its `_DAG_ORDER` entry, its two metrics, doc references). It compared the deleted v2.x `intelligence_features` with its successor; with one feature path left there is nothing to compare (a general live-versus-batch check stays deferred todo 246). It had no `alert.lag.*` key.

## Owner sudo step

The installed unit and timer outlive the repo files (owner action sheet, section 9, step 2):

```bash
sudo systemctl disable --now indicagent-feature-parity-auditor.timer indicagent-feature-parity-auditor.service
sudo rm /etc/systemd/system/indicagent-feature-parity-auditor.service /etc/systemd/system/indicagent-feature-parity-auditor.timer
sudo systemctl daemon-reload
sudo systemctl reset-failed
```

Verify: `systemctl list-unit-files 'indicagent-feature-parity*'` lists nothing.

## Done when

The service auditor runs, emits `indicagent_service_up` for every enabled unit, restarts nothing and reads no deleted table; the feature parity auditor is gone; the repo and `/etc/systemd/system` agree; STATE's operator step list no longer names `service_auditor`.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-28, P2. Code done: `service_auditor` repaired and report only (127955ee6), `feature_parity_auditor` deleted (f66723c94). Left: the owner's sudo steps (owner action sheet, section 9: start the service auditor; remove the parity unit and timer); the producer-less `alert_monitor` is a deferred finding. Not claimable (owner step only).
