"""ops_audit_parallel_equivalence.py - old-versus-new proof of the parallel intraday verdict loop.

The audit module at `--old-ref` (default origin/main, imported under another name, the serial loop)
and the current checkout judge the same sample of names (`--n-names`, default 50, stratified: names
that failed grid_recompute or slot_coverage in their newest stored verdict, names with a recorded
listing end, names with splits, and the rest by a seeded draw) through `_verdict_report_intraday`
in dry-run mode: the old loop, the new loop with one worker and the new loop with `--workers`.
Nothing is written; every connection is read only. The compared fields are the ordered fact list
(subject, check, metric, threshold, passed, window end, types included), the failing and passing
dicts and every other report field (`recompute_failing`, names, sweep flag); the timings are
wall-clock seconds and never compared.

    .venv/bin/python -m scripts.ops.bars.ops_audit_parallel_equivalence [--n-names 50] [--workers 4]
        [--seed 0] [--old-ref origin/main]

The three runs read the live tables one after another (no shared snapshot reaches the worker
connections), so a load landing between them would show as a difference; run it between nightly
loads. Exits 0 when identical, 1 on any difference, 2 when the old and new files are the same.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from types import ModuleType
from typing import Any

project_root = Path(__file__).resolve().parents[3]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from scripts.ops.bars.ops_d7_refactor_equivalence import (  # noqa: E402
    AUDIT_PATH,
    compare_reports,
    git_source,
    load_module,
)
from services import bar_reconciliation_audit as new_audit  # noqa: E402
from services.batch_support.db import load_apr_dict_async  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.core.database_manager import connect_with_codecs  # noqa: E402

_FAILING_SQL = """
SELECT DISTINCT split_part(subject, '|', 1) AS symbol FROM (
  SELECT DISTINCT ON (subject, metric_name) subject, metric_name, passed FROM integrity_monitor
  WHERE monitor_type = 'bar_integrity' AND metric_name IN ('grid_recompute', 'slot_coverage')
  ORDER BY subject, metric_name, evaluated_at DESC) latest
WHERE NOT passed
"""
_SPLIT_NAMES_SQL = """
SELECT DISTINCT symbol FROM corporate_action_current
WHERE action_type IN ('split', 'reverse_split')
"""
_STRATUM_SIZE = 10


def stratified_sample(
    universe: list[str],
    strata: list[list[str]],
    n_names: int,
    seed: int,
) -> list[str]:
    """Up to `_STRATUM_SIZE` names of each stratum, then a seeded draw of the rest of the
    universe up to `n_names`; the sample keeps the universe's (sorted) order."""
    rng = random.Random(seed)
    in_universe = set(universe)
    picked: set[str] = set()
    for stratum in strata:
        pool = sorted(set(stratum) & in_universe - picked)
        picked.update(rng.sample(pool, min(_STRATUM_SIZE, len(pool))))
    rest = sorted(in_universe - picked)
    picked.update(rng.sample(rest, min(max(n_names - len(picked), 0), len(rest))))
    return sorted(picked)


def _restrict(module: ModuleType, names: list[str]) -> None:
    quoted = ", ".join("'" + n.replace("'", "''") + "'" for n in names)
    # The sample already holds 5m bars (it is drawn from the audit's own names query).
    module._INTRADAY_NAMES_SQL = (
        f"SELECT i.symbol FROM instruments i WHERE i.symbol IN ({quoted}) ORDER BY i.symbol"
    )


async def _report(
    module: ModuleType, conn: Any, apr: Any, run_start: datetime, **kwargs: Any
) -> tuple[Any, float]:
    window = module._Window.build(run_start, module._Params.from_apr(apr))
    integ = module._IntegrityParams.from_apr(apr)
    started = perf_counter()
    run = await module.BarReconciliationAudit._verdict_report_intraday(
        conn, integ, window, run_start, **kwargs
    )
    return run, perf_counter() - started


async def prove(dsn: str, old: ModuleType, n_names: int, workers: int, seed: int) -> int:
    conn = await connect_with_codecs(dsn)
    try:
        await conn.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
        apr = await load_apr_dict_async(conn, new_audit._APR_PATTERNS)
        run_start = datetime.now(UTC)
        universe = [r["symbol"] for r in await conn.fetch(new_audit._INTRADAY_NAMES_SQL)]
        failing = [r["symbol"] for r in await conn.fetch(_FAILING_SQL)]
        listing_end = [r["symbol"] for r in await conn.fetch(new_audit._LISTING_END_SQL)]
        splits = [r["symbol"] for r in await conn.fetch(_SPLIT_NAMES_SQL)]
        names = stratified_sample(universe, [failing, listing_end, splits], n_names, seed)
        for module in (old, new_audit):
            _restrict(module, names)
        print(f"sample {len(names)} of {len(universe)} intraday names (seed {seed})")
        old_run, old_s = await _report(old, conn, apr, run_start)
        legs = {"new workers=1": await _report(new_audit, conn, apr, run_start, workers=1)}
        legs[f"new workers={workers}"] = await _report(
            new_audit, conn, apr, run_start, workers=workers, dsn=dsn
        )
    finally:
        await conn.close()
    print(f"old serial: {len(old_run.facts)} facts in {old_s:.1f} s")
    identical = True
    for label, (run, seconds) in legs.items():
        diffs = compare_reports(old_run, run)
        identical &= not diffs
        print(f"{label}: {len(run.facts)} facts in {seconds:.1f} s; differences {len(diffs)}")
        for line in diffs[:5]:
            print(f"  {line}")
    print(f"identical {identical}")
    return 0 if identical else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--n-names", type=int, default=50)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--old-ref", default="origin/main")
    args = parser.parse_args(argv)
    if args.n_names < 1 or args.workers < 2:
        parser.error("--n-names must be at least 1 and --workers at least 2")
    source = git_source(args.old_ref, AUDIT_PATH)
    if source == (project_root / AUDIT_PATH).read_text():
        print(f"{AUDIT_PATH} at {args.old_ref} is the current file: nothing to compare")
        return 2
    old = load_module(source, "bar_reconciliation_audit_serial")
    settings = Settings()
    dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    return asyncio.run(prove(dsn, old, args.n_names, args.workers, args.seed))


if __name__ == "__main__":
    sys.exit(main())
