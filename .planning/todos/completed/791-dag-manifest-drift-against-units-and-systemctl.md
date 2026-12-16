---
objective: O1
status: completed
completed: 2026-12-16
priority: P3
filed: 2026-12-16
source: independent review of the 601 landings (senior dev 4b7f1e), 2026-12-16
---

# DAG manifest drift against unit files and systemctl

## What

`production/dag_manifest.yaml` (the auditor's `_DAG_ORDER`) does not match the host:

- `indicagent-feature-lifecycle` is in the manifest with no unit file under `production/systemd/`.
- Six manifest units are absent from `systemctl list-units --all` on the host (names to be listed by the first measurement).
- `indicagent-standby-probe` runs on the host (timer and service) with no unit file in the repo.

## Recommendation

Measure first (manifest units vs repo unit files vs `systemctl list-unit-files`), then fix each by deleting the stale manifest entry or adding the missing repo file; the service auditor must not alarm on a unit that should not exist. The config-service entry was removed in the 601 landing; this todo covers the rest. Edits to unit files and the manifest are one reviewed change, with `tests/unit/services/test_service_auditor.py` and the no-dangling-references guards green and the entry floor in `test_dag_order_has_at_least_14_entries` lowered in the same commit if entries go.

## Acceptance

Every manifest unit has a repo unit file and a host unit (or a recorded reason); every host `indicagent-*` unit that runs has a repo file; the auditor test passes.
