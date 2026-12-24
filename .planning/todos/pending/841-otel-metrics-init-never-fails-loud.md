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
