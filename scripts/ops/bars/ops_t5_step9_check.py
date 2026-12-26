#!/usr/bin/env python3
"""The 1d derivation dry run of todo 650's switch, with its stop condition (lead ruling 2026-12-26).

Runs the daily stage without --apply under the policy and split rows in force, and judges every bar
it would write before the seam: no new and no removed bar for any name; no changed bar for a name
without a market split row recorded since --recorded-since; for a name with one, every changed bar
equals the stored bar divided by those rows' factor (volume multiplied), same vendor and kind.
Sessions from the seam on are the switch itself and are not judged. Exit 1 on any violation.
Read-only.

    .venv/bin/python scripts/ops/bars/ops_t5_step9_check.py --recorded-since 2026-12-28T00:00+00:00 \
        --out logs/step9.csv --report logs/step9_derivation.tsv
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import math
import sys
from collections.abc import Sequence
from contextvars import ContextVar
from datetime import date, datetime
from pathlib import Path
from typing import NamedTuple

project_root = Path(__file__).resolve().parents[3]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import psycopg  # noqa: E402

import services.bar_derivation as bd  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.intelligence.bars.corporate_actions import is_market_split  # noqa: E402
from src.intelligence.bars.write_contract import BarValues, WriteDelta  # noqa: E402

# Float noise of a division only; a wrong factor is off by far more.
REL_TOL = 1e-6

_NEW_SPLITS_SQL = """
SELECT symbol, factor, effective_date, inferred_by, coalesce(detail ? 'rows_file', false),
       coalesce(detail ? 'unadjusted_routes', false)
FROM corporate_action_current
WHERE action_type IN ('split', 'reverse_split') AND supersedes IS NULL AND recorded_at >= %s
"""


class Violation(NamedTuple):
    symbol: str
    kind: str  # new | changed | removed
    day: date
    stored: BarValues | None
    derived: BarValues | None


def _rescaled(derived: BarValues, stored: BarValues, factor: float) -> bool:
    if (derived.vendor, derived.kind) != (stored.vendor, stored.kind):
        return False
    prices = all(
        math.isclose(new, old / factor, rel_tol=REL_TOL)
        for new, old in zip(derived[:4], stored[:4], strict=True)
    )
    return prices and abs(derived.volume - stored.volume * factor) <= max(
        1.0, REL_TOL * derived.volume
    )


def violations(
    symbol: str,
    delta: WriteDelta[date],
    splits: Sequence[tuple[float, date]],
    cut: date,
) -> list[Violation]:
    """What the stop condition refuses of one name's write before `cut`. `splits` are the name's
    newly recorded market splits as (factor, effective date: the last session on the old scale)."""
    found = [Violation(symbol, "new", d, None, v) for d, v in delta.new.items() if d < cut]
    for day, (derived, stored) in delta.changed.items():
        if day >= cut:
            continue
        factors = [factor for factor, effective in splits if day <= effective]
        if not factors or not _rescaled(derived, stored, math.prod(factors)):
            found.append(Violation(symbol, "changed", day, stored, derived))
    found += [Violation(symbol, "removed", d, v, None) for d, v in delta.removed.items() if d < cut]
    return found


def new_splits(dsn: str, since: datetime) -> dict[str, list[tuple[float, date]]]:
    """Market split rows recorded since `since`; a redate (supersedes) is not a new rescale."""
    found: dict[str, list[tuple[float, date]]] = {}
    with psycopg.connect(dsn, options="-c default_transaction_read_only=on") as conn:
        for symbol, factor, effective, source, rows_file, routes in conn.execute(
            _NEW_SPLITS_SQL, (since,)
        ):
            if not routes and is_market_split(source, operator_rows_file=rows_file):
                found.setdefault(symbol, []).append((float(factor), effective))
    return found


class _Judged(NamedTuple):
    violations: list[Violation]
    compared: set[str]


def install(splits: dict[str, list[tuple[float, date]]], cut: date) -> _Judged:
    """Judge each name's write delta as the derivation computes it."""
    judged = _Judged([], set())
    symbol_now: ContextVar[str] = ContextVar("symbol_now")
    classify, run_symbol = bd.classify, bd.BarDerivation._run_daily_symbol

    def judging_classify(*args, **kwargs):
        delta = classify(*args, **kwargs)
        symbol = symbol_now.get()
        judged.compared.add(symbol)
        judged.violations.extend(violations(symbol, delta, splits.get(symbol, ()), cut))
        return delta

    async def labelled(self, conn, *, symbol, **kwargs):
        symbol_now.set(symbol)
        return await run_symbol(self, conn, symbol=symbol, **kwargs)

    bd.classify, bd.BarDerivation._run_daily_symbol = judging_classify, labelled
    return judged


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--recorded-since", required=True, type=datetime.fromisoformat)
    parser.add_argument("--out", required=True, type=Path, help="the violations, one bar a row")
    parser.add_argument("--report", required=True, help="the derivation's per-name TSV")
    parser.add_argument("--symbols", nargs="*", default=None)
    args = parser.parse_args()
    if args.recorded_since.tzinfo is None:
        parser.error("--recorded-since needs a UTC offset")
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    cut = bd.resolve_archive_end()
    splits = new_splits(dsn, args.recorded_since)
    judged = install(splits, cut)
    run = bd.BarDerivation(
        dsn,
        stage="daily",
        symbols=args.symbols,
        changed_only=False,
        apply=False,
        report_path=args.report,
    )
    try:
        asyncio.run(run.run())
    finally:  # a failed name raises at the end of the run; what was judged is still written
        with args.out.open("w", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(Violation._fields)
            writer.writerows(judged.violations)
    names = {v.symbol for v in judged.violations}
    print(
        f"compared {len(judged.compared)} names before {cut}; new split rows for {len(splits)}; "
        f"violations {len(judged.violations)} bars on {len(names)} names"
    )
    if not judged.compared:
        print("STOP: no name was compared")
        return 2
    return 1 if judged.violations else 0


if __name__ == "__main__":
    sys.exit(main())
