"""The corpus rerun step runner (186-31, todo 593): one DAG of oneshot steps under one run id.

    data_gate -> pin_gate -> pilot -> stage_1d -> for each span s: s.1h -> s.15m -> s.5m
      -> feature_complete -> ic_measure -> d19_bound -> canary

A run of scope `1d` (`--data-gate-scope 1d`) has no span and no span step: data_gate, pin_gate,
pilot, stage_1d, feature_complete, ic_measure, d19_bound, canary, every one of them restricted to
the 1d timeframe (the intraday tier is a later run at scope `all`). A run records its scope; one
without a valid scope refuses at construction.

Each step refuses, loudly and before it writes anything, unless its upstream step of the same run
is completed; no flag skips a step. A completed step re-invoked is a no-op that reports its stored
outcome; a failed step retries once its cause is fixed. The runner writes only corpus_run and
corpus_run_step; the steps call the writers that own the data (run_rebuild_stage,
services/ic_measure.py) and the gates that judge it (186-32's data gate, the column screen, the
pilot compute gate, the canary).

- `data_gate`: 186-32's run_data_gate over the scope recorded in the run (`--data-gate-scope`,
  required with --new-run, kept in corpus_run.measured; `1d` gates on the 1d term alone, `all` on
  both). The scope is part of the stored verdict. `pilot` (its 1h unit) and the span steps compute
  intraday features, so they refuse unless the stored data_gate verdict's scope is `all`: a 1d-only
  verdict never unlocks them, and a verdict without a scope refuses too. A `1d` run's pilot is 1d
  only and needs no intraday verdict; its stages refuse any other timeframe. On a pass, one transaction writes corpus_run.data_gate,
  appends the survivorship caveat unless a caveat with its code is already present, and completes
  the step; a refusal writes the counts and failing lists to the failed step's summary only.
- `pin_gate` (re-run before every compute step): the process runs from the run's detached
  worktree at corpus_run.code_commit; the rebuild code key and APR hash equal the run's; services
  is imported from the worktree; FetcherLock is free; every blocking timer is disabled and its
  service not active; no live writer process; the rebuild preconditions pass with the span disk
  term; the growth since launch plus the next step's own increment (its tf's rows in its span not
  yet loaded under the run, the WAL, two group spools) stays inside the limit.
- `pilot`: stage_1d's chunk 0 and one 1h unit of span 1 (ordinary units of the real stages, kept;
  at scope `1d` the 1d unit only, with every gate and projection on 1d alone, and the summary
  records the proven-start disclosure), G1-G3 (column screen) and G4-G5 (pilot compute gate) on
  them, per-unit wall time and DB load (a stage whose units were all adopted from one earlier run
  inherits that run's pilot timing and sizes, disclosed as `pilot_timing_inherited_from`; the
  gates still run on the adopted rows), the measured bytes per row, stored-per-spool ratio and
  compression ratio (the pilot's rows compressed in a dropped scratch hypertable) into
  corpus_run.measured; then the run's spans are
  re-projected with the larger bytes per row and the measured ratio, and the pilot fails if any
  overflows, before stage_1d.
- Stage and span steps: run_rebuild_stage on the full universe under the run id with the run's
  unit disk guard; a step fails on a failed, refused or abandoned unit, or a unit of its scope
  without a completed row that belongs to the run; after a span's 5m every chunk ending by the
  span's end (before the open chunk) must be compressed.
- `feature_complete`: the full scope re-planned now: every unit completed and the run's; no
  started or failed row under the run; no digest-blind symbol; the column screen per tf with
  G6, the post-warmup NULL share per (tf, column) at infra.corpus_rerun.max_null_fraction.
- `ic_measure` under the run id (it reports the units it skipped; only those are adopted, and
  every expected (tf, horizon) needs POOLED rows), `d19_bound` (no feature_ic_scores row at or
  after oos_start), `canary --run-id`; the ic_measure and canary summaries carry
  corpus_run.caveats verbatim. One corpus rerun runs at a time (a global advisory lock).

A unit skipped because a completed row with its identity exists keeps that row's run (completed
rows are immutable): the step records it as adopted, {unit_key, batch_key, adopted_from_run_id},
and every one-run check counts a unit when its completed row is the run's or adopted with the same
batch_key from the run it records (services/batch_support/bulk_load.py belongs_to_run).

Run it from the run's worktree with the main checkout's interpreter:

    .venv/bin/python -m services.corpus_rerun --new-run --plan-only   # spans, disk, data gate
    .venv/bin/python -m services.corpus_rerun --new-run                # creates run + worktree
    cd <worktree> && /home/bg/dev/indicagent/.venv/bin/python -m services.corpus_rerun \\
        --run-id <id> --through canary

Logs go to <main checkout>/logs/corpus_rerun.log (derived from git's common dir, never the
worktree's own logs); the worktree's logs/ is a symlink to it, so every subprocess logs there.
Runbook: docs/operations/corpus-rerun-runbook.md.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import importlib
import json
import re
import subprocess
import sys
import time
import uuid
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import structlog
from psycopg.types.json import Jsonb

from services import corpus_pilot_sample as pilot_rule
from services.batch_support.bulk_load import (
    RUN_ADOPTIONS_SQL,
    belongs_to_run,
    bulk_load_unit_key,
    parse_run_id,
)
from services.batch_support.db import load_config_service_sync
from services.corpus_rerun_apr import (
    DATA_GATE_SCOPES,
    SCOPE_1D,
    SCOPE_ALL,
    CorpusRerunApr,
    load_corpus_rerun_apr,
    load_quiesce_apr,
)
from services.corpus_rerun_budget import (
    STAGE_1D,
    BudgetInputs,
    Peak,
    RowCounts,
    SpanPlanRefused,
    UnitDiskGuard,
    daily_peak,
    format_peaks,
    overflowing,
    plan_daily_only,
    plan_spans,
    project,
    span_peak,
    step_increment,
)
from services.corpus_rerun_check import fetch_stored_units
from services.corpus_rerun_quiesce import QuiesceError, service_of, timer_is_quiet
from src.config.settings import Settings
from src.core.canonical_json import canonical_json
from src.core.service_utils import format_iso_ts, setup_service_logging
from src.intelligence.features.feature_vector_persistence import (
    REGIME_VOLATILITY_WRITER_OWNED_COLUMN_NAMES,
    REGIME_WRITER_OWNED_COLUMN_NAMES,
)
from src.observability.metrics import JOB_COMPLETED_TOTAL, flush_and_shutdown_metrics

_logger = structlog.get_logger(__name__)

_JOB = "corpus_rerun"
_FEATURE_TABLE = "feature_vectors"
_IC_TABLE = "feature_ic_scores"
_TARGET_TFS_KEY = "feature.factory.target_timeframes"
_IC_HORIZONS_KEY = "alpha.ic_measure.horizons"
_OOS_START_KEY = "alpha.validation.oos_start"
_WORKERS_KEY = "infra.feature_factory.workers"
_FIRST_ROW_KEY = (
    "feature.momentum.zscore_window"  # the rows a series skips before its first stored row
)
INTRADAY_ORDER: tuple[str, ...] = ("1h", "15m", "5m")
OUTPUT_TAIL_CHARS = 4000
COMPRESSION_RATIO_MEASURED = "compression_ratio_measured"

# The recorded todo 445 decision the rebuild preconditions check (186-26's precheck record).
TODO445_DECISION_PATH = Path(
    ".planning/phases/186-old-ensemble-chain-retirement-and-ic-engine-re-scope/evidence/"
    "186-26-precheck-raw.json"
)
COLUMN_SCREEN = Path("scripts/ops/ops_feature_column_screen.py")
PILOT_COMPUTE_GATE = Path("scripts/ops/ops_pilot_compute_gate.py")
CANARY = Path("scripts/ops/alpha/ops_canary_integrity_assert.py")


# ---------------------------------------------------------------------------
# The DAG
# ---------------------------------------------------------------------------

DATA_GATE = "data_gate"
DATA_GATE_SCOPE_KEY = "data_gate_scope"  # corpus_run.measured: the scope chosen at --new-run
PIN_GATE = "pin_gate"
PILOT = "pilot"
FEATURE_COMPLETE = "feature_complete"
IC_MEASURE = "ic_measure"
D19_BOUND = "d19_bound"
CANARY_STEP = "canary"
CLOSE_STATUSES = ("completed", "failed")  # corpus_run_status_check; schema identifiers
CLOSE_CAVEAT_CODE = "run_closed"
SPAN = "span"
# Steps that compute intraday features: they need a data_gate verdict judged over scope `all`.
# The pilot computes its 1h unit only in a run of scope `all`; a `1d` run's pilot is 1d only.
INTRADAY_STEP_KINDS = frozenset({PILOT, SPAN})
DAILY_TF = "1d"


@dataclasses.dataclass(frozen=True)
class Step:
    name: str
    kind: str
    upstream: str | None
    tf: str | None = None
    span_index: int | None = None  # 0-based position in corpus_run.spans


def build_steps(spans: Sequence[tuple[datetime, datetime]], scope: str) -> list[Step]:
    """The fixed chain of a run of this scope; each step's upstream is the one before it. A `1d`
    run has no span step and no span (the intraday tier is a later run at scope `all`); a scope
    that is neither is refused, and so is a `1d` run that carries spans."""
    if scope not in DATA_GATE_SCOPES:
        raise ValueError(f"run scope {scope!r} is not one of {DATA_GATE_SCOPES}")
    if scope == SCOPE_1D and spans:
        raise ValueError(f"a run of scope {SCOPE_1D!r} has no spans, got {len(spans)}")
    kinds: list[tuple[str, str, str | None, int | None]] = [
        (DATA_GATE, DATA_GATE, None, None),
        (PIN_GATE, PIN_GATE, None, None),
        (PILOT, PILOT, None, None),
        (STAGE_1D, STAGE_1D, "1d", None),
    ]
    for k in range(len(spans)):  # none at scope `1d`
        kinds += [(f"s{k + 1}.{tf}", SPAN, tf, k) for tf in INTRADAY_ORDER]
    kinds += [(n, n, None, None) for n in (FEATURE_COMPLETE, IC_MEASURE, D19_BOUND, CANARY_STEP)]
    steps: list[Step] = []
    for name, kind, tf, index in kinds:
        steps.append(Step(name, kind, steps[-1].name if steps else None, tf, index))
    return steps


# ---------------------------------------------------------------------------
# Run identity and its paths
# ---------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class CorpusRun:
    run_id: str
    code_commit: str
    code_key: str
    horizon: datetime
    apr_hash: str
    spans: tuple[tuple[datetime, datetime], ...]
    free_bytes_at_launch: int
    caveats: tuple[dict[str, Any], ...]
    measured: dict[str, Any]


def _git(args: Sequence[str], cwd: Path) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    ).stdout.strip()


def main_checkout_root(start: Path | None = None) -> Path:
    """The main checkout (the parent of git's common dir), whichever worktree runs this."""
    here = start or Path(__file__).resolve().parent
    common = Path(_git(["rev-parse", "--git-common-dir"], here))
    return (common if common.is_absolute() else here / common).resolve().parent


def main_logs_dir(start: Path | None = None) -> Path:
    return main_checkout_root(start) / "logs"


def run_worktree(run_id: str, main_root: Path | None = None) -> Path:
    """The run's detached worktree, a sibling of the main checkout named by the run id."""
    root = main_root or main_checkout_root()
    return root.parent / f"{root.name}-corpus-run-{run_id}"


# The guarded launchers' status file (guarded_run_common.sh's STATUS, in the main checkout's logs),
# which the lead and the chains read; the runner's own stderr goes only to the job's .out file.
RUN_STATUS_FILE = "family10_run_status.txt"


def report_unrecorded_step(
    run_id: str, name: str, status: str, detail: str, error: BaseException, logs: Path | None = None
) -> None:
    """A step ended but its corpus_run_step row could not be written: one line in the structured
    log, on stderr and in the status file, each attempted whatever the others do."""
    line = (
        f"{format_iso_ts(datetime.now(UTC))} ERROR corpus_rerun: step {name} of run {run_id} "
        f"ended {status}{f' ({detail})' if detail else ''} but its step row could not be written "
        f"({type(error).__name__}: {error}); the row still holds its earlier status; resume the "
        "step with its launcher's resume command"
    )
    _logger.error(
        "corpus_rerun.step_unrecorded",
        step=name,
        run_id=run_id,
        status=status,
        detail=detail,
        error=f"{type(error).__name__}: {error}",
    )
    print(line, file=sys.stderr, flush=True)
    try:
        with open((logs or main_logs_dir()) / RUN_STATUS_FILE, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except (OSError, subprocess.CalledProcessError) as write_error:
        print(f"corpus_rerun: status file not written: {write_error}", file=sys.stderr, flush=True)


def pinned_apr_keys(ic_tfs: Iterable[str]) -> list[str]:
    """Every APR key a step or gate of the run reads, from each module's own list: the rerun
    APR (data gate, disk budget, timers, G6), the column screen, the pilot compute gate, the
    rebuild preconditions, the rebuild's planning keys, ic_measure's pinned keys per tf (oos_start and
    the horizons included, which d19_bound reads too; `ic_measure.UNPINNED_IDENTITY_TESTS` lists
    the memory knobs left out) and the canary's."""
    from scripts.ops.alpha.ops_canary_integrity_assert import APR_KEYS as canary_keys
    from scripts.ops.ops_feature_column_screen import APR_KEYS as screen_keys
    from scripts.ops.ops_pilot_compute_gate import APR_KEYS as pilot_keys
    from services.backfill_feature_factory import rebuild_apr_keys
    from services.corpus_rerun_apr import APR_KEYS as rerun_keys
    from services.ic_measure import _OOS_START_KEY as ic_oos_key
    from services.ic_measure import pinned_keys_read
    from services.rebuild_preconditions import APR_KEYS as precondition_keys

    keys = {*rerun_keys, *screen_keys, *pilot_keys, *precondition_keys, *rebuild_apr_keys()}
    keys |= {*canary_keys, ic_oos_key, _IC_HORIZONS_KEY}
    for tf in ic_tfs:
        keys.update(pinned_keys_read(tf))
    return sorted(keys)


def apr_hash(values: Mapping[str, Any], factory_config: Any) -> str:
    """sha256 over every pinned APR value and the rebuild's feature config."""
    snapshot = {"apr": dict(values), "feature_factory": dataclasses.asdict(factory_config)}
    return hashlib.sha256(canonical_json(snapshot).encode()).hexdigest()


# ---------------------------------------------------------------------------
# The store: corpus_run and corpus_run_step (the runner's only writes) plus its reads
# ---------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class StepRow:
    status: str
    summary: dict[str, Any]
    started_at: datetime | None = None


_INSERT_RUN_SQL = """
INSERT INTO corpus_run (run_id, code_commit, code_key, horizon, apr_hash, spans,
                        free_bytes_at_launch, measured)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""
_LOAD_RUN_SQL = """
SELECT run_id::text, code_commit, code_key, horizon, apr_hash, spans, free_bytes_at_launch,
       caveats, measured
FROM corpus_run WHERE run_id = %s
"""
_STEP_SQL = (
    "SELECT status, summary, started_at FROM corpus_run_step WHERE run_id = %s AND step = %s"
)
_RUN_STATUS_SQL = "SELECT status FROM corpus_run WHERE run_id = %s"
_STEP_STATUSES_SQL = "SELECT step, status FROM corpus_run_step WHERE run_id = %s"
# One statement: the status moves off 'started' only once (a concurrent close updates no row), and
# the caveat is appended, which the corpus_run guard trigger holds to append only.
_CLOSE_RUN_SQL = """
UPDATE corpus_run SET status = %s, caveats = caveats || jsonb_build_array(%s::jsonb)
WHERE run_id = %s AND status = 'started'
"""
_BEGIN_STEP_SQL = """
INSERT INTO corpus_run_step (run_id, step, status) VALUES (%s, %s, 'started')
ON CONFLICT (run_id, step) DO UPDATE
   SET status = 'started', started_at = now(), finished_at = NULL, summary = '{}'::jsonb
 WHERE corpus_run_step.status <> 'completed'
"""
FINISH_STEP_SQL = """
UPDATE corpus_run_step SET status = %s, summary = %s, finished_at = now()
WHERE run_id = %s AND step = %s AND status = 'started'
"""
# The data gate's persistence: the result and the caveat in one UPDATE, the caveat appended only
# when no element carries its code (a retried step never duplicates it; the 578 trigger keeps the
# array append only).
DATA_GATE_RUN_SQL = """
UPDATE corpus_run
   SET data_gate = %(record)s,
       caveats = CASE WHEN EXISTS (SELECT 1 FROM jsonb_array_elements(caveats) e
                                   WHERE e->>'code' = %(code)s)
                      THEN caveats ELSE caveats || jsonb_build_array(%(caveat)s::jsonb) END
 WHERE run_id = %(run_id)s
"""
_MERGE_MEASURED_SQL = "UPDATE corpus_run SET measured = measured || %s WHERE run_id = %s"
_COMPLETED_ROWS_SQL = """
SELECT batch_key, run_id::text FROM provenance_batch
WHERE batch_key = ANY(%s) AND status = 'completed'
"""
_UNIT_COMPLETED_SQL = """
SELECT batch_key, run_id::text FROM provenance_batch WHERE unit_key = %s AND status = 'completed'
"""
_OPEN_ROWS_SQL = """
SELECT batch_key, status FROM provenance_batch
WHERE run_id = %s AND status IN ('started', 'failed') ORDER BY batch_key
"""
_COMPLETED_SUMMARIES_SQL = """
SELECT step, summary FROM corpus_run_step WHERE run_id = %s AND status = 'completed'
"""
# Another run's measured record, only when its pilot step completed (the pilot's timing a fully
# adopted pilot inherits).
_PILOT_MEASURED_SQL = """
SELECT r.measured FROM corpus_run r
JOIN corpus_run_step s ON s.run_id = r.run_id AND s.step = %s AND s.status = 'completed'
WHERE r.run_id = %s
"""
_UNCOMPRESSED_CHUNKS_SQL = """
SELECT chunk_name, range_end FROM timescaledb_information.chunks
WHERE hypertable_name = %s AND NOT is_compressed AND range_end <= %s ORDER BY range_start
"""
_REACHING_OOS_SQL = (
    f"SELECT count(*), min(training_window_end) FROM {_IC_TABLE} "
    "WHERE training_window_end >= %s AND (%s::text[] IS NULL OR tf = ANY(%s::text[]))"
)
_LOADED_ROWS_SQL = """
SELECT COALESCE(sum(row_count), 0) FROM provenance_batch
WHERE run_id = %s AND status = 'completed' AND target_table = %s AND tf = %s
  AND range_start >= %s AND range_start < %s
"""
_POOLED_LOOKAHEADS_SQL = f"""
SELECT tf, lookahead_bars, count(*) FROM {_IC_TABLE}
WHERE symbol = 'POOLED' AND regime_scope = 'unstratified' GROUP BY tf, lookahead_bars
"""
_UNIT_STATS_SQL = """
SELECT batch_key, tf, unit_stats FROM provenance_batch
WHERE batch_key = ANY(%s) AND status = 'completed' AND target_table = 'feature_vectors'
"""
_RUN_LOCK_SQL = "SELECT pg_try_advisory_lock(hashtextextended(%s, 0))"
# One corpus rerun at a time, whatever its run id: two runs would interleave their stages'
# compression and their units on the same table.
RUN_LOCK_NAME = "corpus_rerun"


class RunStore:
    """The runner's reads and its only writes (corpus_run, corpus_run_step) on one autocommit
    connection; the data gate's persistence is one explicit transaction."""

    def __init__(self, conn: Any):
        self.conn = conn

    def _one(self, sql: str, params: Any) -> Any:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()

    def _all(self, sql: str, params: Any) -> list[Any]:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())

    def try_lock(self) -> bool:
        """The global corpus rerun lock (session level, released when the connection closes)."""
        return bool(self._one(_RUN_LOCK_SQL, (RUN_LOCK_NAME,))[0])

    def unit_stats(self, batch_keys: Sequence[str]) -> list[tuple[str, str, dict | None]]:
        """(batch_key, tf, unit_stats) of the completed feature_vectors units among the keys."""
        return [tuple(r) for r in self._all(_UNIT_STATS_SQL, (list(batch_keys),))]

    def loaded_rows(self, run_id: str, tf: str, lo: datetime, hi: datetime) -> int:
        """Rows this run already loaded of one tf whose units start in [lo, hi)."""
        return int(self._one(_LOADED_ROWS_SQL, (run_id, _FEATURE_TABLE, tf, lo, hi))[0])

    def pooled_lookaheads(self) -> dict[str, dict[int, int]]:
        """POOLED unstratified feature_ic_scores rows per (tf, lookahead): the proposer units'."""
        out: dict[str, dict[int, int]] = {}
        for tf, horizon, n in self._all(_POOLED_LOOKAHEADS_SQL, ()):
            out.setdefault(tf, {})[int(horizon)] = int(n)
        return out

    def create_run(self, run: CorpusRun) -> None:
        spans = [[s.isoformat(), e.isoformat()] for s, e in run.spans]
        with self.conn.cursor() as cur:
            cur.execute(
                _INSERT_RUN_SQL,
                (
                    run.run_id,
                    run.code_commit,
                    run.code_key,
                    run.horizon,
                    run.apr_hash,
                    Jsonb(spans),
                    run.free_bytes_at_launch,
                    Jsonb(run.measured),
                ),
            )

    def load_run(self, run_id: str) -> CorpusRun:
        row = self._one(_LOAD_RUN_SQL, (run_id,))
        if row is None:
            raise LookupError(f"no corpus_run {run_id}")
        rid, commit, key, horizon, apr, spans, free, caveats, measured = row
        return CorpusRun(
            run_id=rid,
            code_commit=commit,
            code_key=key,
            horizon=horizon,
            apr_hash=apr,
            spans=tuple((datetime.fromisoformat(s), datetime.fromisoformat(e)) for s, e in spans),
            free_bytes_at_launch=int(free),
            caveats=tuple(caveats),
            measured=dict(measured),
        )

    def step(self, run_id: str, name: str) -> StepRow | None:
        row = self._one(_STEP_SQL, (run_id, name))
        return None if row is None else StepRow(row[0], dict(row[1]), row[2])

    def begin(self, run_id: str, name: str) -> None:
        with self.conn.cursor() as cur:
            cur.execute(_BEGIN_STEP_SQL, (run_id, name))

    def finish(self, run_id: str, name: str, status: str, summary: Mapping[str, Any]) -> None:
        with self.conn.cursor() as cur:
            cur.execute(FINISH_STEP_SQL, (status, Jsonb(_json(summary)), run_id, name))

    def run_status(self, run_id: str) -> str | None:
        row = self._one(_RUN_STATUS_SQL, (run_id,))
        return None if row is None else str(row[0])

    def step_statuses(self, run_id: str) -> dict[str, str]:
        return {str(step): str(status) for step, status in self._all(_STEP_STATUSES_SQL, (run_id,))}

    def close_run(self, run_id: str, status: str, caveat: Mapping[str, Any]) -> bool:
        """Move a started run to `status` with its closing caveat; False when no started row
        moved (closed meanwhile)."""
        with self.conn.cursor() as cur:
            cur.execute(_CLOSE_RUN_SQL, (status, Jsonb(_json(caveat)), run_id))
            return cur.rowcount == 1

    def complete_data_gate(
        self,
        run_id: str,
        name: str,
        record: Mapping[str, Any],
        caveat: Mapping[str, Any],
        summary: Mapping[str, Any],
    ) -> None:
        """corpus_run.data_gate, the caveat (deduped on its code) and the step's completion in
        one transaction: a failure anywhere leaves none of them."""
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute(
                DATA_GATE_RUN_SQL,
                {
                    "record": Jsonb(_json(record)),
                    "code": caveat["code"],
                    "caveat": Jsonb(_json(caveat)),
                    "run_id": run_id,
                },
            )
            cur.execute(FINISH_STEP_SQL, ("completed", Jsonb(_json(summary)), run_id, name))
            if cur.rowcount != 1:
                raise RuntimeError(f"data_gate: step {name} of run {run_id} is not started")

    def merge_measured(self, run_id: str, patch: Mapping[str, Any]) -> None:
        with self.conn.cursor() as cur:
            cur.execute(_MERGE_MEASURED_SQL, (Jsonb(_json(patch)), run_id))

    def completed_rows(self, batch_keys: Sequence[str]) -> dict[str, str | None]:
        return dict(self._all(_COMPLETED_ROWS_SQL, (list(batch_keys),)))

    def unit_completed(self, unit_key: str) -> list[tuple[str, str | None]]:
        return [tuple(r) for r in self._all(_UNIT_COMPLETED_SQL, (unit_key,))]

    def open_rows(self, run_id: str) -> list[tuple[str, str]]:
        return [tuple(r) for r in self._all(_OPEN_ROWS_SQL, (run_id,))]

    def adoptions(self, run_id: str) -> dict[str, str | None]:
        return dict(self._all(RUN_ADOPTIONS_SQL, (run_id,)))

    def completed_summaries(self, run_id: str) -> dict[str, dict[str, Any]]:
        return {
            step: dict(summary) for step, summary in self._all(_COMPLETED_SUMMARIES_SQL, (run_id,))
        }

    def pilot_measured(self, run_id: str) -> dict[str, Any] | None:
        """corpus_run.measured of `run_id` when its pilot step completed, else None."""
        row = self._one(_PILOT_MEASURED_SQL, (PILOT, run_id))
        return None if row is None else dict(row[0])

    def uncompressed_chunks(self, before: datetime) -> list[tuple[str, datetime]]:
        return [tuple(r) for r in self._all(_UNCOMPRESSED_CHUNKS_SQL, (_FEATURE_TABLE, before))]

    def rows_reaching(
        self, oos_start: datetime, tfs: Sequence[str] | None = None
    ) -> tuple[int, datetime | None]:
        """Rows of feature_ic_scores whose training window reaches oos_start, in `tfs` (all tfs
        when None)."""
        tf_list = None if tfs is None else list(tfs)
        count, first = self._one(_REACHING_OOS_SQL, (oos_start, tf_list, tf_list))
        return int(count), first


def _json(value: Any) -> Any:
    """JSON-safe copy (datetimes and dates as ISO strings, tuples as lists)."""
    return json.loads(json.dumps(value, default=lambda v: v.isoformat()))


def pilot_stage_figures(measured: Mapping[str, Any], prefix: str) -> dict[str, float] | None:
    """A pilot stage's figures from a run's cumulative pilot record under `prefix` (seconds, units
    and rows loaded, the largest bytes per row and stored per spool): seconds per loaded unit and
    per loaded row, bytes per row, stored per spool. None when the record loaded no unit."""
    units = int(measured.get(f"{prefix}_units_loaded", 0))
    if not units:
        return None
    seconds = float(measured[f"{prefix}_seconds"])
    return {
        "seconds_per_unit": seconds / units,
        "seconds_per_row": seconds / max(int(measured[f"{prefix}_rows_loaded"]), 1),
        "bytes_per_row": float(measured[f"{prefix}_bytes_per_row_max"]),
        "stored_per_spool": float(measured[f"{prefix}_stored_per_spool_max"]),
    }


def object_share_gate(
    stats: Sequence[tuple[str, str, Mapping[str, Any] | None]],
    objects: frozenset[str],
    applicable: Callable[[str], frozenset[str]],
    max_null_fraction: float,
    expected_tfs: Sequence[str],
) -> dict[str, Any]:
    """G6 for the object-dependent and event columns (lead ruling 2026-11-06): per (tf, column)
    the NULL share of the rows where the column's own object or validity state is true,
    sum(nan_present) / sum(present) over the units, against max_null_fraction. A column with
    present = 0 across a whole tf on which it applies fails, and so does a unit that carries no
    unit_stats (its rows cannot be judged). Every expected tf is judged, so a tf with no unit
    at all fails present = 0 on its applicable columns. Returns {failing, shares}."""
    sums: dict[str, dict[str, list[int]]] = {}
    failing: list[str] = []
    for batch_key, tf, unit in stats:
        if unit is None:
            failing.append(f"unit {batch_key[:12]} ({tf}) carries no unit_stats")
            continue
        per_tf = sums.setdefault(tf, {})
        for column, counts in unit.items():
            pair = per_tf.setdefault(column, [0, 0])
            pair[0] += int(counts["present"])
            pair[1] += int(counts["nan_present"])
    shares: dict[str, dict[str, float]] = {}
    for tf in sorted(set(expected_tfs) | set(sums)):
        per_tf = sums.get(tf, {})
        shares[tf] = {}
        for column in sorted(objects & applicable(tf)):
            present, nan_present = per_tf.get(column, (0, 0))
            if not present:
                failing.append(f"tf {tf} {column}: present = 0 on a tf where it applies")
                continue
            share = nan_present / present
            shares[tf][column] = round(share, 6)
            if share > max_null_fraction:
                failing.append(
                    f"tf {tf} {column}: null share {share:.1%} of its {present} present rows "
                    f"> {max_null_fraction:.1%}"
                )
    return {"failing": failing, "shares": shares}


_SCREEN_REPORT_PATH = re.compile(r"report: (\S+\.json)")


def hmm_written_share(screen_output: str) -> dict[str, dict[str, Any]]:
    """Per tf and HMM column, the share of rows past its warmup on which a segment is written
    (the column is finite there), pooled over the judged names, and the names with none
    (ledger 2026-11-24d; informational, never a gate). Reads the null-gate record of each
    column-screen report named in `screen_output`. An HMM column is object dependent on a written
    segment, so a name whose segment is never written passes `object_share_gate` silently; this
    shows it."""
    hmm = {*REGIME_WRITER_OWNED_COLUMN_NAMES[1:], *REGIME_VOLATILITY_WRITER_OWNED_COLUMN_NAMES[1:]}
    out: dict[str, dict[str, Any]] = {}
    paths = _SCREEN_REPORT_PATH.findall(screen_output)
    if not paths:
        _logger.warning("corpus_rerun.hmm_written_share_no_report")
    for path in paths:
        try:
            record = json.loads(Path(path).read_text())
        except (OSError, ValueError) as error:  # informational: never mask a gate verdict
            _logger.warning(
                "corpus_rerun.hmm_written_share_unreadable", path=path, error=str(error)
            )
            continue
        for tf, entry in (record.get("null_gate") or {}).items():
            present = entry.get("object_present", {})
            out[tf] = {column: present[column] for column in sorted(hmm & present.keys())}
    return out


# ---------------------------------------------------------------------------
# Measured inputs (the real implementations behind Deps)
# ---------------------------------------------------------------------------

_ROW_COUNTS_SQL = """
SELECT m.timeframe, c.idx, (date_trunc('month', m."timestamp" AT TIME ZONE 'UTC'))::date,
       count(*)
FROM market_data_ohlcv_tradeable m
JOIN unnest(%s::text[], %s::int[], %s::timestamptz[]) AS c(symbol, idx, floor_ts)
  ON c.symbol = m.symbol
WHERE m.timeframe = ANY(%s) AND m."timestamp" >= c.floor_ts AND m."timestamp" < %s
GROUP BY 1, 2, 3
"""
_CHUNK_INTERVAL_SQL = """
SELECT time_interval FROM timescaledb_information.dimensions
WHERE hypertable_name = %s AND dimension_type = 'Time'
"""
_DB_LOAD_SQL = """
SELECT (SELECT count(*) FROM pg_stat_activity
         WHERE state = 'active' AND pid <> pg_backend_pid() AND datname = current_database()),
       xact_commit, blks_read, blks_hit, tup_inserted, tup_fetched
FROM pg_stat_database WHERE datname = current_database()
"""


_ANY_COMPLETED_UNIT_SQL = (
    "SELECT EXISTS (SELECT 1 FROM provenance_batch WHERE target_table = %s "
    "AND status = 'completed')"
)
_COMPLETED_KEYS_SQL = (
    "SELECT batch_key FROM provenance_batch WHERE batch_key = ANY(%s) AND status = 'completed'"
)
# The stored rows of the units a run would adopt, on the planner's (tf, chunk, month) grid.
_ADOPTABLE_ROWS_SQL = """
WITH c AS (SELECT * FROM unnest(%s::text[], %s::int[], %s::text[]) AS c(symbol, idx, tf)),
u AS (SELECT * FROM unnest(%s::text[], %s::int[], %s::timestamptz[], %s::timestamptz[])
        AS u(tf, idx, lo, hi))
SELECT m.tf, c.idx, (date_trunc('month', m.bar_ts AT TIME ZONE 'UTC'))::date, count(*)
FROM feature_vectors m
JOIN c ON c.symbol = m.symbol AND c.tf = m.tf
JOIN u ON u.tf = m.tf AND u.idx = c.idx AND m.bar_ts >= u.lo AND m.bar_ts < u.hi
GROUP BY 1, 2, 3
"""


def _combined(results: Iterable[tuple[int, str]]) -> tuple[int, str]:
    """Several commands' (returncode, output) as one: the first non-zero code, outputs joined."""
    found = list(results)
    code = next((rc for rc, _ in found if rc), 0)
    return code, "\n".join(out for _, out in found)


def adoptable_units(
    specs: Sequence[Any], completed: set[str], chunks: Sequence[tuple[str, ...]]
) -> list[tuple[str, int, datetime, datetime]]:
    """(tf, chunk index, range_start, range_end) of every planned unit whose identity is
    already completed: the run will skip and adopt exactly these, so only their rows are on disk
    for good. A unit stored under another identity (another code key, APR or input) is
    replaced: its new rows are growth, and the old space comes back only after a VACUUM."""
    # An intraday unit holds only the 5m tier's names of its chunk, so its chunk is found by any
    # one of its symbols (all share one chunk), not by the whole tuple.
    index = {s: i for i, chunk in enumerate(chunks) for s in chunk}
    return [
        (spec.tf, index[spec.symbols[0]], spec.range_start, spec.range_end)
        for spec in specs
        if spec.batch_key in completed
    ]


@dataclasses.dataclass(frozen=True)
class UnitCounts:
    """One timeframe's planned units and how many of them the run adopts: a unit whose
    batch_key is completed is skipped and adopted, every other one computes."""

    planned: int
    adopt: int

    @property
    def compute(self) -> int:
        return self.planned - self.adopt

    def as_record(self) -> dict[str, int]:
        return {"planned": self.planned, "adopt": self.adopt, "compute": self.compute}


def unit_counts(specs: Sequence[Any], completed: set[str]) -> dict[str, UnitCounts]:
    """UnitCounts per timeframe of the planned units, from the one planning pass."""
    planned = Counter(spec.tf for spec in specs)
    adopt = Counter(spec.tf for spec in specs if spec.batch_key in completed)
    return {tf: UnitCounts(planned[tf], adopt[tf]) for tf in sorted(planned)}


@dataclasses.dataclass(frozen=True)
class Adoption:
    """What a new run would adopt: the stored rows of its adoptable units (not growth), the unit
    counts per timeframe and the plan's digest-blind symbols (bar digest absent in some range,
    so a revision there renames a unit only through its bar count; the same set feature_complete
    reports). `units` is empty when feature_vectors holds no completed unit at all: nothing is
    adoptable and the full scope is not planned to count it."""

    rows: RowCounts
    units: Mapping[str, UnitCounts]
    digest_blind_symbols: int = 0


def stored_row_counts(
    conn: Any,
    settings: Any,
    horizon: datetime,
    chunks: Sequence[tuple[str, ...]],
    intraday: frozenset[str],
    planned: Callable[..., tuple[list[Any], set[str]]] | None = None,
    timeframes: Sequence[str] | None = None,
) -> Adoption:
    """The rows already stored that the run would adopt, as RowCounts (not growth), and the unit
    counts of the same planning pass. Plans the full scope (the run's `timeframes` when given)
    only when feature_vectors has a completed unit at all."""
    with conn.cursor() as cur:
        cur.execute(_ANY_COMPLETED_UNIT_SQL, (_FEATURE_TABLE,))
        if not cur.fetchone()[0]:
            return Adoption(RowCounts({}), {})
    if planned is None:
        from services.backfill_feature_factory import planned_units as planned
    specs, blind = planned(settings, conn, horizon, timeframes)
    with conn.cursor() as cur:
        cur.execute(_COMPLETED_KEYS_SQL, ([spec.batch_key for spec in specs],))
        completed = {key for (key,) in cur.fetchall()}
    counts = unit_counts(specs, completed)
    units = adoptable_units(specs, completed, chunks)
    if not units:
        return Adoption(RowCounts({}), counts, len(blind))
    from services.backfill_feature_factory import _chunk_for

    # The names each timeframe stores per chunk: an intraday unit owns only the 5m tier's.
    names = [
        (s, i, tf)
        for tf in sorted({u[0] for u in units})
        for i, chunk in enumerate(chunks)
        for s in _chunk_for(tf, chunk, intraday)
    ]
    with conn.cursor() as cur:
        cur.execute(
            _ADOPTABLE_ROWS_SQL,
            (
                [s for s, _, _ in names],
                [i for _, i, _ in names],
                [t for _, _, t in names],
                [u[0] for u in units],
                [u[1] for u in units],
                [u[2] for u in units],
                [u[3] for u in units],
            ),
        )
        rows = RowCounts({(tf, int(i), month): int(n) for tf, i, month, n in cur.fetchall()})
    return Adoption(rows, counts, len(blind))


def fetch_row_counts(
    conn: Any,
    chunks: Sequence[tuple[str, ...]],
    starts: Mapping[str, datetime],
    horizon: datetime,
    timeframes: Sequence[str],
    intraday: frozenset[str],
) -> RowCounts:
    """Tradeable bars per (tf, symbol chunk, month) from each name's proven start to the horizon:
    the rows the rebuild will write, as the planner counts them. 1d counts every name; an
    intraday timeframe only the 5m tier's (names outside it have bars but no features)."""
    from services.backfill_feature_factory import NO_FLOOR, _chunk_for

    cells: dict[tuple[str, int, date], int] = {}
    for tfs in (
        [tf for tf in timeframes if tf == "1d"],
        [tf for tf in timeframes if tf != "1d"],
    ):
        if not tfs:
            continue
        names = [
            (s, i) for i, chunk in enumerate(chunks) for s in _chunk_for(tfs[0], chunk, intraday)
        ]
        with conn.cursor() as cur:
            cur.execute(
                _ROW_COUNTS_SQL,
                (
                    [s for s, _ in names],
                    [i for _, i in names],
                    [starts.get(s, NO_FLOOR) for s, _ in names],
                    tfs,
                    horizon,
                ),
            )
            cells.update({(tf, int(i), month): int(n) for tf, i, month, n in cur.fetchall()})
    return RowCounts(cells)


def counts_record(counts: RowCounts) -> list[list[Any]]:
    return [[tf, i, m.isoformat(), n] for (tf, i, m), n in sorted(counts.cells.items())]


def counts_from_record(record: Sequence[Sequence[Any]]) -> RowCounts:
    return RowCounts({(tf, int(i), date.fromisoformat(m)): int(n) for tf, i, m, n in record})


def chunk_interval(conn: Any) -> timedelta:
    with conn.cursor() as cur:
        cur.execute(_CHUNK_INTERVAL_SQL, (_FEATURE_TABLE,))
        row = cur.fetchone()
    if row is None or not isinstance(row[0], timedelta):
        raise RuntimeError(f"{_FEATURE_TABLE} has no time dimension interval")
    return row[0]


def db_load(conn: Any) -> dict[str, int]:
    with conn.cursor() as cur:
        cur.execute(_DB_LOAD_SQL)
        names = (
            "other_active",
            "xact_commit",
            "blks_read",
            "blks_hit",
            "tup_inserted",
            "tup_fetched",
        )
        return dict(zip(names, (int(v) for v in cur.fetchone())))


_SCRATCH_SCHEMA = "corpus_rerun_scratch"
_COMPRESSION_SETTINGS_SQL = """
SELECT attname, segmentby_column_index, orderby_column_index, orderby_asc
FROM timescaledb_information.compression_settings WHERE hypertable_name = %s
"""


def measure_compression(conn: Any, symbols: Sequence[str], tf: str) -> dict[str, Any]:
    """Copy the stored rows of (symbols, tf) into a scratch hypertable with feature_vectors'
    own chunk interval and compression settings, compress it, and return the stored bytes
    before and after and their ratio. The scratch table is dropped whatever happens;
    feature_vectors itself is only read, so no chunk a later unit needs is compressed."""
    from psycopg import sql

    table = sql.Identifier(_SCRATCH_SCHEMA, f"ratio_{uuid.uuid4().hex[:12]}")
    with conn.cursor() as cur:
        cur.execute(_COMPRESSION_SETTINGS_SQL, (_FEATURE_TABLE,))
        settings = cur.fetchall()
    segment = [a for a, seg, _o, _asc in sorted(settings, key=lambda r: r[1] or 0) if seg]
    order = [
        f"{a} {'ASC' if asc else 'DESC'}"
        for a, _s, o, asc in sorted(settings, key=lambda r: r[2] or 0)
        if o
    ]
    if not segment or not order:
        raise RuntimeError(f"{_FEATURE_TABLE} has no compression settings to copy")
    interval = chunk_interval(conn)
    try:
        with conn.cursor() as cur:
            cur.execute(
                sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(_SCRATCH_SCHEMA))
            )
            cur.execute(
                sql.SQL("CREATE TABLE {} (LIKE {} INCLUDING DEFAULTS INCLUDING INDEXES)").format(
                    table, sql.Identifier(_FEATURE_TABLE)
                )
            )
            cur.execute(
                "SELECT create_hypertable(%s::regclass, 'bar_ts', chunk_time_interval => %s)",
                (table.as_string(conn), interval),
            )
            cur.execute(
                sql.SQL(
                    "ALTER TABLE {} SET (timescaledb.compress, timescaledb.compress_segmentby = "
                    "{}, timescaledb.compress_orderby = {})"
                ).format(table, sql.Literal(", ".join(segment)), sql.Literal(", ".join(order)))
            )
            cur.execute(
                sql.SQL(
                    "INSERT INTO {} SELECT * FROM {} WHERE symbol = ANY(%s) AND tf = %s"
                ).format(table, sql.Identifier(_FEATURE_TABLE)),
                (list(symbols), tf),
            )
            rows = cur.rowcount
            cur.execute("SELECT hypertable_size(%s::regclass)", (table.as_string(conn),))
            before = int(cur.fetchone()[0] or 0)
            cur.execute(
                "SELECT count(compress_chunk(c)) FROM show_chunks(%s::regclass) c",
                (table.as_string(conn),),
            )
            cur.execute("SELECT hypertable_size(%s::regclass)", (table.as_string(conn),))
            after = int(cur.fetchone()[0] or 0)
    finally:
        with conn.cursor() as cur:
            cur.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(table))
    return {
        "rows": rows,
        "uncompressed_bytes": before,
        "compressed_bytes": after,
        "ratio": before / after if rows and after else None,
    }


def run_command(argv: Sequence[str], cwd: Path) -> tuple[int, str]:
    """Run one gate or writer as its own process from the worktree; (exit code, output tail)."""
    done = subprocess.run(list(argv), cwd=cwd, capture_output=True, text=True)
    return done.returncode, (done.stdout + done.stderr)[-OUTPUT_TAIL_CHARS:]


def systemctl(verb: str, unit: str) -> str:
    """The first line systemctl prints for `verb unit` (enabled, disabled, active, inactive...)."""
    done = subprocess.run(["systemctl", verb, unit], capture_output=True, text=True)
    lines = (done.stdout or done.stderr).strip().splitlines()
    return lines[0] if lines else ""


_HOLD_MOVES_SQL = """
SELECT (SELECT count(*) FROM bar_derivation_batch b
         WHERE b.started_at >= %(since)s OR b.finished_at >= %(since)s),
       (SELECT count(*) FROM ohlcv_load l WHERE l.loaded_at >= %(since)s AND l.destination <> 'raw')
"""


def hold_breaks(conn: Any, since: datetime, units: Sequence[str]) -> list[str]:
    """Why the timer hold since `since` (the pin gate's start) is broken; empty when it is not.
    The Python twin of guarded_run_common.sh hold_continuity_gate's database and journal halves
    (the timers' present state is pin_checks' own timer check): no bar_derivation_batch and no
    canonical ohlcv_load since then, and no system journal entry for a blocking timer or its
    service since then, with a journal that provably reaches back before it (an empty or rotated
    journal cannot prove a hold)."""
    breaks: list[str] = []
    with conn.cursor() as cur:
        cur.execute(_HOLD_MOVES_SQL, {"since": since})
        batches, loads = cur.fetchone()
    if batches or loads:
        breaks.append(f"{batches} bar_derivation_batch rows and {loads} canonical ohlcv_load rows")
    at = f"@{int(since.timestamp())}"
    base = ["journalctl", "--system", "-q", "--no-pager", "--utc", "-o", "short-iso"]
    before = subprocess.run([*base, "--until", at, "-n", "1"], capture_output=True, text=True)
    if before.returncode != 0 or not before.stdout.strip():
        breaks.append("the system journal holds nothing before the pin gate or cannot be read")
        return breaks
    if not units:
        return [*breaks, "no blocking timer is pinned, so no hold can be proven"]
    args = [arg for unit in units for arg in ("-u", unit)]
    events = subprocess.run([*base, "--since", at, *args], capture_output=True, text=True)
    if events.returncode != 0:
        breaks.append(f"the journal cannot be read: {events.stderr.strip()[:200]}")
    elif lines := events.stdout.strip().splitlines():
        breaks.append(f"{len(lines)} journal entries for the blocking units, first: {lines[0]}")
    return breaks


def fetcher_lock_free(dsn: str) -> bool:
    """Probe the bar-history fetch lock: acquire and release at once. A held lock (the bar
    reconciliation audit, the coverage rebuild or a manual backfill) means bars can move under the
    run."""
    from scripts.infrastructure.backfill._fetcher_lock import FetcherLock

    lock = FetcherLock(dsn, holder="corpus-rerun-pin-gate")
    try:
        return lock.acquire()
    finally:
        lock.close()


def module_files() -> list[str]:
    import services
    import services.backfill_feature_factory as writer

    return [str(services.__file__), str(writer.__file__)]


_IC_UNIVERSE_READERS = ("services.ic_measure", "src.intelligence.research.snapshot")
_UNIVERSE_SOURCE_ATTR = "UNIVERSE_SOURCE"
# The corpus computes both timeframes over the membership (1d) and its 5m tier (5m).
_CORPUS_TIMEFRAMES = ("1d", "5m")


def check_ic_universe_aligned(import_module: Callable[[str], Any] = importlib.import_module) -> Any:
    """Blocks the corpus rerun while the IC measurement reads another universe than the corpus
    computes (todo 609 blocker I1), per timeframe. ic_measure and research S0 each declare, as a
    module-level `UNIVERSE_SOURCE` mapping timeframe to reader, where a timeframe's universe comes
    from; for every corpus timeframe it must be `snapshot.membership_inputs`, the reader of the
    point-in-time membership mask. A module that cannot be imported, has no mapping, or lacks a
    timeframe or declares another reader fails
    with the module and timeframe named; the check never raises."""
    from services import rebuild_preconditions as rp
    from src.intelligence.research.snapshot import membership_inputs

    problems: list[str] = []
    for name in _IC_UNIVERSE_READERS:
        try:
            module = import_module(name)
        except Exception as error:
            problems.append(f"{name} cannot be imported ({type(error).__name__}: {error})")
            continue
        declared = getattr(module, _UNIVERSE_SOURCE_ATTR, None)
        if not isinstance(declared, dict):
            problems.append(f"{name} declares no {_UNIVERSE_SOURCE_ATTR} (reads the flags)")
            continue
        for tf in _CORPUS_TIMEFRAMES:
            if tf not in declared:
                problems.append(f"{name} declares no {tf} universe (reads the flags)")
            elif declared[tf] is not membership_inputs:
                problems.append(f"{name}.{_UNIVERSE_SOURCE_ATTR}[{tf!r}] is not membership_inputs")
    detail = (
        "ic_measure and research S0 read the membership universe for every corpus timeframe"
        if not problems
        else "; ".join(problems) + " (todo 609 blocker I1: the IC universe differs from the "
        "corpus universe)"
    )
    return rp.CheckResult("ic_universe_aligned", not problems, detail)


def _rebuild_symbols(conn: Any) -> list[str]:
    """The 1d rebuild's symbols: the corpus universe less ETF contracts, sorted."""
    from services.backfill_feature_factory import filter_etf_contracts
    from services.corpus_universe import corpus_universe

    return sorted({c.symbol for c in filter_etf_contracts(corpus_universe(conn), None)})


def rebuild_precondition_results(
    conn: Any,
    settings: Settings,
    includes_intraday: bool,
    disk: Mapping[str, int],
    as_of: datetime | None = None,
) -> list[Any]:
    """Every D-32 rebuild precondition (services/rebuild_preconditions.py run_all) on the live
    inputs; raises RebuildPreconditionFailure naming every failure."""
    from services import rebuild_preconditions as rp
    from services.backfill_feature_factory import filter_etf_contracts, get_target_timeframes
    from services.corpus_universe import corpus_universe

    cfg = load_config_service_sync(conn)
    tfs = get_target_timeframes(cfg)
    symbols = _rebuild_symbols(conn)
    intraday_symbols = sorted(
        {c.symbol for c in filter_etf_contracts(corpus_universe(conn, intraday=True), None)}
    )
    markers = rp.fetch_landed_markers(conn)
    grid = bool(markers.pop("grid_marker", False))
    with conn.cursor() as cur:
        cur.execute(
            "SELECT name FROM unnest(%s::text[]) AS name WHERE to_regclass(name) IS NOT NULL",
            (sorted(rp.DROPS_DUE_BEFORE_REBUILD),),
        )
        present = {name for (name,) in cur.fetchall()}
    decision_path = rp._PROJECT_ROOT / TODO445_DECISION_PATH
    decision = json.loads(decision_path.read_text()).get("todo445_decision")
    ic_universe = check_ic_universe_aligned()
    try:
        results = rp.run_all(
            bar_scan=(
                rp.fetch_bar_verdict_inputs(conn, intraday_symbols, tfs, now=as_of)
                if includes_intraday
                else None
            ),
            empty_history_spans=(
                rp.fetch_empty_history_spans(conn, tfs) if includes_intraday else []
            ),
            grid_marker_present=grid,
            grid_marker_detail="",
            d2_scan=rp.fetch_d2_inputs(conn, symbols, now=as_of, held=rp.fetch_held_verdicts(conn)),
            final_landed_markers=rp.fetch_final_landed_markers(),
            todo445_decision=decision,
            configured_tfs=tfs,
            dependency_markers=markers,
            present_relations=present,
            disk=disk,
            process_lines=rp.fetch_process_lines(),
            resumable_log_evidence="",
            includes_intraday=includes_intraday,
        )
    except rp.RebuildPreconditionFailure as failure:
        raise rp.RebuildPreconditionFailure([*failure.results, ic_universe]) from None
    if not ic_universe.ok:
        raise rp.RebuildPreconditionFailure([*results, ic_universe])
    return [*results, ic_universe]


@dataclasses.dataclass
class Deps:
    """Every effect the runner has besides corpus_run and corpus_run_step, injectable for tests."""

    settings: Any
    conn: Any
    python: str
    worktree: Path
    spool_root: Path
    run_data_gate: Callable[..., Any]
    run_stage: Callable[..., dict[str, Any]]
    planned_units: Callable[
        ..., tuple[list[Any], set[str]]
    ]  # (settings, conn, horizon, timeframes)
    # (target_table, run_id) -> the blocking-status provenance rows of the table under any other run
    stored_units: Callable[[str, str], list[Any]]
    symbol_chunks: Callable[[str], list[tuple[str, ...]]]  # by timeframe: the tier for intraday
    # symbol -> the tradeable 1d bars the stage computes (from the proven start) before the horizon
    history_bars: Callable[[datetime], Mapping[str, int]]
    run_command: Callable[[Sequence[str], Path], tuple[int, str]]
    git_head: Callable[[Path], str]
    toplevel: Callable[[], Path]
    identity: Callable[[], dict[str, str]]  # {"code_key", "apr_hash"} as this process reads them
    module_files: Callable[[], list[str]]
    fetcher_lock_free: Callable[[], bool]
    systemctl: Callable[[str, str], str]
    service_of: Callable[
        [str], str
    ]  # timer -> the service it triggers (systemd, not a guessed name)
    no_live_run: Callable[[], Any]
    # (includes_intraday, disk, as_of): as_of None judges verdict age at now; a time judges it then
    preconditions: Callable[[bool, Mapping[str, int], datetime | None], list[Any]]
    # (since, units): why the hold since `since` is broken (empty: unbroken), the Python twin of
    # guarded_run_common.sh hold_continuity_gate's journal and database halves (todo 722)
    hold_breaks: Callable[[datetime, Sequence[str]], list[str]]
    free_bytes: Callable[[], int]
    wal_bytes: Callable[[], int]
    chunk_interval: Callable[[], timedelta]
    db_load: Callable[[], dict[str, int]]
    apr_value: Callable[[str], Any]
    measure_compression: Callable[[Sequence[str], str], dict[str, Any]]
    object_columns: frozenset[str]
    applicable: Callable[[str], frozenset[str]]
    read_json: Callable[[Path], Any]
    member_months: Callable[[], Mapping[str, tuple[int, bool]]]  # symbol -> (months, ever in tier)
    monotonic: Callable[[], float] = time.monotonic


# ---------------------------------------------------------------------------
# The runner
# ---------------------------------------------------------------------------


class StepRefused(RuntimeError):
    """A step that may not start (upstream not completed, unknown step); nothing was written."""


class StepFailed(RuntimeError):
    """A step ran and failed; its summary is stored on the failed corpus_run_step row."""

    def __init__(self, message: str, summary: Mapping[str, Any]):
        super().__init__(message)
        self.summary = {"error": message, **summary}


def run_scope(run: CorpusRun) -> str:
    """The scope the run records (`--data-gate-scope` at --new-run): it picks the chain, the
    timeframes and the data gate. A run that records none, or an unknown one, refuses."""
    scope = run.measured.get(DATA_GATE_SCOPE_KEY)
    if scope not in DATA_GATE_SCOPES:
        raise StepRefused(
            f"run {run.run_id} records no valid scope {scope!r}; "
            f"create the run with --data-gate-scope {{{','.join(DATA_GATE_SCOPES)}}}"
        )
    return str(scope)


_SELF_COMPLETED = object()  # a handler that completed its own step (data_gate's transaction)


class CorpusRerun:
    # The pilot's tf scope. The scalars are the source of truth (round 10): a scope change
    # or a test override touches them, and PILOT_TFS derives for the set-semantics consumers
    # (column screen, unit list, compression measures, G6 expected_tfs). The staging reads
    # the named scalars, so no tuple order can silently swap the daily stage and the hour
    # probe.
    PILOT_DAILY_TF = "1d"
    PILOT_HOURLY_TF = "1h"
    PILOT_TFS = (PILOT_DAILY_TF, PILOT_HOURLY_TF)

    @property
    def pilot_tfs(self) -> tuple[str, ...]:
        """The tfs this run's pilot computes: 1d alone at scope `1d`, 1d and 1h at scope `all`."""
        return (self.PILOT_DAILY_TF,) if self.scope == SCOPE_1D else self.PILOT_TFS

    def __init__(self, run: CorpusRun, store: RunStore, deps: Deps, apr: CorpusRerunApr):
        self.run = run
        self.store = store
        self.deps = deps
        self.apr = apr
        self.scope = run_scope(run)
        self.steps = build_steps(run.spans, self.scope)
        self.by_name = {step.name: step for step in self.steps}
        self.handlers = self._step_handlers()
        unhandled = sorted({step.kind for step in self.steps} - set(self.handlers))
        if unhandled:  # a step kind added to the DAG without a handler fails at construction
            raise ValueError(f"step kind(s) without a handler: {unhandled}")

    @property
    def run_tfs(self) -> list[str]:
        """The timeframes this run computes and judges: 1d alone at scope `1d`, the APR target
        set at scope `all`. Every step reads its tfs here, so a `1d` run never counts, plans or
        measures an intraday unit."""
        return [DAILY_TF] if self.scope == SCOPE_1D else self.apr_tfs()

    def _step_handlers(self) -> dict[str, Callable[[Step], Any]]:
        """The one table from a step kind to the method that runs it (never a name lookup, so a
        helper cannot be mistaken for a step and a mistyped kind fails at construction)."""
        return {
            DATA_GATE: self._step_data_gate,
            PIN_GATE: self._step_pin_gate,
            PILOT: self._step_pilot,
            STAGE_1D: self._step_stage_1d,
            SPAN: self._step_span,
            FEATURE_COMPLETE: self._step_feature_complete,
            IC_MEASURE: self._step_ic_measure,
            D19_BOUND: self._step_d19_bound,
            CANARY_STEP: self._step_canary,
        }

    # -- bookkeeping -----------------------------------------------------------

    def execute(self, name: str) -> dict[str, Any]:
        """Run one step: a no-op on a completed step, a refusal before any write when its
        upstream is not completed, otherwise started -> completed or failed."""
        step = self.by_name.get(name)
        if step is None:
            raise StepRefused(f"unknown step {name!r}; steps: {', '.join(self.by_name)}")
        stored = self.store.step(self.run.run_id, name)
        if stored is not None and stored.status == "completed":
            _logger.info("corpus_rerun.step_already_completed", step=name)
            return stored.summary
        if step.upstream is not None:
            upstream = self.store.step(self.run.run_id, step.upstream)
            if upstream is None or upstream.status != "completed":
                state = "has not run" if upstream is None else f"is {upstream.status}"
                raise StepRefused(
                    f"step {name} refused: its upstream step {step.upstream} {state} "
                    f"under run {self.run.run_id}"
                )
        if step.kind == SPAN or (step.kind in INTRADAY_STEP_KINDS and self.scope == SCOPE_ALL):
            self._require_intraday_verdict(step)
        self.store.begin(self.run.run_id, name)
        _logger.info("corpus_rerun.step_started", step=name, run_id=self.run.run_id)
        started = self.deps.monotonic()
        try:
            summary = self.handlers[step.kind](step)
        except StepFailed as failure:
            failure.summary["seconds"] = round(self.deps.monotonic() - started, 1)
            self._finish(name, "failed", failure.summary, str(failure))
            self._record(step, "failure")
            _logger.error("corpus_rerun.step_failed", step=name, error=str(failure))
            raise
        except Exception as error:
            detail = f"{type(error).__name__}: {error}"
            self._finish(name, "failed", {"error": detail}, detail)
            self._record(step, "failure")
            _logger.error("corpus_rerun.step_error", step=name, error=str(error))
            raise
        if summary is not _SELF_COMPLETED:
            summary["seconds"] = round(self.deps.monotonic() - started, 1)
            self._finish(name, "completed", summary, "")
        self._record(step, "success")
        _logger.info("corpus_rerun.step_completed", step=name)
        stored = self.store.step(self.run.run_id, name)
        return {} if stored is None else stored.summary

    def _finish(self, name: str, status: str, summary: Mapping[str, Any], detail: str) -> None:
        """store.finish; when the row cannot be written, say so loudly before the error goes up,
        since the row would otherwise read `started` with no trace of how the step ended."""
        try:
            self.store.finish(self.run.run_id, name, status, summary)
        except Exception as error:
            report_unrecorded_step(self.run.run_id, name, status, detail, error)
            raise

    def through(self, name: str) -> None:
        """Every step in order up to and including `name`; stops at the first failure."""
        if name not in self.by_name:
            raise StepRefused(f"unknown step {name!r}")
        for step in self.steps:
            self.execute(step.name)
            if step.name == name:
                return

    @staticmethod
    def _record(step: Step, status: str) -> None:
        JOB_COMPLETED_TOTAL.add(1, {"job": f"{_JOB}.{step.kind}", "status": status})

    # -- data_gate -------------------------------------------------------------

    def _require_intraday_verdict(self, step: Step) -> None:
        """Refuse an intraday step unless the stored data_gate verdict was judged over scope
        `all`; a 1d-only verdict, or one recorded without a scope, never unlocks 5m compute."""
        verdict = self.store.step(self.run.run_id, DATA_GATE)
        scope = verdict.summary.get("scope") if verdict is not None else None
        if scope != SCOPE_ALL:
            raise StepRefused(
                f"step {step.name} refused: it computes intraday features and the data_gate "
                f"verdict of run {self.run.run_id} was judged over scope {scope!r}, not "
                f"{SCOPE_ALL!r}"
            )

    def _step_data_gate(self, step: Step) -> Any:
        result = self.deps.run_data_gate(
            self.deps.conn,
            self.deps.settings,
            self.apr,
            horizon=self.run.horizon,
            scope=self.scope,
        )
        record = result.as_record()
        refusal = data_gate_refusal(result)
        if refusal:
            raise StepFailed(refusal, record)
        summary = {k: v for k, v in record.items() if k != "failing_name_years"}
        summary["seconds"] = 0.0
        self.store.complete_data_gate(self.run.run_id, step.name, record, result.caveat, summary)
        return _SELF_COMPLETED

    # -- pin_gate --------------------------------------------------------------

    def pin_checks(self, upcoming: Step) -> list[dict[str, Any]]:
        """Every pin check, each recorded whether it passes or not."""
        d, run = self.deps, self.run
        checks: list[dict[str, Any]] = []

        def check(name: str, ok: bool, detail: str) -> None:
            checks.append({"name": name, "ok": bool(ok), "detail": detail})

        here = d.toplevel()
        check("worktree", here == d.worktree, f"running in {here}; the run's worktree {d.worktree}")
        head = d.git_head(d.worktree)
        check("head", head == run.code_commit, f"HEAD {head}; pinned {run.code_commit}")
        identity = d.identity()
        check(
            "code_key",
            identity["code_key"] == run.code_key,
            f"rebuild code key {identity['code_key']}; pinned {run.code_key}",
        )
        check(
            "apr_hash",
            identity["apr_hash"] == run.apr_hash,
            f"APR hash {identity['apr_hash']}; pinned {run.apr_hash}",
        )
        outside = [f for f in d.module_files() if not Path(f).resolve().is_relative_to(d.worktree)]
        check(
            "imports",
            not outside,
            (
                f"imported outside the worktree: {outside}"
                if outside
                else "services imports from the worktree"
            ),
        )
        free = d.fetcher_lock_free()
        check("fetcher_lock", free, "FetcherLock free" if free else "FetcherLock is held")
        for timer in self.apr.blocking_timers:
            enabled = d.systemctl("is-enabled", timer)
            try:
                service = d.service_of(timer)
            except QuiesceError as error:
                check(f"timer:{timer}", False, str(error))
                continue
            active = d.systemctl("is-active", service)
            check(
                f"timer:{timer}",
                timer_is_quiet(enabled, active),
                f"{timer} is {enabled or 'unknown'}; {service} is {active or 'unknown'}",
            )
        if upcoming.kind in (PILOT, STAGE_1D, SPAN, PIN_GATE):
            checks.extend(self._disk_and_preconditions(upcoming))
        else:
            live = d.no_live_run()
            check(live.name, live.ok, live.detail)
        return checks

    def _require_pin(self, upcoming: Step) -> list[dict[str, Any]]:
        checks = self.pin_checks(upcoming)
        failed = [c for c in checks if not c["ok"]]
        if failed:
            raise StepFailed(
                "pin gate: " + "; ".join(f"{c['name']}: {c['detail']}" for c in failed),
                {"pin_checks": checks},
            )
        return checks

    def check_report(self, upcoming: str = PILOT) -> tuple[list[str], bool]:
        """`--check`: every refusal a launch of `upcoming` would meet, read-only and all at once: the pin
        checks (listed whole, where the gate stops at the first failures), the pinned APR keys that moved,
        and the stored units that would block the stage's units (services/corpus_rerun_check.py)."""
        from services import corpus_rerun_check as check

        d = self.deps
        checks = self.pin_checks(self.by_name[upcoming])
        pinned = self.run.measured.get("apr_values")
        diff = check.apr_diff(pinned, d.identity()["apr_values"]) if pinned is not None else []
        specs, _ = d.planned_units(
            d.settings, d.conn, self.run.horizon, self.run_tfs if self.scope == SCOPE_1D else None
        )
        planned = [
            check.UnitSpan(s.batch_key, s.tf, s.range_start, s.range_end, tuple(s.symbols))
            for s in specs
        ]
        blockers = check.find_blockers(planned, d.stored_units("feature_vectors", self.run.run_id))
        lines, ok = check.render(checks, diff, blockers)
        if pinned is None:
            lines.insert(
                -1, "note: this run recorded no pinned APR values; a moved key cannot be named"
            )
        return lines, ok

    def _step_pin_gate(self, step: Step) -> dict[str, Any]:
        return {"pin_checks": self._require_pin(self.by_name[PILOT])}

    # -- disk --------------------------------------------------------------------

    def _inputs(
        self, bytes_per_row: float | None = None, compression_ratio: float | None = None
    ) -> BudgetInputs:
        measured = self.run.measured
        return BudgetInputs(
            free_bytes_at_launch=self.run.free_bytes_at_launch,
            max_disk_fraction=self.apr.max_disk_fraction,
            bytes_per_row=max(
                float(self.apr.bytes_per_row_uncompressed),
                float(measured.get("bytes_per_row_max", 0.0)),
                bytes_per_row or 0.0,
            ),
            compression_ratio=compression_ratio or self._compression_ratio(),
            stored_bytes_per_spool_byte=self._stored_per_spool(),
            wal_bytes=self.deps.wal_bytes(),
            chunk_interval=self.deps.chunk_interval(),
        )

    def _compression_ratio(self) -> float:
        """The pilot's measured ratio once it exists; the APR seed only before the pilot."""
        measured = self.run.measured.get(COMPRESSION_RATIO_MEASURED)
        return float(measured) if measured else self.apr.compression_ratio

    def _stored_per_spool(self) -> float:
        return max(
            self.apr.stored_bytes_per_spool_byte,
            float(self.run.measured.get("stored_per_spool_max", 0.0)),
        )

    def _counts(self) -> RowCounts:
        """The rows the run still had to write at launch: the counts less the stored rows of
        the units it would adopt (stored_row_counts); every other stored row is replaced, so
        its rewrite is growth."""
        counts = counts_from_record(self.run.measured["row_counts"])
        stored = self.run.measured.get("stored_row_counts")
        return counts.minus(counts_from_record(stored)) if stored else counts

    @staticmethod
    def _tf_of_step(step: Step) -> str:
        return step.tf if step.kind == SPAN and step.tf else "1d"

    def _peak_for(self, step: Step, inputs: BudgetInputs) -> Peak:
        counts = self._counts()
        if step.kind == SPAN and step.span_index is not None:
            return span_peak(self.run.spans, step.span_index, counts, inputs)
        return daily_peak(counts, inputs)

    def _increment(self, step: Step, inputs: BudgetInputs) -> float:
        """The upcoming step's own tf in its span, less what this run already loaded of it (a
        resumed step), plus the WAL and its spools. Growth since launch already holds the
        span's earlier tfs and everything compressed."""
        tf = self._tf_of_step(step)
        lo, hi = (
            self.run.spans[step.span_index]
            if step.kind == SPAN and step.span_index is not None
            else (datetime(1970, 1, 1, tzinfo=UTC), datetime(9999, 1, 1, tzinfo=UTC))
        )
        loaded = self.store.loaded_rows(self.run.run_id, tf, lo, hi)
        return step_increment(
            self.run.spans, step.span_index, tf, self._counts(), inputs, loaded_rows=loaded
        )

    def _disk_and_preconditions(self, upcoming: Step) -> list[dict[str, Any]]:
        inputs = self._inputs()
        peak = self._peak_for(upcoming, inputs)
        increment = self._increment(upcoming, inputs)
        free_now = self.deps.free_bytes()
        growth = self.run.free_bytes_at_launch - free_now
        start = (
            self.run.spans[upcoming.span_index][0]
            if upcoming.kind == SPAN and upcoming.span_index is not None
            else datetime(1970, 1, 1, tzinfo=UTC)
        )
        if upcoming.kind == SPAN:
            tfs: tuple[str, ...] = INTRADAY_ORDER
        else:
            tfs = (DAILY_TF, *INTRADAY_ORDER) if self.scope == SCOPE_ALL else (DAILY_TF,)
        remaining_rows = self._counts().rows(start, datetime(9999, 1, 1, tzinfo=UTC), tfs)
        disk = {
            "projected_compressed_bytes": int(
                remaining_rows * inputs.bytes_per_row / inputs.compression_ratio
            ),
            "span_peak_bytes": int(peak.working_set),
            "wal_bytes": int(inputs.wal_bytes),
            "free_bytes": int(free_now),
            "reserve_bytes": int(self.apr.disk_reserve_bytes),
        }
        checks = [
            {
                "name": "fraction_limit",
                "ok": growth + increment <= inputs.limit_bytes,
                "detail": (
                    f"growth since launch {growth / 1e9:,.0f} GB + {upcoming.name} increment "
                    f"{increment / 1e9:,.0f} GB vs limit {inputs.limit_bytes / 1e9:,.0f} GB"
                ),
            }
        ]
        as_of = None
        pin = self.store.step(self.run.run_id, PIN_GATE)
        if upcoming.kind != PIN_GATE and pin is not None and pin.status == "completed":
            # todo 722, widened to every span step: after the pin gate the timers are held, so no
            # audit refreshes a verdict and a multi-day stage would outlive any age window. The
            # verdicts are judged as of the pin gate, and the hold since then must be unbroken
            # (no derivation batch, no canonical load, no journal entry for a blocking unit).
            if pin.started_at is None:
                raise StepFailed("pin gate: the completed pin_gate step has no start time", {})
            units = [u for t in self.apr.blocking_timers for u in (t, self.deps.service_of(t))]
            breaks = self.deps.hold_breaks(pin.started_at, units)
            checks.append(
                {
                    "name": "hold_since_pin_gate",
                    "ok": not breaks,
                    "detail": (
                        "; ".join(breaks)
                        + f": the bars may have moved since the pin gate ({pin.started_at}); "
                        "start a new run"
                        if breaks
                        else f"held since the pin gate ({pin.started_at}): verdicts judged as of it"
                    ),
                }
            )
            as_of = pin.started_at
        try:
            intraday = upcoming.kind != STAGE_1D and self.scope == SCOPE_ALL
            results = self.deps.preconditions(intraday, disk, as_of)
        except Exception as error:
            results = getattr(error, "results", None)
            if results is None:
                raise
        checks += [{"name": r.name, "ok": r.ok, "detail": r.detail} for r in results]
        return checks

    def _guard(self) -> UnitDiskGuard:
        return UnitDiskGuard(
            free_bytes_at_launch=self.run.free_bytes_at_launch,
            max_disk_fraction=self.apr.max_disk_fraction,
            reserve_bytes=self.apr.disk_reserve_bytes,
            wal_bytes=self.deps.wal_bytes(),
            stored_bytes_per_spool_byte=self._stored_per_spool(),
            free_bytes=self.deps.free_bytes,
        )

    def _merge_measured(self, patch: Mapping[str, Any]) -> None:
        self.store.merge_measured(self.run.run_id, patch)
        self.run = dataclasses.replace(self.run, measured={**self.run.measured, **patch})

    def _measure_stage(self, summary: Mapping[str, Any]) -> None:
        """Fold a stage's measured maxima into corpus_run.measured (the guard's ratio and the
        projections use the largest seen in the run)."""
        measured = self.run.measured
        self._merge_measured(
            {
                "bytes_per_row_max": max(
                    float(measured.get("bytes_per_row_max", 0.0)), summary["bytes_per_row_max"]
                ),
                "stored_per_spool_max": max(
                    float(measured.get("stored_per_spool_max", 0.0)),
                    summary["stored_per_spool_max"],
                ),
            }
        )

    # -- the rebuild stages ----------------------------------------------------

    def _stage(self, **kwargs: Any) -> dict[str, Any]:
        timeframes = kwargs.get("timeframes")
        if self.scope == SCOPE_1D and (not timeframes or set(timeframes) != {DAILY_TF}):
            # No path of a `1d` run reaches an intraday unit, whatever the caller asks.
            raise StepRefused(
                f"run {self.run.run_id} has scope {SCOPE_1D!r}: its stages compute {DAILY_TF} "
                f"only, not {timeframes!r}"
            )
        summary = self.deps.run_stage(
            settings=self.deps.settings,
            symbols=None,
            db_conn=self.deps.conn,
            n_workers=int(self.deps.apr_value(_WORKERS_KEY)),
            horizon=self.run.horizon,
            spool_root=self.deps.spool_root,
            run_id=self.run.run_id,
            disk_guard=self._guard(),
            **kwargs,
        )
        self._measure_stage(summary)
        return summary

    def stage_problems(self, summary: Mapping[str, Any]) -> list[str]:
        """Why a stage's executed scope is not complete under this run (empty when it is)."""
        problems: list[str] = []
        for key in ("units_failed", "units_abandoned"):
            if summary.get(key):
                problems.append(f"{key} {summary[key]}")
        if summary.get("disk_refused"):
            problems.append(f"disk_refused {summary['disk_refused']}")
        scope = list(summary["scope_batch_keys"])
        adopted = {a["batch_key"]: a["adopted_from_run_id"] for a in summary.get("adopted", [])}
        rows = self.store.completed_rows(scope)
        missing = [k for k in scope if k not in rows]
        foreign = [
            f"{k} (run {rows[k]})"
            for k in scope
            if k in rows and not belongs_to_run(rows[k], k, self.run.run_id, adopted)
        ]
        if missing:
            problems.append(f"{len(missing)} units without a completed row: {missing[:20]}")
        if foreign:
            problems.append(f"{len(foreign)} units completed under another run: {foreign[:20]}")
        return problems

    def _step_stage_1d(self, step: Step) -> dict[str, Any]:
        pins = self._require_pin(step)
        summary = self._stage(timeframes=["1d"])
        problems = self.stage_problems(summary)
        if problems:
            raise StepFailed("stage_1d incomplete: " + "; ".join(problems), dict(summary))
        return {**summary, "pin_checks": pins}

    def _step_span(self, step: Step) -> dict[str, Any]:
        assert step.span_index is not None and step.tf is not None
        pins = self._require_pin(step)
        span = self.run.spans[step.span_index]
        summary = self._stage(timeframes=[step.tf], span=span)
        problems = self.stage_problems(summary)
        if step.tf == INTRADAY_ORDER[-1]:
            # After the span's last tf the compression bound has passed its end: every chunk
            # ending by then (short of the open chunk, which never compresses) is compressed.
            open_floor = datetime(self.run.horizon.year, 1, 1, tzinfo=UTC)
            left = self.store.uncompressed_chunks(min(span[1], open_floor))
            if left:
                problems.append(f"{len(left)} chunks ending by {span[1]:%Y-%m-%d} uncompressed")
        if problems:
            raise StepFailed(f"{step.name} incomplete: " + "; ".join(problems), dict(summary))
        return {**summary, "pin_checks": pins}

    # -- pilot -----------------------------------------------------------------

    def _accumulate_pilot_stage(
        self, prefix: str, summary: Mapping[str, Any], seconds: float
    ) -> dict[str, float] | None:
        """Fold this invocation's stage into the run's pilot measurement under `prefix` and return the
        running figures: wall seconds, units and rows loaded over every invocation, the largest bytes
        per row and stored per spool seen. The per-unit time is cumulative seconds over cumulative
        LOADED units, the figure an uninterrupted pilot gives. `seconds` is the stage call alone (the
        sample's setup is outside it). An invocation that loaded nothing adds no seconds (it adopted
        or refused; there was no work to time). The remaining bias is upward, the safe side for a
        schedule: a unit that failed after computing cost time but loaded nothing, so its seconds
        stay in the numerator while the unit is counted once, when a resume loads it. The stage call also
        ends with a fixed cost no unit caused: `compression_bound` replans the whole corpus, about 600 s
        a call on 2026-11-26 (last unit loaded to rebuild_complete: 602 s and 600 s), spread here over
        the units that call loaded. Both biases are upward, so the per-unit time and the stage_1d
        projection are a pessimistic bound (9.4 h against about 6.8 h for that run once the two tails are taken out). A pilot that loaded
        no unit in any recorded invocation has no time to give: None, and the step inherits the
        timing of the run its units were all adopted from, or refuses (_inherited_pilot_timing)."""
        prior = self.run.measured
        loaded = int(summary["units_loaded"])
        record = {
            f"{prefix}_seconds": float(prior.get(f"{prefix}_seconds", 0.0))
            + (seconds if loaded else 0.0),
            f"{prefix}_units_loaded": int(prior.get(f"{prefix}_units_loaded", 0)) + loaded,
            f"{prefix}_rows_loaded": int(prior.get(f"{prefix}_rows_loaded", 0))
            + int(summary["rows_loaded"]),
            f"{prefix}_bytes_per_row_max": max(
                float(prior.get(f"{prefix}_bytes_per_row_max", 0.0)), summary["bytes_per_row_max"]
            ),
            f"{prefix}_stored_per_spool_max": max(
                float(prior.get(f"{prefix}_stored_per_spool_max", 0.0)),
                summary["stored_per_spool_max"],
            ),
        }
        self._merge_measured(record)
        return pilot_stage_figures(record, prefix)

    def _inherited_pilot_timing(
        self, untimed: Mapping[str, Mapping[str, Any]], summary: Mapping[str, Any]
    ) -> tuple[str, dict[str, dict[str, float]]]:
        """The timing of the pilot stages no recorded invocation loaded (`untimed`, prefix to stage
        summary), inherited when every unit of each was adopted from one other run: (that run, its
        figures per prefix), read from its own pilot's measured record. The adopted rows are the
        rows that run computed and timed, so its per-unit time, bytes per row and stored per spool
        are the measurement of this work. Refused, never defaulted: a stage with a unit this run
        loaded (killed after the loads, before the step recorded its timing), units adopted from
        more than one run, or a source without a completed pilot measurement of that stage."""
        names = ", ".join(untimed)
        owners: set[str | None] = set()
        for stage in untimed.values():
            adopted = {
                a["batch_key"]: a.get("adopted_from_run_id") for a in stage.get("adopted", [])
            }
            scope = stage.get("scope_batch_keys", [])
            if not scope or any(adopted.get(k, self.run.run_id) == self.run.run_id for k in scope):
                # clearing the run's units with scripts/ops/ops_corpus_supersede_run_rows.py lets
                # a resume compute and time them
                cleared = sorted({str(o) for o in adopted.values()} - {self.run.run_id})
                raise StepFailed(
                    f"pilot: no {names} unit was loaded in any recorded invocation, nothing to "
                    "time; clear the units with ops_corpus_supersede_run_rows.py and resume: "
                    + (
                        f"they were adopted from run(s) {', '.join(cleared)}, clear those"
                        if cleared
                        else "this run's own units"
                    ),
                    summary,
                )
            owners |= {adopted[k] for k in scope}
        if len(owners) != 1 or None in owners:
            raise StepFailed(
                f"pilot: no {names} unit was loaded and the units were adopted from "
                f"{len(owners)} runs ({', '.join(sorted(map(str, owners)))}), not one run whose "
                "pilot timing can be inherited",
                summary,
            )
        (source,) = owners
        assert source is not None
        record = self.store.pilot_measured(source)
        figures = {
            prefix: pilot_stage_figures(record, prefix) if record is not None else None
            for prefix in untimed
        }
        missing = [prefix for prefix, f in figures.items() if f is None]
        if missing:
            raise StepFailed(
                f"pilot: no {names} unit was loaded and every unit was adopted from run {source}, "
                f"which has no completed pilot measurement of {', '.join(missing)} to inherit",
                summary,
            )
        return source, {prefix: f for prefix, f in figures.items() if f is not None}

    def _step_pilot(self, step: Step) -> dict[str, Any]:
        pins = self._require_pin(step)
        d = self.deps
        load_before = d.db_load()
        # The 1d pilot sample is a rule (ledger 2026-11-22d, services/corpus_pilot_sample.py): the
        # names are computed as whole chunks, so the unit identities stay the full run's and
        # stage_1d adopts them. Refused here, before any compute, when too few members qualify.
        try:
            chunks = d.symbol_chunks(self.PILOT_DAILY_TF)
            sample = pilot_rule.pilot_sample(d.history_bars(self.run.horizon), self.run.run_id)
            sample_chunks = pilot_rule.sample_chunk_indices(sample, chunks)
        except (pilot_rule.PilotSampleShort, ValueError) as error:
            raise StepFailed(f"pilot sample: {error}", {"pin_checks": pins}) from error
        t0 = d.monotonic()  # the stage alone: the sample's setup is a fixed cost, not a unit's
        daily = self._stage(timeframes=[self.PILOT_DAILY_TF], chunk_indices=sample_chunks)
        t1 = d.monotonic()
        # Recorded before any later refusal, so a resumed pilot measures the whole pilot, not its
        # last invocation (the 2026-11-26 resume divided 9 computed units' time by all 63 chunks).
        daily_stage = self._accumulate_pilot_stage("pilot_1d", daily, t1 - t0)
        hourly = self._pilot_hourly_unit() if self.scope == SCOPE_ALL else None
        t2 = d.monotonic()
        hourly_stage = (
            self._accumulate_pilot_stage("pilot_1h", hourly, t2 - t1)
            if hourly is not None and hourly["units_total"]
            else None
        )
        load_after = d.db_load()
        summary: dict[str, Any] = {
            "pin_checks": pins,
            "stage_1d_sample": daily,
            "pilot_sample": {
                "names": len(sample),
                "chunks": sample_chunks,
                "min_bars": pilot_rule.PILOT_MIN_BARS,
                "min_judged_names": pilot_rule.PILOT_MIN_JUDGED_NAMES,
            },
            "proven_start_disclosure": self._proven_start_disclosure(),
        }
        problems = self.stage_problems(daily)
        if self.scope == SCOPE_ALL:
            summary["s1_1h_unit"] = hourly
            if hourly is None or not hourly["units_total"]:
                problems.append("no 1h unit of symbol chunk 0 inside span 1")
            else:
                problems += self.stage_problems(hourly)
        if not daily["units_total"]:
            problems.append("the pilot sample's chunks have no 1d unit")
        if problems:
            raise StepFailed("pilot units: " + "; ".join(problems), summary)
        # Every unit is complete but no recorded invocation loaded one of a stage: either a kill
        # after the loads, before the step recorded its timing (refused), or a stage whose units
        # were all adopted from one earlier run (its pilot's timing is inherited and disclosed).
        # Every gate below still runs on the rows, adopted or not.
        untimed = {
            prefix: stage
            for prefix, stage, figures in (
                ("pilot_1d", daily, daily_stage),
                ("pilot_1h", hourly or {}, hourly_stage),
            )
            if figures is None and (prefix == "pilot_1d" or self.scope == SCOPE_ALL)
        }
        inherited_from = None
        if untimed:
            inherited_from, inherited = self._inherited_pilot_timing(untimed, summary)
            daily_stage = inherited.get("pilot_1d", daily_stage)
            hourly_stage = inherited.get("pilot_1h", hourly_stage)
        assert daily_stage is not None

        # 1d screens the sample; an intraday timeframe the 5m-tier names of chunk 0, so the screen
        # and the compute gate never name a (symbol, tf) the stage did not compute.
        pilot_names_by_tf = {
            tf: tuple(sample) if tf == self.PILOT_DAILY_TF else d.symbol_chunks(tf)[0]
            for tf in self.pilot_tfs
        }
        # the screen counts stored rows: the sample floor in bars less the rows the rebuild skips
        daily_floor = [
            "--min-name-rows",
            str(pilot_rule.min_stored_rows(int(d.apr_value(_FIRST_ROW_KEY)))),
            "--min-judged-names",
            str(pilot_rule.PILOT_MIN_JUDGED_NAMES),
        ]
        # G6 in the pilot too: a NULL-share fault shows in the pilot hour, not after days
        # One screen per timeframe over the names that timeframe computed (all of chunk 0 for 1d).
        screens = [
            [d.python, str(COLUMN_SCREEN), "--null-gate", "--tf", tf]
            + (daily_floor if tf == self.PILOT_DAILY_TF else [])
            + [arg for symbol in pilot_names_by_tf[tf] for arg in ("--symbol", symbol)]
            for tf in self.pilot_tfs
        ]
        units = [f"{s}:{tf}" for tf in self.pilot_tfs for s in pilot_names_by_tf[tf]]
        gates = {
            "G1-G3": _combined(d.run_command(argv, d.worktree) for argv in screens),
            "G4-G5": d.run_command(
                [d.python, str(PILOT_COMPUTE_GATE), "--units", *units], d.worktree
            ),
        }
        summary["gates"] = {
            name: {"returncode": rc, "output": out} for name, (rc, out) in gates.items()
        }

        # The stages measured: 1d always, the 1h unit only at scope `all` (a `1d` run measures,
        # extrapolates and re-projects stage_1d alone; its intraday terms are not judged).
        stages = [daily] if hourly is None else [daily, hourly]
        measured: dict[str, Any] = {
            "pilot_hmm_written_share": hmm_written_share(gates["G1-G3"][1]),
            "pilot_bytes_per_row_1d": daily_stage["bytes_per_row"],
            "pilot_stored_per_spool": max(
                daily_stage["stored_per_spool"],
                hourly_stage["stored_per_spool"] if hourly_stage else 0.0,
            ),
            "pilot_seconds_1d_unit": round(daily_stage["seconds_per_unit"], 1),
            # None when this run timed its own pilot (a resume after a superseded inheritance
            # overwrites the earlier disclosure rather than keep it)
            "pilot_timing_inherited_from": inherited_from,
        }
        counts = self._counts()
        every = (datetime(1970, 1, 1, tzinfo=UTC), datetime(9999, 1, 1, tzinfo=UTC))
        # stage_1d's every planned 1d unit (this invocation's scope plus the units out of it), at the
        # measured time per loaded unit: the unit count, not the chunk count, so a chunk of several
        # units (a span split) projects right.
        units_1d = daily["units_total"] + daily["units_out_of_scope"]
        measured["extrapolated_seconds"] = {
            "stage_1d": round(daily_stage["seconds_per_unit"] * units_1d, 0)
        }
        if hourly_stage is not None:
            measured["pilot_bytes_per_row_intraday"] = hourly_stage["bytes_per_row"]
            measured["pilot_seconds_1h_unit"] = round(hourly_stage["seconds_per_unit"], 1)
            measured["extrapolated_seconds"] |= {
                tf: round(hourly_stage["seconds_per_row"] * counts.rows(*every, (tf,)), 0)
                for tf in INTRADAY_ORDER
            }
        # The real compressed-to-uncompressed ratio of the pilot's rows (the 6.0 seed is the
        # plan-only preview's fallback); the smaller of the 1d and 1h ratios is the conservative
        # one for every later projection.
        compression = {
            tf: d.measure_compression(pilot_names_by_tf[tf], tf) for tf in self.pilot_tfs
        }
        measured["pilot_compression"] = compression
        ratios = [c["ratio"] for c in compression.values() if c.get("ratio")]
        if len(ratios) != len(compression):
            raise StepFailed("pilot: no compression ratio measured", {**summary, **measured})
        measured[COMPRESSION_RATIO_MEASURED] = min(ratios)
        measured["pilot_db_load"] = {
            "before": load_before,
            "after": load_after,
            "delta": {
                k: load_after[k] - load_before[k] for k in load_before if k != "other_active"
            },
        }
        self._merge_measured(measured)
        summary["measured"] = measured

        objects = self._object_gate(
            [k for stage in stages for k in stage["scope_batch_keys"]], list(self.pilot_tfs)
        )
        summary["gates"]["G6-objects"] = objects
        failed_gates = [name for name, (rc, _) in gates.items() if rc != 0]
        if objects["failing"]:
            failed_gates.append("G6-objects")
        if failed_gates:
            raise StepFailed(f"pilot gates failed: {', '.join(failed_gates)}", summary)
        larger = max(
            measured["pilot_bytes_per_row_1d"], measured.get("pilot_bytes_per_row_intraday", 0.0)
        )
        inputs = self._inputs(
            bytes_per_row=larger, compression_ratio=measured[COMPRESSION_RATIO_MEASURED]
        )
        peaks = project(self.run.spans, counts, inputs)
        summary["reprojection"] = [p.as_record() for p in peaks]
        over = overflowing(peaks, inputs)
        if over:
            remedy = (
                "spans (spans are immutable: start a new run, which plans more spans)"
                if self.run.spans
                else "stage_1d peak (a 1d run has no spans: free disk, then start a new run)"
            )
            raise StepFailed(
                f"the pilot's measured bytes per row and compression ratio overflow the run's "
                f"{remedy}:\n" + format_peaks(peaks, inputs.limit_bytes),
                summary,
            )
        return summary

    def _pilot_hourly_unit(self) -> dict[str, Any] | None:
        """One 1h unit of symbol chunk 0 in the first Jan-1 aligned year of span 1 that holds
        one (scope `all` only); s1.1h later skips it as completed."""
        span_start, span_end = self.run.spans[0]
        hourly: dict[str, Any] | None = None
        year = span_start.year
        while datetime(year, 1, 1, tzinfo=UTC) < span_end:
            bounds = (datetime(year, 1, 1, tzinfo=UTC), datetime(year + 1, 1, 1, tzinfo=UTC))
            hourly = self._stage(timeframes=[self.PILOT_HOURLY_TF], span=bounds, chunk_indices=[0])
            if hourly["units_total"]:
                break
            year += 1
        return hourly

    def _proven_start_disclosure(self) -> dict[str, Any]:
        """Owner disclosure (ledger 2026-11-21b): the names whose compute start is pushed past
        their last membership month by the proven start's coverage rule, from the stored data
        gate verdict's list and `universe_membership` (read only)."""
        from services.corpus_rerun_data_gate import proven_start_disclosure

        verdict = self.store.step(self.run.run_id, DATA_GATE)
        names = (verdict.summary if verdict is not None else {}).get(
            "names_member_before_proven_start", []
        )
        return proven_start_disclosure(names, self.deps.member_months())

    # -- feature_complete ---------------------------------------------------------

    def _step_feature_complete(self, step: Step) -> dict[str, Any]:
        d, run_id = self.deps, self.run.run_id
        tfs = self.run_tfs
        specs, blind = d.planned_units(
            d.settings, d.conn, self.run.horizon, tfs if self.scope == SCOPE_1D else None
        )
        keys = [spec.batch_key for spec in specs]
        rows = self.store.completed_rows(keys)
        adoptions = self.store.adoptions(run_id)
        missing = [k for k in keys if k not in rows]
        foreign = [
            {"batch_key": k, "run_id": rows[k]}
            for k in keys
            if k in rows and not belongs_to_run(rows[k], k, run_id, adoptions)
        ]
        open_rows = [{"batch_key": k, "status": s} for k, s in self.store.open_rows(run_id)]
        for summary in self.store.completed_summaries(run_id).values():
            blind |= set(summary.get("digest_blind_symbols") or ())
            for part in ("stage_1d_sample", "s1_1h_unit"):
                blind |= set((summary.get(part) or {}).get("digest_blind_symbols") or ())
        screens = {
            tf: d.run_command([d.python, str(COLUMN_SCREEN), "--null-gate", "--tf", tf], d.worktree)
            for tf in tfs
        }
        summary = {
            "units_planned": len(keys),
            "units_missing": missing,
            "units_foreign": foreign,
            "open_rows": open_rows,
            "digest_blind_symbols": sorted(blind),
            "column_screen": {
                tf: {"returncode": rc, "output": out} for tf, (rc, out) in screens.items()
            },
        }
        problems = []
        if missing:
            problems.append(f"{len(missing)} planned units have no completed row")
        if foreign:
            problems.append(f"{len(foreign)} units completed under another run and not adopted")
        if open_rows:
            problems.append(f"{len(open_rows)} started or failed rows under the run")
        if blind:
            problems.append(f"{len(blind)} digest-blind symbols")
        failing = [tf for tf, (rc, _) in screens.items() if rc != 0]
        if failing:
            problems.append(f"column screen (G1-G3, G6 null share) fails on {failing}")
        objects = self._object_gate(keys, tfs)
        summary["object_share"] = objects
        if objects["failing"]:
            problems.append(f"{len(objects['failing'])} object or event column shares fail")
        if problems:
            raise StepFailed("feature_complete: " + "; ".join(problems), summary)
        return summary

    def _object_gate(self, batch_keys: Sequence[str], tfs: Sequence[str]) -> dict[str, Any]:
        """object_share_gate over these units' unit_stats, judging every tf in `tfs`."""
        return object_share_gate(
            self.store.unit_stats(batch_keys),
            self.deps.object_columns,
            self.deps.applicable,
            self.apr.max_null_fraction,
            tfs,
        )

    def apr_tfs(self) -> list[str]:
        return list(self._json_apr(_TARGET_TFS_KEY))

    # -- ic_measure, d19_bound, canary -------------------------------------------

    def _caveats(self) -> list[dict[str, Any]]:
        """corpus_run.caveats as stored now (the data gate appended to it after load)."""
        return list(self.store.load_run(self.run.run_id).caveats)

    def _step_ic_measure(self, step: Step) -> dict[str, Any]:
        from services.ic_measure import (
            _DEFAULT_JOBS,
            TARGET_TABLE,
            active_jobs,
            job_replace_where,
            job_writer,
        )

        pins = self._require_pin(step)
        d = self.deps
        report_path = d.spool_root.parent / "corpus_rerun" / f"ic_measure_{self.run.run_id}.json"
        argv = [
            d.python,
            "-m",
            "services.ic_measure",
            "--run-id",
            self.run.run_id,
            "--report",
            str(report_path),
        ]
        if self.scope == SCOPE_1D:  # ic_measure's default is every tf of its horizons APR
            argv += [arg for tf in self.run_tfs for arg in ("--tf", tf)]
        rc, out = d.run_command(argv, d.worktree)
        summary: dict[str, Any] = {
            "pin_checks": pins,
            "returncode": rc,
            "output": out,
            "report": str(report_path),
            "caveats": self._caveats(),
        }
        if rc != 0:
            raise StepFailed(f"ic_measure exited {rc}", summary)
        outcomes = {o["unit_key"]: o for o in d.read_json(report_path)["outcomes"]}
        # Scope `all` judges every tf of the horizons APR (ic_measure's default); `1d` only 1d.
        only = {DAILY_TF} if self.scope == SCOPE_1D else None
        horizons = {
            tf: {int(h) for h in hs}
            for tf, hs in self._json_apr(_IC_HORIZONS_KEY).items()
            if only is None or tf in only
        }
        adopted, problems = [], []
        if only and only - set(horizons):  # a scope tf without horizons would check nothing
            problems.append(f"{sorted(only - set(horizons))} has no horizons in {_IC_HORIZONS_KEY}")
        for job in active_jobs(list(_DEFAULT_JOBS), []):
            for tf in horizons:
                unit_key = bulk_load_unit_key(
                    job_writer(job), TARGET_TABLE, tf, job_replace_where(job, tf)
                )
                problem, adoption = self._ic_unit(job, tf, outcomes.get(unit_key), unit_key)
                if problem:
                    problems.append(problem)
                if adoption:
                    adopted.append(adoption)
        summary["adopted"] = adopted
        # Every expected (tf, horizon) has POOLED unstratified rows (the proposer units, whose
        # rows the checks above tie to this run), and no unexpected horizon does.
        present = self.store.pooled_lookaheads()
        for tf, expected in sorted(horizons.items()):
            have = set(present.get(tf, {}))
            if expected - have:
                problems.append(f"tf {tf}: no POOLED rows at lookaheads {sorted(expected - have)}")
            if have - expected:
                problems.append(f"tf {tf}: unexpected lookaheads {sorted(have - expected)}")
        summary["pooled_lookaheads"] = {
            tf: sorted(v) for tf, v in present.items() if only is None or tf in only
        }
        if problems:
            raise StepFailed("ic_measure units: " + "; ".join(problems), summary)
        return summary

    def _ic_unit(
        self, job: str, tf: str, outcome: Mapping[str, Any] | None, unit_key: str
    ) -> tuple[str | None, dict[str, Any] | None]:
        """(problem, adoption) for one ic_measure unit. Adopted only when this run's ic_measure
        reported it skipped (its identity was completed before the run computed it) and the
        unit's one completed row is exactly that batch_key; a loaded unit must be the run's own.
        A unit another writer completed mid-window matches neither and fails."""
        name = f"{job}/{tf}"
        if outcome is None:
            return f"{name}: no outcome in the ic_measure report", None
        rows = self.store.unit_completed(unit_key)
        if len(rows) != 1:
            return f"{name}: {len(rows)} completed rows", None
        batch_key, owner = rows[0]
        if batch_key != outcome["batch_key"]:
            return f"{name}: the completed row {batch_key[:12]} is not the reported unit", None
        if outcome["status"] == "skipped":
            if owner == self.run.run_id:
                return None, None
            return None, {
                "unit_key": unit_key,
                "batch_key": batch_key,
                "adopted_from_run_id": owner,
            }
        if outcome["status"] in ("loaded", "replaced") and owner == self.run.run_id:
            return None, None
        return f"{name}: {outcome['status']} and completed under run {owner}", None

    def _json_apr(self, key: str) -> Any:
        value = self.deps.apr_value(key)
        return json.loads(value) if isinstance(value, str) else value

    def _step_d19_bound(self, step: Step) -> dict[str, Any]:
        oos = self.deps.apr_value(_OOS_START_KEY)
        oos_start = (
            oos
            if isinstance(oos, datetime)
            else datetime.fromisoformat(str(oos).replace("Z", "+00:00"))
        )
        count, first = self.store.rows_reaching(
            oos_start, self.run_tfs if self.scope == SCOPE_1D else None
        )
        summary = {"oos_start": oos_start.isoformat(), "rows_reaching": count, "first": first}
        if count:
            raise StepFailed(f"{count} {_IC_TABLE} rows reach oos_start (D-19)", summary)
        return summary

    def _step_canary(self, step: Step) -> dict[str, Any]:
        d = self.deps
        argv = [d.python, str(CANARY), "--run-id", self.run.run_id]
        if self.scope == SCOPE_1D:  # the canary's default is every tf of the target APR
            argv += [arg for tf in self.run_tfs for arg in ("--tf", tf)]
        rc, out = d.run_command(argv, d.worktree)
        summary = {"returncode": rc, "output": out, "caveats": self._caveats()}
        if rc != 0:
            raise StepFailed(f"canary exited {rc}", summary)
        return summary


# ---------------------------------------------------------------------------
# Wiring and the CLI
# ---------------------------------------------------------------------------


# The same value as backfill_feature_factory.NO_IDLE_TIMEOUT_OPTIONS (a test holds them equal).
# Not imported: importing the factory sets up its own log file first, and setup_service_logging
# keeps the first path, so the runner would log outside corpus_rerun.log.
_NO_IDLE_TIMEOUT_OPTIONS = "-c idle_session_timeout=0 -c idle_in_transaction_session_timeout=0"


def _connect(settings: Settings) -> Any:
    """The runner's one connection: it sits idle, holding the run lock, while a step's child runs
    for hours or days, so both idle timeouts are off for its session (2026-12-04: run 0380ad27's
    step row could not be written after its 5.1 h IC measure)."""
    return psycopg.connect(settings.database_url, autocommit=True, options=_NO_IDLE_TIMEOUT_OPTIONS)


def current_identity(conn: Any) -> dict[str, Any]:
    """The rebuild code key and the APR hash as THIS process's code reads them (the worktree's
    when run from it), with the pinned keys and their values for the record."""
    from services.backfill_feature_factory import build_feature_factory_config, rebuild_code_key

    cfg = load_config_service_sync(conn)
    horizons = cfg.get_sync(_IC_HORIZONS_KEY)
    horizons = json.loads(horizons) if isinstance(horizons, str) else horizons
    keys = pinned_apr_keys(horizons or {})
    values = {key: cfg.get_sync(key) for key in keys}
    missing = sorted(k for k, v in values.items() if v is None)
    return {
        "code_key": rebuild_code_key(),
        "apr_hash": apr_hash(values, build_feature_factory_config(cfg)),
        "apr_keys": keys,
        "apr_values": values,
        "apr_unseeded": missing,
    }


def stage_history_bars(factory: Any, settings: Settings, conn: Any, horizon: datetime) -> dict:
    """The pilot's qualifying history of every universe name: bars from its proven start (the
    stage's floor, `NO_FLOOR` when it has none) before the horizon."""
    universe = [symbol for chunk in factory.symbol_chunks(settings, conn, "1d") for symbol in chunk]
    starts = factory.proven_starts(conn, universe)
    floors = {symbol: starts.get(symbol, factory.NO_FLOOR) for symbol in universe}
    return pilot_rule.fetch_history_bars(conn, horizon, floors)


def real_deps(settings: Settings, conn: Any, worktree: Path) -> Deps:
    from services import backfill_feature_factory as factory
    from services import corpus_rerun_data_gate as gate
    from services import rebuild_preconditions as rp
    from src.intelligence.features.contract.registry import default_registry

    cfg = load_config_service_sync(conn)
    logs = main_logs_dir()
    registry = default_registry()
    return Deps(
        settings=settings,
        conn=conn,
        python=sys.executable,
        worktree=worktree.resolve(),
        spool_root=logs / "rebuild_spool",
        run_data_gate=gate.run_data_gate,
        run_stage=factory.run_rebuild_stage,
        planned_units=factory.planned_units,
        stored_units=lambda table, run_id: fetch_stored_units(conn, table, run_id),
        member_months=lambda: gate.fetch_member_months(conn),
        symbol_chunks=lambda tf: factory.symbol_chunks(settings, conn, tf),
        history_bars=lambda horizon: stage_history_bars(factory, settings, conn, horizon),
        run_command=run_command,
        git_head=lambda path: _git(["rev-parse", "HEAD"], path),
        toplevel=lambda: Path(_git(["rev-parse", "--show-toplevel"], Path.cwd())).resolve(),
        identity=lambda: current_identity(conn),
        module_files=module_files,
        fetcher_lock_free=lambda: fetcher_lock_free(settings.database_url),
        systemctl=systemctl,
        service_of=service_of,
        no_live_run=lambda: rp.check_no_live_run(rp.fetch_process_lines(), ""),
        preconditions=lambda intraday, disk, as_of: rebuild_precondition_results(
            conn, settings, intraday, disk, as_of
        ),
        hold_breaks=lambda since, units: hold_breaks(conn, since, units),
        free_bytes=lambda: factory.database_free_bytes(cfg),
        wal_bytes=lambda: factory.max_wal_bytes(conn),
        chunk_interval=lambda: chunk_interval(conn),
        db_load=lambda: db_load(conn),
        apr_value=lambda key: cfg.get_sync(key),
        measure_compression=lambda symbols, tf: measure_compression(conn, symbols, tf),
        object_columns=frozenset(registry.object_dependent_outputs()),
        applicable=lambda tf: frozenset(registry.applicable_outputs(tf)),
        read_json=lambda path: json.loads(path.read_text()),
    )


@dataclasses.dataclass(frozen=True)
class Plan:
    horizon: datetime
    counts: RowCounts
    stored: RowCounts
    units: Mapping[str, UnitCounts]
    digest_blind_symbols: int
    inputs: BudgetInputs
    spans: list[tuple[datetime, datetime]]
    peaks: list[Peak]


def plan_run(conn: Any, settings: Settings, horizon: datetime, scope: str) -> Plan:
    """The span plan --new-run records: counts, free space, max_wal_size, the chunk interval. A
    `1d` run counts the 1d timeframe only and plans no span (the disk plan is stage_1d's term)."""
    from services import backfill_feature_factory as factory

    if scope not in DATA_GATE_SCOPES:
        raise ValueError(f"run scope {scope!r} is not one of {DATA_GATE_SCOPES}")
    cfg = load_config_service_sync(conn)
    apr = load_corpus_rerun_apr(cfg)
    ctx = factory._stage_context(settings, conn, None, None)
    tfs = [DAILY_TF] if scope == SCOPE_1D else ctx.all_timeframes
    counts = fetch_row_counts(conn, ctx.chunks, ctx.starts, horizon, tfs, ctx.intraday)
    adoption = stored_row_counts(
        conn,
        settings,
        horizon,
        ctx.chunks,
        ctx.intraday,
        timeframes=tfs if scope == SCOPE_1D else None,
    )
    inputs = BudgetInputs(
        free_bytes_at_launch=factory.database_free_bytes(cfg),
        max_disk_fraction=apr.max_disk_fraction,
        bytes_per_row=float(apr.bytes_per_row_uncompressed),
        compression_ratio=apr.compression_ratio,
        stored_bytes_per_spool_byte=apr.stored_bytes_per_spool_byte,
        wal_bytes=factory.max_wal_bytes(conn),
        chunk_interval=chunk_interval(conn),
    )
    if scope == SCOPE_1D:
        plan = plan_daily_only(counts, inputs, stored=adoption.rows)
    else:
        plan = plan_spans(counts, inputs, stored=adoption.rows)
    return Plan(
        horizon,
        counts,
        adoption.rows,
        adoption.units,
        adoption.digest_blind_symbols,
        inputs,
        plan.spans,
        plan.peaks,
    )


def _print_plan(plan: Plan) -> None:
    total = {
        tf: plan.counts.rows(datetime(1970, 1, 1, tzinfo=UTC), plan.horizon, (tf,))
        for tf in ("1d", *INTRADAY_ORDER)
    }
    print(
        f"horizon {plan.horizon:%Y-%m-%d}; bar-based row estimate (tradeable bars from each "
        "name's proven start, not stored rows) "
        + ", ".join(f"{tf} {n:,.0f}" for tf, n in total.items())
    )
    for tf, units in plan.units.items():
        print(
            f"{tf} units: planned {units.planned:,}, adopt {units.adopt:,}, compute {units.compute:,}"
        )
    if not plan.units:
        print("units: no completed unit is stored, so every planned unit computes")
    if plan.digest_blind_symbols:
        print(
            f"digest-blind symbols {plan.digest_blind_symbols:,}: a revision in their blind ranges "
            "renames a unit only through its bar count"
        )
    print(
        f"free at launch {plan.inputs.free_bytes_at_launch / 1e9:,.0f} GB; limit "
        f"{plan.inputs.limit_bytes / 1e9:,.0f} GB; max_wal_size {plan.inputs.wal_bytes / 1e9:,.0f} GB; "
        f"chunk interval {plan.inputs.chunk_interval.days} days"
    )
    stored = sum(plan.stored.cells.values())
    print(
        f"rows of adoptable stored units (not growth) {stored:,}; compression ratio "
        f"{plan.inputs.compression_ratio:g} is the APR seed, a preview only: the pilot measures "
        "the real ratio and re-projects the spans before stage_1d"
    )
    print(
        f"{len(plan.spans)} spans: " + ", ".join(f"[{s:%Y}, {e:%Y})" for s, e in plan.spans)
        if plan.spans
        else "no spans (scope 1d: stage_1d only)"
    )
    print(format_peaks(plan.peaks, plan.inputs.limit_bytes))


def data_gate_refusal(result: Any) -> str | None:
    """Why a data gate result does not admit a run, or None. The one predicate the data_gate step and
    `--check` share, so a check cannot pass what the step would refuse."""
    if not result.ok:
        return "the data gate refused the run"
    if not result.caveat or "code" not in result.caveat:
        return "a passing data gate returned no survivorship caveat"
    return None


def new_run_check(
    conn: Any, settings: Settings, horizon: datetime, scope: str
) -> tuple[list[str], bool]:
    """`--new-run --check`: what a launch of a new run and its pilot would meet, read-only and all at
    once: the data gate, the d2_landed pin precondition (held verdicts applied), the span plan's disk
    budget and the stored units that would block the stage's units. The pin checks that need a run
    (worktree, hash) wait for one.

    d2_landed is read first: it is a few queries, the data gate is about 100 minutes. A refused d2_landed
    returns at once with the gate and the rest marked not evaluated (the launch is refused either way,
    and the check is rerun when the verdicts are fresh); only a passing d2_landed pays for the gate.
    """
    from services import corpus_rerun_check as check
    from services import rebuild_preconditions as rp
    from services.backfill_feature_factory import planned_units
    from services.corpus_rerun_data_gate import run_data_gate

    d2 = rp.check_d2_landed(
        rp.fetch_d2_inputs(conn, _rebuild_symbols(conn), held=rp.fetch_held_verdicts(conn))
    )
    if not d2.ok:
        skipped = "not evaluated: d2_landed refused first (the data gate takes about 100 minutes); rerun --check once it passes"
        return check.render(
            [
                {"name": d2.name, "ok": False, "detail": d2.detail},
                {"name": "data_gate", "ok": False, "detail": skipped},
                {"name": "span_plan", "ok": False, "detail": skipped},
            ],
            [],
            [],
        )
    gate = run_data_gate(
        conn,
        settings,
        load_corpus_rerun_apr(load_config_service_sync(conn)),
        horizon=horizon,
        scope=scope,
    )
    specs, _ = planned_units(settings, conn, horizon, [DAILY_TF] if scope == SCOPE_1D else None)
    planned = [
        check.UnitSpan(s.batch_key, s.tf, s.range_start, s.range_end, tuple(s.symbols))
        for s in specs
    ]
    blockers = check.find_blockers(planned, check.fetch_stored_units(conn, "feature_vectors", None))
    try:  # the span plan --new-run records, refused when the disk budget cannot hold it
        plan_run(conn, settings, horizon, scope)
        span_plan = {"name": "span_plan", "ok": True, "detail": "the disk budget holds the plan"}
    except SpanPlanRefused as error:
        span_plan = {"name": "span_plan", "ok": False, "detail": str(error)}
    refusal = data_gate_refusal(gate)
    checks = [
        {
            "name": "data_gate",
            "ok": refusal is None,
            "detail": f"{refusal or 'passes'}; scope {gate.scope}; failing name-years "
            f"{len(gate.failing_name_years)}; without a proven start "
            f"{len(gate.names_without_proven_start)}",
        },
        {"name": d2.name, "ok": d2.ok, "detail": d2.detail},
        span_plan,
    ]
    return check.render(checks, [], blockers)


def _data_gate_verdict(conn: Any, settings: Settings, horizon: datetime, scope: str) -> None:
    from services.corpus_rerun_data_gate import run_data_gate

    apr = load_corpus_rerun_apr(load_config_service_sync(conn))
    result = run_data_gate(conn, settings, apr, horizon=horizon, scope=scope)
    print(
        f"data_gate: {'PASS' if result.ok else 'FAIL'} (scope {result.scope}); names {result.names_checked} "
        f"(5m tier {result.intraday_names}); "
        f"failing name-years {len(result.failing_name_years)}; without a proven start "
        f"{len(result.names_without_proven_start)}; 5m-term failing name-years not gating "
        f"{len(result.failing_5m_not_gating)}; 1d residual name-years (disclosed) "
        f"{len(result.residual_1d_name_years)}; held name-years {len(result.held_name_years)}; "
        f"members before their proven start {len(result.names_member_before_proven_start)}"
    )
    for era, counts in result.eras.items():
        print(
            f"  {era}: names {counts.names}, at depth {counts.names_at_depth}, partial "
            f"{counts.names_partial}, none {counts.names_none}"
        )


def launch_measured(plan: Plan, identity: Mapping[str, Any], scope: str) -> dict[str, Any]:
    """The corpus_run.measured a new run starts with: its plan, its pinned APR and its scope."""
    return {
        "row_counts": counts_record(plan.counts),
        "stored_row_counts": counts_record(plan.stored),
        "unit_counts": {tf: units.as_record() for tf, units in plan.units.items()},
        "digest_blind_symbols": plan.digest_blind_symbols,
        "apr_keys": identity["apr_keys"],
        "apr_values": identity["apr_values"],
        "apr_unseeded": identity["apr_unseeded"],
        "plan": [p.as_record() for p in plan.peaks],
        "wal_bytes_at_launch": plan.inputs.wal_bytes,
        DATA_GATE_SCOPE_KEY: scope,
    }


def new_run(conn: Any, settings: Settings, horizon: datetime, commit: str, scope: str) -> str:
    """Plan the spans, create the pinned worktree and record the run; returns the run id."""
    plan = plan_run(conn, settings, horizon, scope)
    _print_plan(plan)
    main_root = main_checkout_root()
    commit = _git(["rev-parse", "--verify", f"{commit}^{{commit}}"], main_root)
    run_id = str(uuid.uuid4())
    worktree = run_worktree(run_id, main_root)
    _git(["worktree", "add", "--detach", str(worktree), commit], main_root)
    (worktree / ".env").symlink_to(main_root / ".env")
    (worktree / "logs").symlink_to(main_root / "logs", target_is_directory=True)
    probe = subprocess.run(
        [sys.executable, "-m", "services.corpus_rerun", "--print-identity"],
        cwd=worktree,
        capture_output=True,
        text=True,
        check=True,
    )
    identity = json.loads(probe.stdout.strip().splitlines()[-1])
    run = CorpusRun(
        run_id=run_id,
        code_commit=commit,
        code_key=identity["code_key"],
        horizon=horizon,
        apr_hash=identity["apr_hash"],
        spans=tuple(plan.spans),
        free_bytes_at_launch=plan.inputs.free_bytes_at_launch,
        caveats=(),
        measured=launch_measured(plan, identity, scope),
    )
    RunStore(conn).create_run(run)
    print(f"run {run_id} created at {commit[:12]}; worktree {worktree}")
    print(
        f"next: cd {worktree} && {sys.executable} -m services.corpus_rerun --run-id {run_id} --through canary"
    )
    return run_id


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="The corpus rerun step runner (186-31)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--new-run", action="store_true", help="plan spans, create run + worktree")
    mode.add_argument("--run-id", type=parse_run_id, help="the corpus_run to drive")
    mode.add_argument("--print-identity", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument(
        "--quiesce",
        action="store_true",
        help="disable and stop the blocking timers, record the prior set under logs/",
    )
    mode.add_argument(
        "--release", action="store_true", help="restore the set --quiesce recorded, then remove it"
    )
    mode.add_argument(
        "--close",
        type=parse_run_id,
        metavar="RUN_ID",
        help="record a started run completed (its ic_measure completed) or failed (abandoned), "
        "with --status and --reason, as a caveat; under the runner lock",
    )
    parser.add_argument("--status", choices=CLOSE_STATUSES, help="with --close: the final status")
    parser.add_argument("--reason", help="with --close: why, recorded in the run's caveat")
    parser.add_argument(
        "--plan-only",
        action="store_true",
        help="with --new-run: print the span " "plan and the data gate verdict, write nothing",
    )
    parser.add_argument(
        "--horizon",
        help="with --new-run: exclusive end, YYYY-MM-DD (default: "
        "the first day of the current UTC month)",
    )
    parser.add_argument("--commit", default="HEAD", help="with --new-run: the commit to pin")
    parser.add_argument(
        "--data-gate-scope",
        choices=DATA_GATE_SCOPES,
        help="with --new-run (required), plan-only too: `1d` gates on the 1d term alone and "
        "never unlocks the intraday steps; `all` gates on 1d and 5m. Recorded in the run",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="print every refusal a launch would meet, read-only; exits 1 if any: with --run-id "
        "(optionally --step, default pilot) that step of the run, with --new-run "
        "--data-gate-scope the data gate, d2_landed and the stored units that would block",
    )
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--step", help="with --run-id: run this one step")
    which.add_argument("--through", help="with --run-id: run every step up to and including this")
    args = parser.parse_args(argv)
    if args.check and not (args.run_id or args.new_run):
        parser.error("--check needs --run-id (a run) or --new-run (a launch)")
    if args.run_id and not (args.step or args.through or args.check):
        parser.error("--run-id needs --step, --through or --check")
    if args.check and args.through:
        parser.error("--check takes --step (the step to check), not --through")
    if args.new_run and not args.data_gate_scope:
        parser.error("--new-run needs --data-gate-scope (1d or all)")
    if args.close and not (args.status and args.reason):
        parser.error("--close needs --status and --reason")
    if (args.status or args.reason) and not args.close:
        parser.error("--status and --reason apply to --close only")
    if args.data_gate_scope and not args.new_run:
        parser.error("--data-gate-scope applies to --new-run only (a run records its own)")
    return args


class CloseRefused(RuntimeError):
    """A --close the run's recorded state does not allow; nothing was written."""


def close_caveat(
    run_status: str | None,
    steps: Mapping[str, str],
    status: str,
    reason: str,
    closed_at: datetime,
) -> dict[str, Any]:
    """The caveat a --close records, or CloseRefused. Only a started run closes. `completed`
    needs the run's IC measure completed (what the measure-reading chains judge); `failed`
    records an abandoned run from any point. Every step not completed is named in the caveat,
    so a completed run that never ran d19_bound or the canary says so."""
    if status not in CLOSE_STATUSES:
        raise CloseRefused(f"--status must be one of {CLOSE_STATUSES}, got {status!r}")
    if not reason.strip():
        raise CloseRefused("--reason is required and may not be blank")
    if run_status is None:
        raise CloseRefused("no such corpus_run")
    if run_status != "started":
        raise CloseRefused(f"the run is already {run_status!r}: only a started run closes")
    if status == "completed" and steps.get(IC_MEASURE) != "completed":
        raise CloseRefused(
            f"completed needs {IC_MEASURE} completed, it is {steps.get(IC_MEASURE, 'not run')!r}"
        )
    return {
        "code": CLOSE_CAVEAT_CODE,
        "status": status,
        "reason": reason.strip(),
        "closed_at": format_iso_ts(closed_at),
        "steps_not_completed": {k: v for k, v in sorted(steps.items()) if v != "completed"},
    }


def _live_writer_check() -> Any:
    """The rebuild_preconditions D-32a process check, minus this process and its ancestors. The
    runner lock is session level on the runner's connection: a server-side session kill frees it
    while the runner process keeps computing, so the lock alone does not prove no step is live."""
    from services import rebuild_preconditions as rp

    return rp.check_no_live_run(rp.fetch_process_lines(), "")


def _refuse(event: str, run_id: str, detail: str) -> int:
    _logger.warning(event, run_id=run_id, detail=detail)
    print(f"REFUSED: run {run_id}: {detail}", file=sys.stderr)
    return 1


def _close_command(args: argparse.Namespace, conn: Any) -> int:
    """--close: record a run completed or failed through the runner, the sole corpus_run writer,
    under the runner lock and with no writer process live, so no step of it can be running."""
    run_id = args.close
    store = RunStore(conn)
    if not store.try_lock():
        return _refuse(
            "corpus_rerun.close_refused", run_id, "another corpus rerun runner holds the lock"
        )
    live = _live_writer_check()
    if not live.ok:
        return _refuse("corpus_rerun.close_refused", run_id, live.detail)
    try:
        caveat = close_caveat(
            store.run_status(run_id),
            store.step_statuses(run_id),
            args.status,
            args.reason or "",
            datetime.now(UTC),
        )
    except CloseRefused as refused:
        return _refuse("corpus_rerun.close_refused", run_id, str(refused))
    if not store.close_run(run_id, args.status, caveat):
        return _refuse("corpus_rerun.close_refused", run_id, "closed by another writer")
    _logger.info("corpus_rerun.run_closed", run_id=run_id, **caveat)
    print(f"closed: run {run_id} {args.status} ({caveat['reason']})")
    return 0


def _quiesce_command(args: argparse.Namespace, conn: Any) -> int:
    from services import corpus_rerun_quiesce as q
    from services import rebuild_preconditions as rp

    deps = q.QuiesceDeps(
        query=systemctl,
        change=q.real_change,
        no_live_run=lambda: rp.check_no_live_run(rp.fetch_process_lines(), ""),
    )
    path = q.state_path(main_logs_dir())
    try:
        if args.quiesce:
            cfg = load_config_service_sync(conn)
            apr, wait = load_corpus_rerun_apr(cfg), load_quiesce_apr(cfg)
            q.quiesce(
                apr.blocking_timers,
                deps,
                path,
                wait_seconds=wait.wait_seconds,
                poll_seconds=wait.poll_seconds,
            )
            print(f"quiesced {len(apr.blocking_timers)} timers; the prior set is in {path}")
        else:
            restored = q.release(deps, path)
            print(f"released: {restored}" if restored else "nothing recorded; nothing to release")
    except q.QuiesceError as error:
        print(f"STOPPED: {error}", file=sys.stderr)
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    settings = Settings()
    conn = _connect(settings)
    if args.print_identity:
        try:
            print(json.dumps(current_identity(conn)))
        finally:
            conn.close()
        return 0
    setup_service_logging(str(main_logs_dir() / "corpus_rerun.log"))
    try:
        if args.close:
            return _close_command(args, conn)
        if args.quiesce or args.release:
            return _quiesce_command(args, conn)
        if args.new_run:
            from services.backfill_feature_factory import default_data_horizon

            horizon = (
                datetime.strptime(args.horizon, "%Y-%m-%d").replace(tzinfo=UTC)
                if args.horizon
                else default_data_horizon()
            )
            if args.check:  # read-only: creates no run, no worktree, no timer change
                lines, ok = new_run_check(conn, settings, horizon, args.data_gate_scope)
                print("\n".join(lines))
                return 0 if ok else 1
            if args.plan_only:
                try:
                    _print_plan(plan_run(conn, settings, horizon, args.data_gate_scope))
                except SpanPlanRefused as refused:
                    print(f"REFUSED: {refused}")
                _data_gate_verdict(conn, settings, horizon, args.data_gate_scope)
                return 0
            try:
                new_run(conn, settings, horizon, args.commit, args.data_gate_scope)
            except SpanPlanRefused as refused:
                print(f"REFUSED: {refused}", file=sys.stderr)
                return 1
            return 0
        store = RunStore(conn)
        if args.check:  # read-only: takes no lock and writes nothing
            run = store.load_run(args.run_id)
            runner = CorpusRerun(
                run,
                store,
                real_deps(settings, conn, run_worktree(run.run_id)),
                load_corpus_rerun_apr(load_config_service_sync(conn)),
            )
            lines, ok = runner.check_report(args.step or PILOT)
            print("\n".join(lines))
            return 0 if ok else 1
        if not store.try_lock():
            print("another corpus rerun runner is live (one at a time)", file=sys.stderr)
            return 1
        run_status = store.run_status(args.run_id)
        if run_status != "started":  # a closed run takes no step; --close is final
            return _refuse(
                "corpus_rerun.closed_run_refused",
                args.run_id,
                f"the run is {run_status or 'missing'}: only a started run takes steps",
            )
        run = store.load_run(args.run_id)
        apr = load_corpus_rerun_apr(load_config_service_sync(conn))
        try:
            runner = CorpusRerun(
                run, store, real_deps(settings, conn, run_worktree(run.run_id)), apr
            )
            if args.step:
                runner.execute(args.step)
            else:
                runner.through(args.through)
        except (StepRefused, StepFailed) as stop:
            print(f"STOPPED: {stop}", file=sys.stderr)
            return 1
        return 0
    finally:
        conn.close()
        flush_and_shutdown_metrics()


if __name__ == "__main__":
    raise SystemExit(main())
