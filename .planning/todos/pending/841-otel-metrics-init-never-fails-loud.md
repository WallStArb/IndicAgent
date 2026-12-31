---
objective: O4
status: pending
priority: P2
filed: 2026-12-23
source: opus review of todo 826's folder deletions
---

# A dead collector, broker or auditor is loud

Absorbs 693.

## What it gets us

A service that cannot export metrics fails instead of running blind, and a down daemon or a hung Redpanda raises an
alert. Rules only: the owner declined outward notices (2026-12-31).

## Done when

A closed port raises in a test, and a hung Redpanda has an alert rule.

## Order and gates

- `wip/841-otel` holds the code (head 4bafaef4f, this host only; origin holds the older 7e8395ab5). It lands when no
  `backfill_feature_factory` or `ic_measure` run is pinned or resumable. `otel.py` is also imported by the always-on
  compression auditor and the timer jobs, so plan the window with a restart of that service. The branch was reviewed on
  2026-12-30 at 7e8395ab5; the later commits have no recorded review, and the full suite is owed. Its todo 849 list is on
  main.
- The service auditor start needs the owner's sudo.

## The export failure

`src/observability/otel.py` documents metrics as a hard failure (`OTelInitError`, so systemd restarts the service), but
on main nothing raises it: against a closed port the export logs "Failed to export" and the call returns after about
7 s. A dead collector leaves every service running with no metrics and no alert from the service itself.

- [ ] Done when: the startup export check raises (checking the flush result and the exporter's outcome), with a test
      against a closed port, or the docstring and `docs/operations/operations-observability.md` say degradation is
      intended and a collector-down alert exists.
- [ ] 2026-12-30 review: with a dead collector init takes about 15 s to raise, and
      `indicagent-compression-auditor.service` (restart 10 s, five starts in 300 s) then stops retrying. Relax its start
      limit (`StartLimitIntervalSec=0`, as the service auditor) in the same landing; restart the auditor in a window
      where every `otel.py` importer is quiet. The branch carries the unit change (e0c8aa29f); main does not.
- [ ] 2026-12-31 review of the Redpanda watchdog's removal: nothing alerts on a hung Redpanda. Its healthcheck only
      marks the container unhealthy, Prometheus does not scrape it, and `ConsumerLagHigh` reads a consumer metric. Add
      the alert before any live service depends on the broker (no consumer group exists today).

Old text: `git show fe1ec86f3:.planning/todos/pending/841-otel-metrics-init-never-fails-loud.md`.

## From 693: start the service auditor

The collector alert cannot fire either: `indicagent-service-auditor` is disabled on the host, so `ServiceDown` cannot
fire. The repair is on main (127955ee6: report only, restarts nothing, reads no deleted table), and the feature parity
auditor is deleted (f66723c94); its unit and timer are gone from systemd (`/etc/systemd/system` holds none,
`is-enabled` says not-found). Owner action sheet section 9 has the remaining sudo step.

- [ ] Done when: The service auditor runs, emits `indicagent_service_up` for every enabled unit, restarts nothing and
      reads no deleted table; the feature parity auditor is gone; the repo and `/etc/systemd/system` agree; STATE's
      operator step list no longer names `service_auditor`.
- [ ] Finding, deferred (lead 2026-11-28; alerting is deferred while nothing runs on a live feed):
      `services/alert_monitor.py` (dormant) consumes `alert.requests`, which no code produces since `_send_alert` went.
      No producer is built now; decide delete or producer when alerting resumes.

Old text: `git show fe1ec86f3:.planning/todos/deferred/693-service-and-feature-parity-auditors-read-deleted-surfaces.md`.
