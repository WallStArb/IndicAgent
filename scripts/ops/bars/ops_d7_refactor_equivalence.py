"""ops_d7_refactor_equivalence.py - the equivalence proof of the D7 verdict core refactor (todo 702).

For each of the newest stored D7 runs (integrity_monitor, monitor_type bar_integrity, one run per
training_window_end), the pre-refactor audit module (read from git at `--old-ref`, imported under
another name) and the current one judge the same names side by side on two read-only
connections that share one exported repeatable-read snapshot per report, so both read identical
data. The window and the run start are pinned to the run's first stored row. Both 1d and intraday reports run in dry-run mode
(`_verdict_report_1d`, and `_verdict_report_intraday`, the old one with coverage_drift None); nothing calls
`_write_verdicts` or `_report`, and the session itself is read only.

The proof: for every run, the old and new fact lists are identical (order, subject, check,
metric, threshold, passed, training_window_end), so are the passing and failing counts per check,
and so is the ordered sequence of reads (SQL text and arguments, digested). The coverage_cache
facts, which the nightly appends after the intraday report (`_coverage_step`), are compared from the
run's stored drift counts (`compare_coverage`). Informational: how
many of the new facts equal the stored ones of that run (a name's inputs may have changed since
the run, so a difference there is not a refactor finding).

The 1d names are the canonical 1d universe the nightly judges (execute's `active`), the holds are
the current ones, and the seam findings per name are the run's stored unexplained_seam metrics
(the seam check itself is outside the refactor, and the stored counts make the stored comparison
closer to the run).

    .venv/bin/python -m scripts.ops.bars.ops_d7_refactor_equivalence [--runs 5] [--old-ref REF]
        [--reports {1d,all}] [--out|--report logs/d7_refactor_equivalence.json] [--resume]

A stored run whose window its first row's time does not give (a same-day rerun) cannot be rebuilt:
it is skipped, listed under `skipped` in the JSON and replaced by the next older run. The JSON is
rewritten after every run, with `identical` null until the replay ends.

`--resume` continues a stopped replay from its `--out` JSON (same old ref, reports and checkout commit, not finished):
the windows already replayed or skipped are kept as they are and the rest are taken, newest first,
from the stored runs at or before the newest of them, so a D7 that ran since the stop does not
shift the set. `--report` is `--out` under the name the guarded launcher's exit record reads.

`--reports 1d` replays the 1d report alone (about 30 minutes per run; the intraday report takes hours). The
1d facts are what a corpus run's pin gate reads, so they can be proven before a nightly runs the
refactored code; it is the 1d half of the proof, never todo 702's whole proof.

Not replayed: the observability report (`_report`, the corpus checks in
bar_reconciliation_checks.py), `execute` and `_write_verdicts`. Those moved without change (an AST
comparison in the todo 702 review), and they write no verdict fact.

Exits 1 when any run differs; 2 when the old and new modules are the same file.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
from collections.abc import AsyncIterator, Callable, Iterable, Mapping, Sequence
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from types import ModuleType
from typing import Any, NamedTuple

project_root = Path(__file__).resolve().parents[3]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from services import bar_reconciliation_audit as new_audit  # noqa: E402
from services.bar_hold import held as read_held  # noqa: E402
from services.batch_support.db import load_apr_dict_async  # noqa: E402
from src.config.settings import Settings, dimension_where_clause  # noqa: E402
from src.core.database_manager import connect_with_codecs  # noqa: E402

AUDIT_PATH = "services/bar_reconciliation_audit.py"
MONITOR_TYPE = "bar_integrity"
SEAM_CHECK = "unexplained_seam"
_CANDIDATES_PER_RUN = 3  # stored runs read per run asked for, so skipped reruns can be replaced
# The reports each --reports choice replays; identical() requires every one in every summary.
REPORTS = {"1d": ("1d",), "all": ("1d", "intraday", "coverage_cache")}

_RUNS_SQL = """
SELECT training_window_end, min(evaluated_at) AS run_start FROM integrity_monitor
WHERE monitor_type = $1 GROUP BY training_window_end ORDER BY training_window_end DESC LIMIT $2
"""
_RUNS_UP_TO_SQL = """
SELECT training_window_end, min(evaluated_at) AS run_start FROM integrity_monitor
WHERE monitor_type = $1 AND training_window_end <= $3
GROUP BY training_window_end ORDER BY training_window_end DESC LIMIT $2
"""
# The first stored row per (subject, metric) of a run: the run's own, not a later re-judge.
_STORED_SQL = """
SELECT DISTINCT ON (subject, metric_name) subject, metric_name, metric_value, threshold_value,
       passed
FROM integrity_monitor WHERE monitor_type = $1 AND training_window_end = $2
ORDER BY subject, metric_name, evaluated_at
"""


def load_module(source: str, name: str) -> ModuleType:
    """Import module source text under `name`, through a temp file removed once imported."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", prefix=f"{name}_", delete=False) as handle:
        handle.write(source)
    spec = importlib.util.spec_from_file_location(name, handle.name)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {handle.name}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses resolve their annotations through sys.modules
    try:
        spec.loader.exec_module(module)
    finally:
        Path(handle.name).unlink()
    return module


def git_source(ref: str, path: str) -> str:
    return subprocess.run(
        ["git", "-C", str(project_root), "show", f"{ref}:{path}"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def current_head() -> str:
    """The commit of the checkout whose audit module is the one under proof."""
    return subprocess.run(
        ["git", "-C", str(project_root), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


# The last main commit before todo 702 landed: the pre-refactor audit file, so the proof reruns
# after the landing.
PRE_REFACTOR_REF = "2989b9610"


def _canonical(value: Any) -> Any:
    """NaN equals NaN for the comparison (a float NaN is never == itself)."""
    if isinstance(value, float) and math.isnan(value):
        return "nan"
    return value


def canonical_facts(facts: Iterable[Sequence[Any]]) -> list[tuple[Any, ...]]:
    """Facts for the old-against-new comparison: NaN equals NaN, and a value's type counts (1 is
    not 1.0, True is not 1)."""
    return [tuple((type(v).__name__, _canonical(v)) for v in fact) for fact in facts]


def _typed(value: Any) -> str:
    """A report field for the comparison with its types spelled out (1 is not 1.0, True is not 1):
    the repr of a value walked through tuples, lists and dicts with each scalar's type name."""
    if isinstance(value, dict):
        return "{" + ", ".join(f"{_typed(k)}: {_typed(v)}" for k, v in value.items()) + "}"
    if isinstance(value, (list, tuple)):
        return f"{type(value).__name__}[" + ", ".join(_typed(v) for v in value) + "]"
    return f"{type(value).__name__}:{_canonical(value)!r}"


# Compared field by field above, or wall-clock seconds that never match.
_REPORT_FIELDS_APART = frozenset({"facts", "failing_by_check", "passing_by_check", "timings"})


def compare_reports(old: Any, new: Any) -> list[str]:
    """The differences between two reports (NamedTuples): the facts in order, the per-check
    counts and every other field but the timings (empty when identical)."""
    diffs: list[str] = []
    a, b = canonical_facts(old.facts), canonical_facts(new.facts)
    if len(a) != len(b):
        diffs.append(f"fact count {len(a)} != {len(b)}")
    differing = [i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y]
    if differing:
        i = differing[0]
        diffs.append(f"{len(differing)} facts differ; first at {i}: {a[i]} != {b[i]}")
    for field in ("failing_by_check", "passing_by_check"):
        if dict(getattr(old, field)) != dict(getattr(new, field)):
            diffs.append(f"{field} {getattr(old, field)} != {getattr(new, field)}")
    old_rest, new_rest = old._asdict(), new._asdict()
    for field in sorted((old_rest.keys() | new_rest.keys()) - _REPORT_FIELDS_APART):
        if _typed(old_rest.get(field)) != _typed(new_rest.get(field)):
            diffs.append(f"{field} {old_rest.get(field)!r} != {new_rest.get(field)!r}")
    return diffs


def stored_agreement(
    facts: Iterable[Sequence[Any]], stored: Mapping[tuple[str, str], tuple[Any, Any, bool]]
) -> tuple[int, int]:
    """(new facts equal to the stored row of the same subject and check, new facts with a stored
    row): the informational comparison with the run itself."""
    equal = compared = 0
    for _type, subject, check, metric, threshold, passed, _twe in facts:
        row = stored.get((subject, check))
        if row is None:
            continue
        compared += 1
        if tuple(map(_canonical, row)) == (_canonical(metric), _canonical(threshold), passed):
            equal += 1
    return equal, compared


_STORED_SAMPLES = 10


def stored_mismatches(
    facts: Iterable[Sequence[Any]], stored: Mapping[tuple[str, str], tuple[Any, Any, bool]]
) -> dict[str, Any]:
    """Where the new facts and the run's stored rows part, per check: how many differ, a few
    samples (subject, stored, new), and how many new facts the run never wrote (a name that entered
    the universe since). These are what the landing explains by changed inputs."""
    by_check: dict[str, dict[str, Any]] = {}
    absent: dict[str, int] = {}
    for _type, subject, check, metric, threshold, passed, _twe in facts:
        row = stored.get((subject, check))
        if row is None:
            absent[check] = absent.get(check, 0) + 1
            continue
        new = (_canonical(metric), _canonical(threshold), passed)
        old = tuple(map(_canonical, row))
        if old == new:
            continue
        entry = by_check.setdefault(check, {"n": 0, "samples": []})
        entry["n"] += 1
        if len(entry["samples"]) < _STORED_SAMPLES:
            entry["samples"].append([subject, list(old), list(new)])
    return {"differ_by_check": by_check, "absent_by_check": absent}


def seam_samples(stored: Mapping[tuple[str, str], tuple[Any, Any, bool]]) -> list[str]:
    """The run's unexplained seam findings as 'SYMBOL|detail' samples, one per finding."""
    samples: list[str] = []
    for (subject, check), (metric, _threshold, _passed) in sorted(stored.items()):
        if check == SEAM_CHECK and subject.endswith("|1d") and metric:
            samples += [f"{subject.split('|', 1)[0]}|stored"] * int(metric)
    return samples


class CallLog:
    """A read-only view of a connection that digests every read's SQL and arguments in order, so
    the old and new reports are shown to issue the same reads. It has no write method: a write
    raises AttributeError."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn
        self._digest = hashlib.sha256()
        self.n_reads = 0

    def _log(self, sql: str, args: tuple[Any, ...]) -> None:
        self._digest.update(repr((sql, args)).encode())
        self.n_reads += 1

    async def fetch(self, sql: str, *args: Any) -> Any:
        self._log(sql, args)
        return await self._conn.fetch(sql, *args)

    async def fetchval(self, sql: str, *args: Any) -> Any:
        self._log(sql, args)
        return await self._conn.fetchval(sql, *args)

    async def fetchrow(self, sql: str, *args: Any) -> Any:
        self._log(sql, args)
        return await self._conn.fetchrow(sql, *args)

    def signature(self) -> tuple[int, str]:
        return self.n_reads, self._digest.hexdigest()


@asynccontextmanager
async def shared_snapshot(first: Any, second: Any) -> AsyncIterator[None]:
    """Two read-only repeatable-read transactions on one snapshot (exported by the first), so the
    old and new reports run side by side on identical data and the snapshot is held once."""
    async with first.transaction(isolation="repeatable_read", readonly=True):
        snapshot = await first.fetchval("SELECT pg_export_snapshot()")
        async with second.transaction(isolation="repeatable_read", readonly=True):
            await second.execute(f"SET TRANSACTION SNAPSHOT '{snapshot}'")
            yield


class UnpinnableRun(RuntimeError):
    """A stored run whose window its first row's time does not give (a same-day rerun): the
    replay cannot rebuild its inputs, so it skips the run and says so."""


def _pinned(
    old: ModuleType, new: ModuleType, twe: datetime, run_start: datetime, apr: Any
) -> tuple[Any, Any]:
    """The old and new windows and params at the run start: (old_window, old_integ),
    (new_window, new_integ). The two windows must agree, or the refactor changed the window: that
    is a difference and stops the proof (RuntimeError), never a skip. Both agreeing on a window
    other than the stored run's means the run cannot be rebuilt (UnpinnableRun, a skip)."""
    old_window, new_window = (
        m._Window.build(run_start, m._Params.from_apr(apr)) for m in (old, new)
    )
    if old_window.training_window_end != new_window.training_window_end:
        raise RuntimeError(
            f"run start {run_start}: the old window {old_window.training_window_end} and the new "
            f"{new_window.training_window_end} differ (a refactor difference)"
        )
    if old_window.training_window_end != twe:
        raise UnpinnableRun(
            f"run start {run_start} gives window {old_window.training_window_end}, "
            f"not the stored {twe}"
        )
    return (old_window, old._IntegrityParams.from_apr(apr)), (
        new_window,
        new._IntegrityParams.from_apr(apr),
    )


async def _side_by_side(old_call: Any, new_call: Any, conns: Sequence[Any]) -> dict[str, Any]:
    """Run the old and new report concurrently, each on its own logged connection."""
    logs = [CallLog(conn) for conn in conns]
    old_run, new_run = await asyncio.gather(old_call(logs[0]), new_call(logs[1]))
    diffs = compare_reports(old_run, new_run)
    if logs[0].signature() != logs[1].signature():
        diffs.append(f"reads differ: old {logs[0].signature()} != new {logs[1].signature()}")
    return {"run": new_run, "differences": diffs, "reads": logs[1].n_reads}


async def replay_run(
    conns: Sequence[Any],
    old: ModuleType,
    new: ModuleType,
    twe: datetime,
    run_start: datetime,
    apr: Mapping[str, Any],
    *,
    intraday: bool = True,
) -> dict[str, Any]:
    """Old and new 1d and (when `intraday`) intraday reports of one stored run, compared. `conns`
    is two connections: the old report reads on the first, the new on the second."""
    stored = {
        (r["subject"], r["metric_name"]): (r["metric_value"], r["threshold_value"], r["passed"])
        for r in await conns[0].fetch(_STORED_SQL, MONITOR_TYPE, twe)
    }
    (old_window, old_integ), (new_window, new_integ) = _pinned(old, new, twe, run_start, apr)
    clause = dimension_where_clause(new.CANONICAL_1D_DIMENSION, "i")
    seams = seam_samples(stored)
    async with shared_snapshot(*conns):
        names = await new.BarReconciliationAudit._universe(conns[0], clause)
        holds = await read_held(conns[0], "1d")
        one_d = await _side_by_side(
            lambda c: old.BarReconciliationAudit._verdict_report_1d(
                c, old_integ, old_window, names, seams, run_start, holds=holds
            ),
            lambda c: new.BarReconciliationAudit._verdict_report_1d(
                c, new_integ, new_window, names, seams, run_start, holds=holds
            ),
            conns,
        )
    summary: dict[str, Any] = {"training_window_end": str(twe), "run_start": str(run_start)}
    results = {"1d": one_d}
    if intraday:
        async with shared_snapshot(*conns):
            results["intraday"] = await _side_by_side(
                lambda c: old.BarReconciliationAudit._verdict_report_intraday(
                    c, old_integ, old_window, run_start, coverage_drift=None
                ),
                lambda c: new.BarReconciliationAudit._verdict_report_intraday(
                    c, new_integ, new_window, run_start
                ),
                conns,
            )
        summary["coverage_cache"] = compare_coverage(
            old, new, results["intraday"]["run"].names, stored, twe
        )
    for report, result in results.items():
        equal, compared = stored_agreement(result["run"].facts, stored)
        summary[report] = {
            "facts": len(result["run"].facts),
            "reads": result["reads"],
            "differences": result["differences"],
            "stored_equal": equal,
            "stored_compared": compared,
            "stored_mismatches": stored_mismatches(result["run"].facts, stored),
        }
    return summary


async def replay(
    dsn: str,
    old: ModuleType,
    n_runs: int,
    *,
    intraday: bool = True,
    checkpoint: Callable[[list[dict[str, Any]], list[dict[str, str]]], None] | None = None,
    prior: tuple[list[dict[str, Any]], list[dict[str, str]]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Replay the newest `n_runs` pinnable stored runs: an unpinnable one is skipped and listed
    (`skipped`), the next older one takes its place. `checkpoint(summaries, skipped)` runs after
    every run, so a late failure keeps every finished run. `prior` (the summaries and skips of a
    stopped replay) are kept; only the windows not in it are replayed, from the stored runs at or
    before the newest of its windows."""
    conns = [await connect_with_codecs(dsn), await connect_with_codecs(dsn)]
    try:
        for conn in conns:
            await conn.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        apr = await load_apr_dict_async(conns[0], new_audit._APR_PATTERNS)
        summaries: list[dict[str, Any]] = list(prior[0]) if prior else []
        skipped: list[dict[str, str]] = list(prior[1]) if prior else []
        seen = {s["training_window_end"] for s in [*summaries, *skipped]}
        limit = n_runs * _CANDIDATES_PER_RUN + len(seen)
        if seen:
            ceiling = max(datetime.fromisoformat(window) for window in seen)
            runs = await conns[0].fetch(_RUNS_UP_TO_SQL, MONITOR_TYPE, limit, ceiling)
        else:
            runs = await conns[0].fetch(_RUNS_SQL, MONITOR_TYPE, limit)
        for r in runs:
            if len(summaries) >= n_runs:
                break
            if str(r["training_window_end"]) in seen:
                continue
            try:
                summary = await replay_run(
                    conns,
                    old,
                    new_audit,
                    r["training_window_end"],
                    r["run_start"],
                    apr,
                    intraday=intraday,
                )
            except UnpinnableRun as error:
                skip = {"training_window_end": str(r["training_window_end"]), "reason": str(error)}
                print(json.dumps({"skipped": skip}), flush=True)
                skipped.append(skip)
            else:
                print(json.dumps(summary), flush=True)
                summaries.append(summary)
            if checkpoint is not None:
                checkpoint(summaries, skipped)
        return summaries, skipped
    finally:
        for conn in conns:
            await conn.close()


def compare_coverage(
    old: ModuleType,
    new: ModuleType,
    names: Sequence[str],
    stored: Mapping[tuple[str, str], tuple[Any, Any, bool]],
    twe: datetime,
) -> dict[str, Any]:
    """The coverage_cache facts and counts, old against new, from the run's stored drift counts.

    The replay runs the intraday report without the coverage step (the ledger rebuild takes the
    fetcher lock and minutes per name), so the facts `_coverage_step` appends are judged here:
    the old pure `coverage_cache_facts` and its counts against the new collector, over the
    report's names, with the drift each name had in the run (0 where the run wrote no row)."""
    drift = {
        subject.split("|", 1)[0]: int(metric)
        for (subject, check), (metric, _threshold, _passed) in stored.items()
        if check == "coverage_cache" and metric
    }
    old_facts = old.coverage_cache_facts(names, drift, twe)
    old_failing = sum(1 for f in old_facts if not f[5])
    out = new._FactCollector(twe)
    out.coverage_cache(names, drift)
    diffs = compare_reports(
        _Coverage(
            old_facts,
            {"coverage_cache": old_failing},
            {"coverage_cache": len(old_facts) - old_failing},
        ),
        _Coverage(
            out.facts,
            {"coverage_cache": out.failing.get("coverage_cache", 0)},
            {"coverage_cache": out.passing.get("coverage_cache", 0)},
        ),
    )
    return {"facts": len(out.facts), "drifting": len(drift), "differences": diffs}


class _Coverage(NamedTuple):
    facts: list[Any]
    failing_by_check: dict[str, int]
    passing_by_check: dict[str, int]


def identical(
    summaries: Iterable[Mapping[str, Any]], reports: Sequence[str] = REPORTS["all"]
) -> bool:
    """No differences in any of `reports` in any summary; a summary missing one raises KeyError."""
    return all(not s[report]["differences"] for s in summaries for report in reports)


def load_prior(
    path: Path, old_ref: str, reports: Sequence[str], new_head: str
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """The summaries and skips of a stopped replay, refused when they could not belong to this
    one: another old ref, report set or new-code commit (runs under two different modules would
    merge into a proof of a module that never ran as a whole), or a replay that already finished."""
    saved = json.loads(path.read_text())
    if saved.get("old_ref") != old_ref or saved.get("reports") != list(reports):
        raise SystemExit(
            f"{path} is a replay of ref {saved.get('old_ref')} reports {saved.get('reports')}, "
            f"not ref {old_ref} reports {list(reports)}: resume needs the same ones"
        )
    if saved.get("new_head") != new_head:
        raise SystemExit(
            f"{path} was replayed on commit {saved.get('new_head')}, this checkout is {new_head}: "
            "resume from the same commit (or start a new label)"
        )
    if saved.get("identical") is not None:
        raise SystemExit(
            f"{path} is a finished replay (identical {saved['identical']}): nothing to resume"
        )
    return list(saved["runs"]), list(saved["skipped"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--runs", type=int, default=5, help="the newest stored runs to replay")
    parser.add_argument(
        "--old-ref",
        default=None,
        help=f"git ref of the pre-refactor module (default {PRE_REFACTOR_REF})",
    )
    parser.add_argument(
        "--reports",
        choices=sorted(REPORTS),
        default="all",
        help="1d: the 1d report alone (the pin gate's facts); all: the whole proof",
    )
    parser.add_argument(
        "--out", "--report", dest="out", type=Path, default=None, help="write the summaries as JSON"
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="continue a stopped replay from the --out JSON (same old ref and reports)",
    )
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs must be at least 1: zero runs compare nothing and would pass")
    if args.resume and args.out is None:
        parser.error("--resume needs --out: the JSON of the stopped replay")
    ref = args.old_ref or PRE_REFACTOR_REF
    source = git_source(ref, AUDIT_PATH)
    if source == (project_root / AUDIT_PATH).read_text():
        print(f"{AUDIT_PATH} at {ref} is the current file: nothing to compare", file=sys.stderr)
        return 2
    old = load_module(source, "bar_reconciliation_audit_pre702")
    settings = Settings()
    dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    reports = REPORTS[args.reports]
    head = current_head()
    prior = load_prior(args.out, ref, reports, head) if args.resume else None

    def write(summaries: list[dict[str, Any]], skipped: list[dict[str, str]], done: bool) -> None:
        if args.out is None:
            return
        verdict = identical(summaries, reports) and len(summaries) == args.runs if done else None
        record = {
            "old_ref": ref,
            "new_head": head,
            "reports": list(reports),
            "identical": verdict,
        }
        args.out.write_text(
            json.dumps({**record, "runs": summaries, "skipped": skipped}, indent=2) + "\n"
        )

    summaries, skipped = asyncio.run(
        replay(
            dsn,
            old,
            args.runs,
            intraday="intraday" in reports,
            checkpoint=lambda runs, skip: write(runs, skip, False),
            prior=prior,
        )
    )
    verdict = identical(summaries, reports) and len(summaries) == args.runs
    write(summaries, skipped, True)
    print(
        f"old ref {ref}; reports {','.join(reports)}; runs {len(summaries)}; "
        f"skipped {len(skipped)}; identical {verdict}"
    )
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
