# DAG topology

**Status:** current
**Last Updated:** 2026-12-12

The streaming path was removed (audit A1); data arrives by nightly batch backfill, and git history holds the old design. The v2.x intelligence path this document also described was removed in phase 185-45.

The service registry is `production/dag_manifest.yaml`, and `systemctl list-units --all | grep indicagent` shows live state. The research pipeline and table writers are in `docs/foundation/layer-map.md`.

## Invariants

- Compute and persistence are separate: a compute daemon does not write its own output.
- Topic keys come from `src/core/stream_keys.py`.
- Services are coupled only through topics and tables; no service calls another.
- All timestamps are UTC.

## See also

`docs/concepts/dag-execution.md`, `docs/data/data-pipeline.md`
