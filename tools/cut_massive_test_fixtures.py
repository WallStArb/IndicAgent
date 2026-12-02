#!/usr/bin/env python3
"""Cut the small Massive day-file fixtures that tests/unit/bars/test_massive_flat.py runs in CI
(todo 679). The full real days live under data/massive/files (untracked, host only); CI has none,
so the bucketing-against-reference check runs on a deterministic few-ticker cut of each case.

    .venv/bin/python tools/cut_massive_test_fixtures.py

Per minute day: the TICKERS tickers with the most rows (each of today's days holds both in-session
and out-of-session rows for them; a test asserts the day does), and one with a zero-volume row when
the day has one (none of today's days do; synthetic tests cover zero volume). Per day-aggs file: the first DAY_TICKERS tickers by name plus "A". Output goes
to tests/unit/bars/fixtures/massive/ at the same relative paths, gzip level 9, mtime 0 (the bytes
are reproducible). Reads the source only; never writes under data/.
"""

from __future__ import annotations

import gzip
import io
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = Path("/home/bg/dev/indicagent")
SOURCE = SOURCE_ROOT / "data" / "massive" / "files"
OUT = ROOT / "tests" / "unit" / "bars" / "fixtures" / "massive"
TICKERS = 4
DAY_TICKERS = 40
MINUTE_DAYS = [
    "2003/09/2003-09-10",
    "2005/06/2005-06-01",
    "2024/03/2024-03-11",
    "2024/06/2024-06-11",
    "2024/07/2024-07-03",
    "2026/02/2026-02-23",
    "2026/02/2026-02-25",
]
DAY_FILES = ["2003/09/2003-09-10"]


def _write(table, dest: Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    pacsv.write_csv(table, buffer)
    with (
        dest.open("wb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, compresslevel=9) as gz,
    ):
        gz.write(buffer.getvalue())
    return dest.stat().st_size


def _pick_minute_tickers(table) -> list[str]:
    counts = table.group_by("ticker").aggregate([("window_start", "count")]).to_pylist()
    by_rows = [
        r["ticker"] for r in sorted(counts, key=lambda r: (-r["window_start_count"], r["ticker"]))
    ]
    chosen = by_rows[: TICKERS - 1]
    zero = table.filter(pc.equal(table["volume"], 0)).column("ticker").to_pylist()
    extra = next((t for t in sorted(set(zero)) if t not in chosen), None)
    return chosen + [extra or by_rows[TICKERS - 1]]


def main() -> int:
    total = 0
    for stem in MINUTE_DAYS:
        table = pacsv.read_csv(SOURCE / "minute_aggs_v1" / f"{stem}.csv.gz")
        keep = _pick_minute_tickers(table)
        cut = table.filter(pc.is_in(table["ticker"], value_set=pa.array(keep))).sort_by(
            [("ticker", "ascending"), ("window_start", "ascending")]
        )
        total += _write(cut, OUT / "minute_aggs_v1" / f"{stem}.csv.gz")
    for stem in DAY_FILES:
        table = pacsv.read_csv(SOURCE / "day_aggs_v1" / f"{stem}.csv.gz")
        names = sorted(set(table["ticker"].to_pylist()))[:DAY_TICKERS]
        keep = pa.array(sorted(set(names) | {"A"}))
        cut = table.filter(pc.is_in(table["ticker"], value_set=keep)).sort_by("ticker")
        total += _write(cut, OUT / "day_aggs_v1" / f"{stem}.csv.gz")
    print(f"wrote {len(MINUTE_DAYS) + len(DAY_FILES)} fixtures, {total / 1024:.0f} KiB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
