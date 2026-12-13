---
paths:
  - "src/**/*.py"
  - "services/**"
  - "scripts/**/*.py"
  - "tests/**/*.py"
  - "tools/**/*.py"
  - "production/dag_manifest.yaml"
---

# Python and service conventions

Moved from the root `CLAUDE.md`; same authority. Loads when a matching file is read.

- **Parallel dicts → dataclass:** 3+ `dict[str, X]` keyed by the same ID become `dict[str, MyState]` with a `_state(key)` factory.
- **Timestamps:** serialize with `format_iso_ts(dt)`, never inline `.isoformat().replace(...)`.
- **asyncpg:** JSONB is a `dict` only on a pooled `BaseBatch` connection; a bare `asyncpg.connect()` needs `_setup_codecs(conn)`. Derive dtypes from `conn.prepare(sql).get_attributes()`, never from fetched rows. Details: gotchas.
- **Service registry:** a new service adds a row to `production/dag_manifest.yaml` (layer and, for a lag-exporting daemon, `agent_id`) and seeds its lag threshold as an `alert.lag.*` APR key.
- **Observability:** metrics via `src/observability/metrics.py` (OTel SDK; never `prometheus_client`); spans via `observed_span(...)`. Every `BaseDaemon` inherits 5 mandatory health signals; oneshots emit `job_completed_total{job, status}`.
- **Logging:** `structlog` → `logs/<snake_case_class_name>.log` via `setup_service_logging(...)`, not journald. Never log per-row in a full-corpus loop. Never materialize a wide `SELECT tbl.*` corpus DataFrame.
- **Style:** exception variable is `error` (`except X as error:`). Renames need a test sweep (`grep -r "OldName" tests/`). Tests live in `tests/unit/` (CI-clean) and `tests/integration/`.
