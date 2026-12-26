#!/usr/bin/env python3
"""The 1d derivation dry run of todo 650's switch, with its stop condition (lead ruling 2026-12-26).

Runs the daily stage without --apply under the policy and split rows in force, and judges every bar
it would write before the seam: no new and no removed bar for any name; no changed bar for a name
without a new market split row; for a name with one, every changed bar equals the stored bar
divided by those rows' factor (volume multiplied), same vendor and kind. A new row is one absent
from the --snapshot file taken before step 6 (recorded_at cannot say: a Massive row carries the
capture's serve time). Sessions from the seam on are the switch itself and are not judged.

Held names are not compared: they are counted by cause, and --compared-out lists the names the
apply is limited to. Without a usable splits capture (a checkout with no data/) every Massive name
would be held and nothing judged, so the run stops. Exit 1 violation, 2 nothing compared.
Read-only.

    .venv/bin/python scripts/ops/bars/ops_t5_step9_check.py --snapshot logs/step9_splits_before.txt
    .venv/bin/python scripts/ops/bars/ops_t5_step9_check.py --splits-before logs/step9_splits_before.txt \
        --out logs/step9.csv --report logs/step9_derivation.tsv --compared-out logs/step9_compared.txt
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import math
import re
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from contextvars import ContextVar
from datetime import date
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

_SPLITS_SQL = """
SELECT action_id::text, symbol, factor, effective_date, inferred_by,
       coalesce(detail ? 'rows_file', false), coalesce(detail ? 'unadjusted_routes', false),
       supersedes IS NOT NULL
FROM corporate_action_current WHERE action_type IN ('split', 'reverse_split')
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


def read_split_rows(dsn: str) -> list[tuple]:
    with psycopg.connect(dsn, options="-c default_transaction_read_only=on") as conn:
        return conn.execute(_SPLITS_SQL).fetchall()


def new_splits(rows: Sequence[tuple], before: set[str]) -> dict[str, list[tuple[float, date]]]:
    """Market split rows absent from the snapshot; a redate (supersedes) is not a new rescale."""
    found: dict[str, list[tuple[float, date]]] = {}
    for action_id, symbol, factor, effective, source, rows_file, routes, supersedes in rows:
        if action_id in before or supersedes or routes:
            continue
        if is_market_split(source, operator_rows_file=rows_file):
            found.setdefault(symbol, []).append((float(factor), effective))
    return found


def require_splits_capture(read: Callable[..., bd.SplitDoubts]) -> Callable[..., bd.SplitDoubts]:
    """With no capture the derivation holds every Massive name and the check would judge none."""

    def checked(*args: object) -> bd.SplitDoubts:
        doubts = read(*args)
        if doubts.unsettled is None:
            raise RuntimeError("STOP: no usable splits capture under this checkout")
        return doubts

    return checked


def held_names(report: Path) -> dict[str, str]:
    """{symbol: cause} of the held rows of the derivation's per-name report."""
    with report.open() as fh:
        return {
            r["symbol"]: r["held"]
            for r in csv.DictReader(fh, delimiter="\t")
            if r["outcome"] == "held"
        }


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
    bd.read_split_doubts = require_splits_capture(bd.read_split_doubts)
    return judged


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--snapshot", type=Path, help="write the current split row ids and exit")
    parser.add_argument("--splits-before", type=Path, help="the --snapshot taken before step 6")
    parser.add_argument("--out", type=Path, help="the violations, one bar a row")
    parser.add_argument("--report", type=Path, help="the derivation's per-name TSV")
    parser.add_argument("--compared-out", type=Path, help="the names the apply is limited to")
    parser.add_argument("--symbols", nargs="*", default=None)
    args = parser.parse_args()
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    if args.snapshot:
        ids = sorted(row[0] for row in read_split_rows(dsn))
        with args.snapshot.open("x") as fh:  # never overwrite: a later snapshot would hide rows
            fh.write("".join(f"{i}\n" for i in ids))
        print(f"{len(ids)} split rows in {args.snapshot}")
        return 0
    if not (args.splits_before and args.out and args.report and args.compared_out):
        parser.error("the check needs --splits-before, --out, --report and --compared-out")
    cut = bd.resolve_archive_end()
    splits = new_splits(read_split_rows(dsn), set(args.splits_before.read_text().split()))
    judged = install(splits, cut)
    run = bd.BarDerivation(
        dsn,
        stage="daily",
        symbols=args.symbols,
        changed_only=False,
        apply=False,
        report_path=str(args.report),
    )
    try:
        asyncio.run(run.run())
    finally:  # a failed name raises at the end of the run; what was judged is still written
        with args.out.open("w", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(Violation._fields)
            writer.writerows(judged.violations)
    names = {v.symbol for v in judged.violations}
    held = held_names(args.report)
    args.compared_out.write_text("".join(f"{s}\n" for s in sorted(judged.compared)))
    print(
        f"compared {len(judged.compared)} names before {cut}; new split rows for {len(splits)}; "
        f"violations {len(judged.violations)} bars on {len(names)} names; held {len(held)}"
    )
    # causes carry per-name dates and counts; group them with the digits blanked
    for cause, n in Counter(re.sub(r"\d+", "N", c) for c in held.values()).most_common():
        print(f"held {n}: {cause}")
    if not judged.compared:
        print("STOP: no name was compared")
        return 2
    return 1 if judged.violations else 0


if __name__ == "__main__":
    sys.exit(main())
