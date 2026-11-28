#!/usr/bin/env python3
"""CompressionAuditor — ground-truth verification for TimescaleDB compression policies.

Filed from todo 233: `alpha_events`/`ensemble_alpha`'s compression policy jobs reported
`last_run_status = 'Success'` on every scheduled run for ~29 days while compressing zero
chunks. `timescaledb_information.job_stats` is the job scheduler's self-report of its own
outcome — it is not ground truth about whether compression actually happened, and this
project's own principle is that a silent wrong answer is worse than a loud crash.

This auditor never reads job_stats. It compares each hypertable's compression policy
(`compress_after`, read from the job's own config) directly against
`timescaledb_information.chunks.is_compressed` — the actual storage state — and self-heals
inline via `CALL run_job(job_id)` (idempotent, DB-only, no external dependency, safe to
retry) for any hypertable found overdue beyond `compress_after` + a grace period. The check
is generic over every hypertable with a `policy_compression` job, present or future — it
would have caught alpha_events/ensemble_alpha automatically, and catches the next one too,
whatever table it turns out to be.

The coverage check (todo 694, owner directive 2026-11-28: every compute table is compressed)
covers what the drift check cannot see because no policy exists: a hypertable holding closed
uncompressed chunks with no compression policy, and a plain table that is not a hypertable at
all, each at or above a size floor. It only reports (a warning and a gauge per table); it never
compresses, because a table without a policy may have a completion-driven compressor (the
corpus run) or a live writer. A hypertable leaves the report only when its chunks are
compressed; a plain table also when it is listed with a written reason in
infra.compression_auditor.exempt_tables. Alert rule: CompressionCoverageGap.

DB-aware (reads/writes TimescaleDB catalog views + compresses chunks). Not a ComputeAgent —
an AuditorAgent, same shape as BarAuditor. Unlike BarAuditor's self-healing (which requires
an external IBKR fetch via a separate consumer service), remediation here is pure in-DB SQL,
so it is performed inline — no Kafka round-trip.

Golden Signals (D-14):
- Traffic: audits_run_total
- Latency: audit_duration_seconds
- Errors: audit_errors_total, remediation_errors_total
- Saturation: overdue_chunks_found_total{hypertable} (counter, cumulative across cycles),
  uncompressed_bytes{table, kind} (gauge, the coverage check; 0 once a table leaves the report)

Version: 1.1.0
Last Updated: 2026-11-28
Status: todo 233; coverage check todo 694
"""

from __future__ import annotations

import asyncio
import time as _time
from datetime import timedelta

import _path_bootstrap  # noqa: F401 — project root on sys.path
import asyncpg
from opentelemetry import metrics as _otel_metrics

from src.config.config_service import ConfigService
from src.core.agent.base import BaseDaemon
from src.core.database_manager import create_pool as create_db_pool
from src.core.service_utils import setup_service_logging
from src.observability.spans import observed_span

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_CHECK_INTERVAL_KEY = "infra.compression_auditor.check_interval_seconds"
_GRACE_PERIOD_KEY = "infra.compression_auditor.grace_period_hours"
_DEFAULT_CHECK_INTERVAL_SECONDS = 21600  # 6h — cheap catalog-only query, same-day detection
_DEFAULT_GRACE_PERIOD_HOURS = 24  # must exceed the longest policy schedule_interval (12h)
_MIN_BYTES_KEY = "infra.compression_auditor.uncompressed_min_mb"
_DEFAULT_MIN_MB = 256
_EXEMPT_KEY = "infra.compression_auditor.exempt_tables"  # json {plain table: reason}

# Coverage check, hypertables: closed uncompressed chunks on a hypertable with no scheduled
# compression policy. Kind hypertable_no_policy has no policy job (closed = ended before the grace
# window); hypertable_policy_paused has one the drift check skips because it is paused, judged by
# the policy's own compress_after plus grace so the young chunks it never compresses are not
# counted. An integer time dimension has no range_end and counts as closed. A table outside
# public is labelled schema.table. to_regclass tolerates a chunk dropped before the size call; a
# drop between the two fails the cycle, which the next cycle recovers.
_HYPERTABLE_COVERAGE_QUERY = """
SELECT CASE WHEN c.hypertable_schema = 'public' THEN c.hypertable_name
            ELSE c.hypertable_schema || '.' || c.hypertable_name END AS table_name,
       CASE WHEN j.job_id IS NULL THEN 'hypertable_no_policy'
            ELSE 'hypertable_policy_paused' END AS kind,
       count(*) AS chunks,
       coalesce(sum(pg_total_relation_size(
           to_regclass(format('%I.%I', c.chunk_schema, c.chunk_name)))), 0)::bigint AS bytes
FROM timescaledb_information.chunks c
LEFT JOIN timescaledb_information.jobs j
  ON j.proc_name = 'policy_compression'
 AND j.hypertable_schema = c.hypertable_schema
 AND j.hypertable_name = c.hypertable_name
WHERE NOT c.is_compressed
  AND (j.job_id IS NULL OR NOT j.scheduled)
  AND (c.range_end IS NULL
       OR c.range_end < now() - coalesce((j.config->>'compress_after')::interval, interval '0')
                              - $1::interval)
GROUP BY c.hypertable_schema, c.hypertable_name, j.job_id
"""

# Coverage check, plain tables: an ordinary table in any user schema that is not a hypertable
# root, a partition tree summed and labelled by its root. System and TimescaleDB internal schemas
# (chunks live there) are excluded.
_PLAIN_TABLE_QUERY = """
SELECT CASE WHEN rn.nspname = 'public' THEN r.relname
            ELSE rn.nspname || '.' || r.relname END AS table_name,
       sum(pg_total_relation_size(c.oid))::bigint AS bytes
FROM pg_class c
JOIN pg_class r ON r.oid = coalesce(pg_partition_root(c.oid), c.oid)
JOIN pg_namespace rn ON rn.oid = r.relnamespace
WHERE c.relkind = 'r'
  AND rn.nspname NOT IN ('pg_catalog', 'information_schema', 'pg_toast')
  AND rn.nspname NOT LIKE '\\_timescaledb%'
  AND rn.nspname NOT LIKE 'timescaledb%'
  AND NOT EXISTS (
      SELECT 1 FROM timescaledb_information.hypertables h
      WHERE h.hypertable_schema = rn.nspname AND h.hypertable_name = r.relname
  )
GROUP BY rn.nspname, r.relname
"""

# Ground-truth drift query: for every hypertable with a compression policy, count chunks
# that are (a) not compressed and (b) older than that table's OWN compress_after threshold
# plus a grace period. No hypertable name is hardcoded — this generalizes to every current
# and future compression policy in the database.
_DRIFT_QUERY = """
SELECT
    j.job_id,
    j.hypertable_name,
    j.config->>'compress_after' AS compress_after,
    count(*) FILTER (
        WHERE NOT c.is_compressed
          AND c.range_end < now() - (j.config->>'compress_after')::interval - $1::interval
    ) AS overdue_chunks
FROM timescaledb_information.jobs j
JOIN timescaledb_information.chunks c
  ON c.hypertable_schema = j.hypertable_schema AND c.hypertable_name = j.hypertable_name
WHERE j.proc_name = 'policy_compression'
  -- todo 314 (code review finding, 2026-08-20): a job intentionally paused by
  -- compressed_hypertable_write_session (or by an operator, for any other reason) must
  -- never be force-run here -- CALL run_job() ignores `scheduled` entirely, so without
  -- this filter this auditor would re-trigger the exact deadlock (Columnstore Policy
  -- [1065] vs. regime_writer.py, 2026-08-14) that pause mechanism exists to prevent, on
  -- its very next 6h cycle if a write session runs long enough to cross the grace period.
  AND j.scheduled
GROUP BY j.job_id, j.hypertable_name, j.config
HAVING count(*) FILTER (
    WHERE NOT c.is_compressed
      AND c.range_end < now() - (j.config->>'compress_after')::interval - $1::interval
) > 0
ORDER BY j.hypertable_name
"""

# ---------------------------------------------------------------------------
# OTel metrics (D-14 Golden Signals, service-local per the two-tier metric pattern)
# ---------------------------------------------------------------------------

_ca_meter = _otel_metrics.get_meter("indicagent")
_AUDITS_RUN = _ca_meter.create_counter(
    "compression_auditor_audits_run_total",
    description="Total audit cycles completed",
)
_AUDIT_DURATION = _ca_meter.create_histogram(
    "compression_auditor_audit_duration_seconds",
    description="Wall-clock time for a full audit cycle",
)
_AUDIT_ERRORS = _ca_meter.create_counter(
    "compression_auditor_audit_errors_total",
    description="Exceptions during audit cycles",
)
_OVERDUE_CHUNKS_FOUND = _ca_meter.create_counter(
    "compression_auditor_overdue_chunks_found_total",
    description="Overdue-uncompressed chunks detected, labeled by hypertable",
)
_REMEDIATION_RUNS = _ca_meter.create_counter(
    "compression_auditor_remediation_runs_total",
    description="CALL run_job() remediation attempts, labeled by hypertable and outcome",
)
_UNCOMPRESSED_BYTES = _ca_meter.create_gauge(
    "compression_auditor_uncompressed_bytes",
    description="Coverage check: bytes a table holds with no compressor, labeled by table and kind",
)
_REMEDIATION_ERRORS = _ca_meter.create_counter(
    "compression_auditor_remediation_errors_total",
    description="Exceptions while remediating a hypertable's compression drift",
)


class CompressionAuditor(BaseDaemon):
    """AuditorAgent: detects TimescaleDB compression-policy drift and self-heals inline.

    Runs an audit on startup, then every infra.compression_auditor.check_interval_seconds.
    For each hypertable with a compress_after policy, flags chunks overdue beyond that
    threshold plus a grace period, and remediates via CALL run_job(job_id) — the same
    call this session used to manually fix alpha_events/ensemble_alpha, proven safe and
    idempotent.

    DB-aware (reads timescaledb_information.*, writes via run_job()). Not DB-ignorant.
    """

    def __init__(self) -> None:
        # max_idle_seconds=0: this is a slow periodic sweep (hours, not seconds), not a
        # message-consuming stream processor — the internal stall self-kill watchdog
        # doesn't apply. _record_message_consumed() is still called each cycle purely to
        # keep the agent_last_message_timestamp_seconds liveness gauge meaningful on
        # Grafana; systemd's own WatchdogSec ping stays unconditional at max_idle_seconds=0.
        super().__init__(max_idle_seconds=0)
        setup_service_logging("logs/compression_auditor.log")
        self._db_pool: asyncpg.Pool | None = None
        self._config: ConfigService | None = None
        self._agent_attrs = {"agent": self.name}
        # (table, kind) pairs the last coverage check reported; a pair that drops out is set to 0
        # so the gauge does not hold a stale value.
        self._reported: set[tuple[str, str]] = set()

    # ------------------------------------------------------------------
    # BaseDaemon interface
    # ------------------------------------------------------------------

    async def _setup(self) -> None:
        """Connect asyncpg pool and ConfigService. No Kafka — pure DB-only auditor."""
        self._db_pool = await create_db_pool(self.settings.database_url, min_size=1, max_size=2)
        self._config = ConfigService(self.settings.database_url, pool=self._db_pool)
        self.logger.info("compression_auditor.setup_complete")

    async def _teardown(self) -> None:
        if self._db_pool is not None:
            await self._db_pool.close()

    async def _run(self) -> None:
        """Main loop: audit on startup, then every check_interval_seconds.

        Uses _stop_event.wait(timeout=...) for interruptible sleep — SIGTERM wakes the
        wait and exits cleanly. Mirrors BarAuditor's loop shape exactly.
        """
        await self._run_audit()

        while self.running:
            interval = await self._config.get(
                _CHECK_INTERVAL_KEY, default=_DEFAULT_CHECK_INTERVAL_SECONDS
            )
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=float(interval))
                break  # stop_event fired — exit loop
            except TimeoutError:
                pass  # normal path: interval elapsed

            if not self.running:
                break
            await self._run_audit()

    # ------------------------------------------------------------------
    # Business logic
    # ------------------------------------------------------------------

    async def _run_audit(self) -> None:
        """Run a single audit cycle: detect compression drift and remediate inline.

        Catches all exceptions to prevent the audit loop from crashing on transient
        failures — same contract as BarAuditor._run_audit().
        """
        _t0 = _time.monotonic()
        drift_ok = False
        try:
            # observed_span must wrap the fallible body, not sit outside a try that
            # swallows everything -- observed_span (src/observability/spans.py) only
            # records ERROR on an exception that actually propagates out of its `with`
            # body, and it re-raises after tagging the span, so this outer except still
            # gets it and the "audit loop must continue" contract is unchanged.
            async with observed_span("compression_auditor.run_audit", tracer=self.tracer):
                grace_hours = await self._config.get(
                    _GRACE_PERIOD_KEY, default=_DEFAULT_GRACE_PERIOD_HOURS
                )
                async with self._db_pool.acquire() as conn:
                    rows = await conn.fetch(_DRIFT_QUERY, timedelta(hours=float(grace_hours)))

                for row in rows:
                    # Each hypertable is its own failure domain: an anomaly processing one
                    # row (metric emission, logging, or remediation) must never prevent the
                    # remaining drifted hypertables in the same cycle from being fixed.
                    # _remediate() already swallows its own exceptions internally — this
                    # try/except is defense-in-depth for anything else in the row body.
                    try:
                        hypertable = row["hypertable_name"]
                        job_id = row["job_id"]
                        overdue = row["overdue_chunks"]
                        attrs = {**self._agent_attrs, "hypertable": hypertable}

                        _OVERDUE_CHUNKS_FOUND.add(overdue, attrs)
                        self.logger.warning(
                            "compression_auditor.overdue_chunks_detected",
                            hypertable=hypertable,
                            job_id=job_id,
                            overdue_chunks=overdue,
                            compress_after=row["compress_after"],
                            grace_hours=grace_hours,
                        )
                        await self._remediate(
                            conn_pool=self._db_pool, hypertable=hypertable, job_id=job_id
                        )
                    except Exception as row_error:
                        _AUDIT_ERRORS.add(1, self._agent_attrs)
                        self.logger.error(
                            "compression_auditor.row_processing_error",
                            hypertable=row.get("hypertable_name", "unknown"),
                            error=str(row_error),
                        )
                        # Do not re-raise — one hypertable's anomaly must not block the rest

                self.logger.info(
                    "compression_auditor.drift_check_complete", hypertables_with_drift=len(rows)
                )
                drift_ok = True

        except Exception as error:
            _AUDIT_ERRORS.add(1, self._agent_attrs)
            self.logger.error("compression_auditor.audit_error", error=str(error))
            # Do not re-raise — audit loop must continue on transient failures

        # Outside the drift try: a drift-path failure never skips the coverage check, which
        # handles its own errors.
        coverage_findings = await self._run_coverage_check()
        _AUDIT_DURATION.record(_time.monotonic() - _t0, self._agent_attrs)
        if drift_ok and coverage_findings is not None:
            # A cycle counts as run, and refreshes liveness, only when both checks succeeded.
            _AUDITS_RUN.add(1, self._agent_attrs)
            self._record_message_consumed()  # liveness gauge only; no stall self-kill
        self.logger.info(
            "compression_auditor.audit_complete",
            drift_ok=drift_ok,
            coverage_findings=coverage_findings,
        )

    async def _run_coverage_check(self) -> int | None:
        """Report tables holding uncompressed data with no compressor (todo 694). Report only.

        Returns the number of findings, or None when the check failed (logged and counted; the
        gauges keep the last good cycle's values, and audit_complete shows None, not 0).
        """
        try:
            grace_hours = await self._config.get(
                _GRACE_PERIOD_KEY, default=_DEFAULT_GRACE_PERIOD_HOURS
            )
            min_mb = await self._config.get(_MIN_BYTES_KEY, default=_DEFAULT_MIN_MB)
            exempt = await self._config.get(_EXEMPT_KEY, default={})
            if not isinstance(exempt, dict) or not all(
                isinstance(reason, str) and reason.strip() for reason in exempt.values()
            ):
                raise TypeError(f"{_EXEMPT_KEY} must be a JSON object {{table: non-empty reason}}")
            min_bytes = int(min_mb) * 1024 * 1024
            async with self._db_pool.acquire() as conn:
                hypertables = await conn.fetch(
                    _HYPERTABLE_COVERAGE_QUERY, timedelta(hours=float(grace_hours))
                )
                plain = await conn.fetch(_PLAIN_TABLE_QUERY)
        except Exception as error:
            _AUDIT_ERRORS.add(1, self._agent_attrs)
            self.logger.error("compression_auditor.coverage_check_error", error=str(error))
            return None

        # Only a plain table can be exempted: a hypertable's remedy is always a compressor, and an
        # exemption would silence the completion-driven tables this check exists to watch.
        findings = [(row, row["kind"]) for row in hypertables]
        findings += [(row, "plain_table") for row in plain if row["table_name"] not in exempt]
        reported: set[tuple[str, str]] = set()
        for row, kind in findings:
            if row["bytes"] < min_bytes:
                continue
            table = row["table_name"]
            reported.add((table, kind))
            _UNCOMPRESSED_BYTES.set(
                row["bytes"], {**self._agent_attrs, "table": table, "kind": kind}
            )
            self.logger.warning(
                "compression_auditor.uncompressed_without_compressor",
                table=table,
                kind=kind,
                bytes=row["bytes"],
                chunks=row.get("chunks"),
            )
        for table, kind in self._reported - reported:
            _UNCOMPRESSED_BYTES.set(0, {**self._agent_attrs, "table": table, "kind": kind})
        self._reported = reported
        return len(reported)

    async def _remediate(self, conn_pool: asyncpg.Pool, hypertable: str, job_id: int) -> None:
        """Directly invoke the hypertable's own compression policy job.

        CALL run_job(job_id) is idempotent and DB-only — proven safe this session on
        alpha_events/ensemble_alpha (compressed 79/81 and 80/81 chunks instantly, zero
        errors). One hypertable's remediation failure must never block another's — each
        call is isolated in its own try/except, same contract as the outer audit cycle.
        """
        attrs = {**self._agent_attrs, "hypertable": hypertable}
        try:
            async with conn_pool.acquire() as conn:
                await conn.execute("CALL run_job($1)", job_id)
            _REMEDIATION_RUNS.add(1, {**attrs, "outcome": "success"})
            self.logger.info(
                "compression_auditor.remediation_complete",
                hypertable=hypertable,
                job_id=job_id,
            )
        except Exception as error:
            _REMEDIATION_RUNS.add(1, {**attrs, "outcome": "error"})
            _REMEDIATION_ERRORS.add(1, attrs)
            self.logger.error(
                "compression_auditor.remediation_error",
                hypertable=hypertable,
                job_id=job_id,
                error=str(error),
            )
            # Do not re-raise — one hypertable's remediation failure must not block others


if __name__ == "__main__":
    asyncio.run(CompressionAuditor().start())
