# Agents Operations — Service Mesh, DAG Topology & Lifecycle Management

**Version:** 3.0.0 | **Status:** current | **Last Updated:** 2026-12-12

---

## Purpose

This document describes how the system of agents is managed: the service auditor that watches them, the DAG layers its report follows, the lag thresholds that define health, and the procedures for diagnosing and recovering from failures.

**Audience:** Engineers adding a new service to the mesh, or debugging startup cascade failures.

---

## Design Principles

### Why the service auditor exists

systemd restarts a crashed daemon (every non-oneshot daemon declares `Restart=always` or `on-failure`, enforced by a test; a finite unit such as `indicagent-bar-replay` declares `Restart=no` and is not judged) and kills a hung one (`WatchdogSec`). What systemd does not do is tell anyone. The `ServiceAuditor` reports: it reads systemd for every enabled daemon and exports `indicagent_service_up{unit}` and `indicagent_service_restarts{unit}` (systemd `NRestarts`), which the `ServiceDown`, `ServiceCrashLooping` and `ServiceUpAbsent` alerts read. It restarts nothing (todo 693, 2026-11-28): restarts belong to systemd, and the auditor runs as an unprivileged user.

A disabled unit (a dormant streaming daemon while no live feed exists) and a oneshot (inactive between runs by design) are not judged, so neither is ever reported down.

### Why the manifest is the single source of truth

`production/dag_manifest.yaml` is the registry of indicagent units; the auditor loads it as `_DAG_ORDER`. Two lists drift, so there is no parallel list; `tests/unit/services/test_service_auditor_registry_integrity.py` checks every entry against a real unit file.

### Why lag as well as liveness

A running process with a stalled consumer is operationally dead. For a unit with an `alert.lag.*` threshold the auditor writes a `degraded` event after `infra.service_auditor.degraded_checks` consecutive cycles above it; `ConsumerLagHigh` alerts on the lag itself.

---

## Architecture

### Service auditor cycle

```
Every infra.service_auditor.check_interval_seconds (30):
  units    = systemctl list-units --type=service 'indicagent-*'
  statuses = one systemctl show (ActiveState, SubState, UnitFileState, Type, NRestarts, Restart)
  judged   = enabled, Type != oneshot, Restart != no
  gauges   = up (active or reloading) and NRestarts per judged unit, from systemd alone
  events   = down | degraded | recovered, on transitions only
```

Every transition is written to `service_health_events` (TimescaleDB).

### Layers and agent ids

Each manifest row gives the unit, its layer (lower is upstream; the report sorts by it) and, for a daemon that exports consumer lag, its `agent_id`, the `BaseDaemon` snake_case class name. Read `production/dag_manifest.yaml`; no copy is kept here.

### Lag Thresholds (messages before DEGRADED)

Thresholds are `alert.lag.*` keys in `config_state`, loaded by `ServiceAuditor._load_lag_thresholds()` and reloaded on `alert.lag.*` config-update messages, so retuning needs no restart.

Services absent from an `alert.lag.*` key are not Kafka consumers (providers, infra sentinels, top-level services). Their health is determined solely by systemd unit state.

---

## Metrics Ports

**Corrected 2026-07-31 — this section previously described a pull/scrape model that does not
match the code.** `BaseDaemon.start()` calls `init_otel_providers(name)`
(`src/observability/otel.py`), which configures an `OTLPMetricExporter` — every daemon **pushes**
metrics via OTLP gRPC to the central OTel Collector at `OTEL_EXPORTER_OTLP_ENDPOINT`
(`http://localhost:4317` by default), not the other way around. There is no per-service scrape
port for the standard five OTel signals; init is a hard failure (raises, crashes the process) if
the collector is unreachable, so a missing collector is loud, not silent. The Collector fans
metrics out to Prometheus (`:9090` → Grafana `:3001`), traces to Tempo, and logs to Loki (see
`docs/platform/platform-observability.md`).

A small number of services additionally expose their own `METRICS_PORT`-configured HTTP endpoint
for reasons unrelated to the standard OTel signals (e.g. `config_service` on `:9005`,
`self_healer` on `:9007`) — check the service's own module docstring before assuming a numbered
port applies generally; it does not describe `BaseDaemon`'s default behavior.

---

## Data Contracts

### What the service auditor reads

- **systemd unit state:** one `systemctl show --property=Id,ActiveState,SubState,UnitFileState,Type,NRestarts,Restart <units>` per cycle (every `infra.service_auditor.check_interval_seconds`, 30).
- **Kafka consumer lag:** a Prometheus query to `http://localhost:9090/api/v1/query` for `persistence_consumer_lag_records{agent_id="<name>"}`, mapped to a unit through the manifest's `agent_id`.

### What the service auditor writes

- `service_health_events` (TimescaleDB): one row per transition (`down`, `degraded`, `recovered`).
- `indicagent_service_up{unit}`: 1 when an enabled daemon is active or reloading, else 0.
- `indicagent_service_restarts{unit}`: systemd `NRestarts`, the automatic restarts since the unit was loaded.

---

## How To Extend

### Adding a New Service to the Registry

Follow these steps in order. Missing any step means the auditor cannot monitor or restart the service.

**Step 1: Add a row to `production/dag_manifest.yaml`** with the unit, its layer (above its dependencies' layers) and, for a daemon that exports consumer lag, `agent_id`.

```yaml
- {unit: indicagent-my-new-service, layer: 8, agent_id: my_new_service}
```

**Step 2: Seed a lag threshold (if it is a Kafka consumer).** Add an `alert.lag.<name>` key in `config_state` (migration or the `/config/parameters` page) with the maximum acceptable consumer lag in messages.

**Step 3: Check the id.** `agent_id` must equal `BaseDaemon._to_snake_case(ClassName)` unless the constructor passes `name=`; the auditor uses it for both consumer lag and stall detection.

**Step 4: Create the systemd unit file.**

Copy an existing unit from `production/systemd/` that matches your service type (daemon or oneshot). Update `ExecStart`, `Description`, and `WatchdogSec`. Install it:

```bash
sudo cp production/systemd/indicagent-my-new-service.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable indicagent-my-new-service
sudo systemctl start indicagent-my-new-service
```

**Step 5: Verify OTel signals are emitting.**

After the service starts, confirm the five mandatory signals appear in Prometheus within 60 seconds:

```bash
curl -s 'http://localhost:9090/api/v1/query?query=agent_last_message_timestamp_seconds{agent_id="my_new_service"}' | jq .
```

If the gauge is missing, the auto-derived `name` (or explicit `name=` override) does not match the manifest's `agent_id`.

---

## Failure Modes & Operations

### Restarting a Stuck Service

```bash
sudo systemctl status indicagent-<name>         # check current state
sudo systemctl reset-failed indicagent-<name>   # clear FAILED state
sudo systemctl start indicagent-<name>          # start the service
```

The auditor restarts nothing; systemd's `Restart=` does. Intervene by hand when a unit has hit its start limit or has a configuration error that no restart fixes.

### Diagnosing Startup Cascade Failures

If a streaming daemon fails to start, check in layer order:

1. Is Redpanda healthy? `docker exec redpanda rpk cluster health`
2. Is TimescaleDB accepting connections? `PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -c "SELECT 1"`
3. Is `indicagent-bar-aggregator` running? `systemctl status indicagent-bar-aggregator`
4. Is the relevant Kafka topic populated? `docker exec redpanda rpk topic describe market.bars`

A consumer cannot process messages if its upstream topic is empty or the consumer group has no committed offsets.

### Log File Naming Convention

Log files follow `logs/<name>.log` — **no `_agent` suffix** (that convention was retired along
with the `BaseAgent` → `BaseDaemon` rename; see `docs/agents/agents-foundation.md`). `<name>`
defaults to `BaseDaemon._to_snake_case(ClassName)` unless the constructor passes an explicit
`name=` override. If in doubt: `ls logs/ | grep <partial_name>`.

### Oneshots: inactive between runs is correct

Timer-triggered oneshots exit when done, so `inactive (dead)` is expected and the auditor does not judge them. To verify a timer fired: `systemctl list-timers --all | grep <name>`.

### Health Check Commands

```bash
# All services at a glance
systemctl list-units --all | grep indicagent

# Consumer groups and lag
docker exec redpanda rpk group list

# Service auditor state transitions (last 20)
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent \
  -c "SELECT ts, service, event_type, reason FROM service_health_events ORDER BY ts DESC LIMIT 20"

# OTel liveness for a specific agent
curl -s 'http://localhost:9090/api/v1/query?query=agent_last_message_timestamp_seconds' | jq '.data.result[] | select(.metric.agent_id == "bar_aggregator")'
```

---

## See Also

- `docs/agents/agents-foundation.md` — BaseDaemon contract, liveness signals, OODA loop rationale
- `docs/agents/agents-writers.md` — BaseWriter and the persistence pattern
- `production/dag_manifest.yaml` (registry) and `services/service_auditor.py`; lag thresholds are `alert.lag.*`
- `docs/platform/platform-foundation.md` — infrastructure layer design
