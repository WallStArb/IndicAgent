# Alerting runbook

**Version:** 3.0
**Status:** current
**Last Updated:** 2026-12-12

First actions for the alerts that need more than the rule's own description. The full list, by
group, is in `docs/operations/operations-observability.md`; the rules are in
`production/alertmanager-rules.yml`. No alert reaches a receiver; they are read on the dashboards,
the Prometheus alerts page and in the lead's heartbeat (`tools/harness_signals.py --lead-idle`).

## Critical alerts

### ServiceDown, ServiceCrashLooping, ServiceUpAbsent

```bash
systemctl status indicagent-<service>
tail -n 50 logs/<service>.log
journalctl -u indicagent-<service> -n 50
```

Fix the cause, then `sudo systemctl restart indicagent-<service>`. The service auditor is
report-only and restarts nothing. `ServiceUpAbsent` means the auditor, the exporter of
`indicagent_service_up`, is not running.

### APIHealthDown

```bash
systemctl status indicagent-api
psql -U postgres -h localhost -d indicagent -c "SELECT 1"
journalctl -u indicagent-api -n 50
curl http://localhost:8000/health/database
```

Fix the database first if it is down, then restart `indicagent-api`.

### DIMM overheating: `DimmTemperatureCritical` (above 100 C for 1 minute) and `DimmTemperatureHigh` (above 90 C for 2 minutes, warning)

**Symptoms:**
- `node_hwmon_temp_celsius` of an spd5118 chip (DIMM sensor, chips `i2c_2_2_0050` and `i2c_2_2_0051`) above the threshold; rated max 55 C, critical limit 85 C, normal heavy load 80 to 88 C
- 2026-11-23: a 16-worker battery block drove the sensors to 117 C and a counted run died with corrupted memory

**Delivery (2026-11-23):** no receiver delivers. The Alertmanager `default` receiver is a no-op (`production/alertmanager.yml`) and the Grafana contact points carry placeholder webhook and chat ids, so these alerts show only at `localhost:9090/alerts` and in the Alertmanager UI until the owner supplies credentials.

**Diagnosis:**
```bash
sensors | grep -A3 spd5118
curl -sG localhost:9090/api/v1/query --data-urlencode 'query=node_hwmon_temp_celsius{chip=~"i2c_2_2_005.*"}'
```

**Resolution:** stop or reduce the running research workers, check case airflow, and treat results of a run that held the critical state as untrustworthy until a memory test passes (`memtester`).

Rules are in group `dimm_temperature` of `production/alertmanager-rules.yml`, tested by `production/alertmanager-rules.dimm.test.yml`:
```bash
cd production && docker run --rm -v "$PWD":/p -w /p --entrypoint promtool prom/prometheus:v3.16.0 \
  test rules alertmanager-rules.dimm.test.yml
```

---

## Warning alerts

### Run resource: `RunOomKilled`, `RunLeftoverProcesses`, `RunKilledWithoutOom` (todo 681)

**Symptoms:**
- A finished run left the kernel OOM killer's mark (`oom_kill` above 0), processes still running in its scope, or an exit code of 137 or 143 with no OOM kill

**Diagnosis:** the series come from `tools/run_resource.sh` (node_exporter textfile, one file per workload and stage, overwritten by the next run of it). Each rule alerts for one hour after the run's `run_resource_end_timestamp_seconds`, so a stale file never alerts twice. The launcher status line and the Operations dashboard row "Run resources" show the peak, swap peak and exit code. A kill of the whole scope (systemd-oomd, `cgroup.kill`) also kills the emitter, writes no file and fires nothing.

**Resolution:** leftover processes are the orphaned-worker case in `docs/reference/gotchas.md`; kill them and confirm zero remain. After an OOM kill read the host memory budget before relaunching. Rules are in group `run_resource` of `production/alertmanager-rules.yml`, tested by `production/alertmanager-rules.run_resource.test.yml` (same promtool command as the DIMM rules).

### DIMM sensor missing: `DimmSensorMissing` (fewer than two spd5118 chips with a temperature reading for 10 minutes)

**Symptoms:**
- The two DIMM overheating alerts above cannot fire: node_exporter's hwmon collector or the spd5118 driver stopped publishing

**Diagnosis:**
```bash
sensors | grep -A3 spd5118
docker logs indicagent-node-exporter --tail 20
curl -s localhost:9100/metrics | grep 'node_hwmon_chip_names.*spd5118'
```

### WatchdogSuppressionSpike

A daemon withholds `sd_notify` pings because it has been idle longer than its limit
(`src/core/agent/base.py`). Check its log and its input before restarting it.

### DLQQuarantineSpike, DLQActivity

```bash
psql -U postgres -h localhost -d indicagent -c \
  "SELECT agent, source_topic, error_type, count(*) FROM dlq_events WHERE quarantined GROUP BY 1, 2, 3"
```

Fix the cause named by `error_type` and `error_message` (schema change, bad input, constraint).
The DLQ writer unit is disabled, so quarantined rows are not replayed on their own.

### ConsumerLagHigh

```bash
docker exec redpanda rpk group list
docker exec redpanda rpk group describe <group>
.venv/bin/python scripts/ops/db_contention.py   # long foreign queries
```

### OneshotJobFailed, NightlyCaptureMissed

```bash
systemctl list-timers --all | grep indicagent
journalctl -u indicagent-<job> -n 100
tail -n 100 logs/<job>.log
```

While `logs/corpus_rerun_quiesce.json` exists the blocking timers are held on purpose: do not start
their jobs by hand.

## Changing an alert rule

1. Edit `production/alertmanager-rules.yml`, and this file if the rule needs a procedure.
2. `tools/check_alert_rules.sh`
3. Reload Prometheus: `curl -X POST localhost:9090/-/reload` (a container created before 2026-11-14
   keeps single-file mounts; recreate it once with `cd production && docker compose up -d prometheus`).
4. Check every rule loaded, by name and count: `curl http://localhost:9090/api/v1/rules`
