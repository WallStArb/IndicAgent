---
objective: O4
status: pending
priority: P2
filed: 2026-12-23
source: opus review of todo 826's folder deletions
---

# `init_otel_providers` never raises when the collector is unreachable

`src/observability/otel.py` documents metrics as a hard failure (`OTelInitError`, so systemd restarts the
service), but nothing raises it: against a closed port the export logs "Failed to export" and the call
returns after about 7 s. A dead collector leaves every service running with no metrics and no alert
from the service itself.

Done when: the startup export check raises (checking the flush result and the exporter's outcome), with
a test against a closed port, or the docstring and `docs/operations/operations-observability.md` say
degradation is intended and a collector-down alert exists.

The nearest alert cannot tell either: `indicagent-service-auditor` is disabled, so `ServiceDown` cannot fire (deferred
693; turning it on needs the owner's sudo, action sheet 9).

- [ ] 2026-12-30 review of `wip/841-otel` (7e8395ab5): with a dead collector init takes about 15 s to raise, and
      `indicagent-compression-auditor.service` (restart 10 s, five starts in 300 s) then stops retrying. Relax its start limit
      (`StartLimitIntervalSec=0`, as the service auditor) in the same landing; restart the auditor in a window where every
      `otel.py` importer is quiet.
- [ ] 2026-12-31 review of the Redpanda watchdog's removal: nothing alerts on a hung Redpanda. Its healthcheck only marks the
      container unhealthy, Prometheus does not scrape it, and `ConsumerLagHigh` reads a consumer metric. Add the alert before
      any live service depends on the broker (no consumer group exists today).
