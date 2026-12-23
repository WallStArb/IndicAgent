# Observability — Metrics, Traces, Logs & Dashboards

**Version:** 3.0
**Last Updated:** 2026-12-12
**Status:** current

---

## Purpose

Unified OTel-based observability: metrics, traces, and logs flow through a central Collector to Prometheus, Tempo, and Loki. Single pane of glass via Grafana dashboards.

---

## Architecture

IndicAgent uses a unified OTel Collector pipeline — services push all telemetry (metrics, traces, logs) via OTLP gRPC to the Collector, which fans out to the appropriate backend. There are no per-service HTTP scrape endpoints.

```
Services (all)
  │
  ├── metrics (OTLP push, every 15s)  ─┐
  ├── traces  (OTLP push, batched)    ─┼─→  OTel Collector :4317
  └── logs    (OTLP push, every 5s)   ─┘         │
                                            ┌─────┼──────┐
                                            ▼     ▼      ▼
                                        Prometheus Tempo  Loki
                                        exporter  traces  logs
                                        :8889
                                            │
                                      Prometheus :9090
                                      (scrapes :8889 every 15s)
                                            │
                                       Grafana :3001
                                   (Prometheus + Tempo + Loki)
```

**Key design decisions:**
- **Push-only** — `otel.py` initializes a `MeterProvider` with `PeriodicExportingMetricReader` (15s interval) and a `TracerProvider` with `BatchSpanProcessor`, both exporting via OTLP gRPC to `localhost:4317`. Services never open HTTP `/metrics` endpoints.
- **Single Prometheus scrape target** — Prometheus only scrapes the Collector's `:8889` Prometheus exporter. All service metrics flow through one path.
- **Failure behaviour**: metrics are a hard failure (`init_otel_providers()` raises `OTelInitError` when the Collector is unreachable, so the service crashes and systemd restarts it; `OTEL_VALIDATION_DISABLED=1` skips the startup export check). Only tracing degrades to a warning.
- **`deployment.environment` tagged at Collector** — the Collector's `resource` processor injects `INDICAGENT_ENV`, so dev/prod metrics are tagged centrally.

## Component Stack

| Component | Port | Purpose |
|-----------|------|---------|
| OTel Collector | `:4317` (gRPC), `:4318` (HTTP), `:8889` (Prometheus) | Central telemetry hub |
| Prometheus | `:9090` | Scrapes Collector `:8889` only; evaluates alert rules |
| Grafana | `:3001` | Dashboards — datasources: Prometheus, Tempo, Loki |
| Loki | `:3100` | Log aggregation (receives from OTel Collector) |
| Tempo | internal only | Distributed traces (receives from OTel Collector) |
| Alertmanager | `:9093` | Alert routing — receives from Prometheus |

---

## Initialization

```python
from src.observability.otel import init_otel_providers
from src.observability.log_bridge import setup_otlp_logging

# Called automatically by BaseDaemon at start; manual call only needed in non-daemon entry points
init_otel_providers(service_name="my-service")   # metrics + traces
setup_otlp_logging(service_name="my-service")    # OTLP log bridge (additive to file logging)
```

`setup_otlp_logging` is additive — structlog still writes to `logs/<service>.log` first; the OTLP bridge forwards to Loki on a best-effort basis.

---

## Metrics

### Creating Metrics

```python
from src.observability.metrics import counter, point_gauge

# Create instruments (module-level, avoid duplicate registration)
my_counter = counter("my_metric", "Documentation")
my_counter.add(1, {"label_key": "value"})

my_gauge = point_gauge("my_gauge", "Documentation")
my_gauge.set(value, {"label_key": "value"})
```

Services do not start a `/metrics` HTTP server. All metrics are pushed via OTLP gRPC to the OTel Collector (`:4317`).

Most instruments are declared in `src/observability/metrics.py`; `src/core/agent/base_writer.py`
adds per-writer ones, and a few services declare their own. Every metric an alert rule, a
dashboard or a Prometheus query in code asks for must be declared in src/, services/ or
scripts/ under the series name the exporter publishes (a counter's `_total`, a histogram's
`_bucket`/`_sum`/`_count`): `tests/unit/observability/test_alert_and_dashboard_metric_refs.py`
enforces it.

### Daemon health signals

Every `BaseDaemon` emits `agent_last_message_timestamp_seconds` (liveness), `agent_crash_total`, `agent_dlq_total`, `watchdog_notify_total` and `watchdog_notify_suppressed_total` (alive but idle past its limit). The label is `agent_id`, except `agent_crash_total`, which uses `agent`. `persistence_consumer_lag_records` is a writer's unflushed buffer depth, not Kafka offset lag.

### Persistence Agent Metrics

| Metric | Type | Labels | Purpose |
|--------|------|--------|---------|
| `persistence_consumer_lag_records` | Gauge | **agent_id** | Unflushed buffer depth |

**Important:** The `agent_id` label (not `agent` or `name`) is the canonical label for persistence metrics.

---

## Traces (Tempo)

Spans flow: service → OTel Collector → Tempo. Query in Grafana via the Tempo datasource.

Use `observed_span()`; it records ERROR status and the exception on raise. `BaseDaemon` sets
`self.tracer` (`src/core/agent/base.py`).

```python
from src.observability.spans import observed_span

async with observed_span("derive_daily", batch_size=len(rows)):
    ...
```

---

## Logs (Loki)

Three layers, in order of reliability:

1. **File** (`logs/<service>.log`) — always on, primary source for debugging
2. **Loki** (via `log_bridge.py`) — best-effort OTLP push, queryable in Grafana
3. **journald** — only captures `print()` output, not structlog

### Viewing Logs

```bash
# Structured logs (primary)
tail -f logs/<service>.log

# journald (print() only)
journalctl -u indicagent-<service> -f

# Loki (via Grafana)
# Open Grafana :3001, switch to Loki datasource
```

---

## Grafana Dashboards

**Grafana URL:** http://localhost:3001

Dashboards are JSON files in `production/grafana/dashboards/`, provisioned by
`production/grafana/provisioning/dashboards/dashboards.yml` (mounted at `/etc/grafana/dashboards`,
re-read every 30 s).

- `operations.json` (IndicAgent Operations): service health and enabled daemons, data completeness,
  time since the last aggregator bar, errors and DLQ, consumer lag, open gap windows, bar
  reconciliation findings and completeness share (D7), standby backup, run resources, DIMM
  temperature and MemAvailable, oneshot jobs, split feed auditor.
- `pipeline-health.json`: streaming-path latency, throughput, HTF bars emitted and consumer lag.

---

## Alerts

Prometheus rules are in `production/alertmanager-rules.yml`, by group:

| Group | Rules |
|---|---|
| `system_health` | MemoryAvailableCritical, MemoryAvailableWarning, DiskSpaceCritical, DiskSpaceWarning |
| `postgres_health` | DeadTupleRatioHigh, PostgresConnectionsHigh, TimescaleCompressionJobFailed, CompressionCoverageGap |
| `indicagent_pipeline` | ServiceDown, ServiceUpAbsent, ServiceCrashLooping, ConsumerLagHigh |
| `phase83-observability` | PipelineP95LatencyRegression, DLQActivity |
| `phase108_self_healing` | DLQQuarantineSpike, OneshotJobFailed, NightlyCaptureMissed, SplitFeedAuditorMissed, SplitFeedAuditorFinding, DataCaptureBehind, DataCaptureCoverageLow, APIHealthDown, WatchdogSuppressionSpike |
| `dimm_temperature` | DimmTemperatureHigh, DimmTemperatureCritical, DimmSensorMissing |
| `run_resource` | RunOomKilled, RunLeftoverProcesses, RunKilledWithoutOom |
| `standby_backup` | StandbyBaseBackupStale, StandbyMirrorStale, StandbyWalArchiveDown, StandbyUnitFailed, StandbyProbeBlind, StandbyDiskSpaceWarning, StandbyDiskSpaceCritical, StandbyDiskSpaceUnknown, StandbyWalArchiveStale |

Grafana has its own rules for the bar data layer
(`production/grafana/provisioning/alerting/alert-rules.yml`). No alert reaches a receiver (owner
2026-12-05, `owner-action-sheet.md` item 3); they are read on the dashboards and the Prometheus
alerts page.

---

## Troubleshooting

### Dashboard Not Loading

```bash
# Check Grafana logs
docker logs indicagent-grafana --tail 50

# Check provisioning file syntax
cat production/grafana/provisioning/dashboards/dashboards.yml

# Verify dashboard JSON is valid
jq . production/grafana/dashboards/pipeline-health.json

# Check dashboard is mounted
docker exec indicagent-grafana ls /etc/grafana/dashboards/
```

### Queries Return No Data

```bash
# Check Prometheus is scraping
curl -s http://localhost:9090/api/v1/targets | jq

# Verify metric exists
curl -s 'http://localhost:9090/api/v1/query?query=up' | jq

# Check metric name and labels
curl -s 'http://localhost:9090/api/v1/label/__name__/values' | jq | grep <metric>

# Test query in Prometheus UI
# Open http://localhost:9090 and run query
```

### Dashboard Shows Stale Data

```bash
# Check Prometheus is receiving OTel data
docker logs indicagent-otel-collector --tail 20

# Check service is emitting
curl -s 'http://localhost:9090/api/v1/query?query=agent_last_message_timestamp_seconds' | jq

# Verify OTel flush is happening
grep flush logs/<service>_agent.log
```

---

## See Also

- **Infrastructure:** `docs/operations/operations-infrastructure.md` — Docker, systemd
- **Database:** `docs/operations/operations-database.md` — TimescaleDB operations
- **Prometheus queries:** https://promql.io/
- **Grafana docs:** https://grafana.com/docs/
