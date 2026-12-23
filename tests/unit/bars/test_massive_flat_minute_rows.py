"""read_minute_rows on a tiny synthetic csv.gz in the real column format (offline)."""

from __future__ import annotations

import gzip
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from src.intelligence.bars.massive_flat import read_minute_rows

NY = ZoneInfo("America/New_York")
HEADER = "ticker,volume,open,close,high,low,window_start,transactions\n"


def _ns(h: int, m: int) -> int:
    return int(datetime(2025, 12, 3, h, m, tzinfo=NY).timestamp()) * 1_000_000_000


def _write(path: Path, rows: list[tuple[str, float, float, int]]) -> Path:
    body = "".join(f"{t},{v},{p},{p},{p + 1},{p - 1},{ns},3\n" for t, v, p, ns in rows)
    with gzip.open(path, "wt") as fh:
        fh.write(HEADER + body)
    return path


def test_keeps_extended_hours_flags_regular_and_drops_untraded(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "2025-12-03.csv.gz",
        [
            ("ZZZ", 10.0, 50.0, _ns(9, 30)),
            ("AAA", 100.5, 20.0, _ns(8, 0)),  # pre-market, kept, not regular
            ("AAA", 200.0, 21.0, _ns(9, 30)),  # open minute, regular
            ("AAA", 0.0, 21.0, _ns(9, 31)),  # untraded, dropped
            ("AAA", 5.0, 22.0, _ns(16, 0)),  # close is exclusive, not regular
        ],
    )
    rows = read_minute_rows(path)
    assert rows.tickers.tolist() == ["AAA", "ZZZ"]
    assert rows.n_rows == 5 and rows.n_untraded_rows == 1 and len(rows) == 4
    assert rows.ticker_index.tolist() == [0, 0, 0, 1]
    assert rows.regular.tolist() == [False, True, False, True]
    assert rows.volume_micro.tolist() == [100_500_000, 200_000_000, 5_000_000, 10_000_000]
    assert rows.close.tolist() == [20.0, 21.0, 22.0, 50.0]


def test_duplicate_minute_raises(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "2025-12-03.csv.gz",
        [("AAA", 1.0, 20.0, _ns(9, 30)), ("AAA", 2.0, 20.0, _ns(9, 30))],
    )
    with pytest.raises(ValueError, match="duplicate"):
        read_minute_rows(path)


def test_row_outside_the_day_raises(tmp_path: Path) -> None:
    path = _write(tmp_path / "2025-12-04.csv.gz", [("AAA", 1.0, 20.0, _ns(9, 30))])
    with pytest.raises(ValueError, match="outside the New York calendar day"):
        read_minute_rows(path, date(2025, 12, 4))


def test_previous_evening_overnight_rows_are_dropped_and_counted(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "2025-12-03.csv.gz",
        [
            ("AAA", 1.0, 20.0, _ns(9, 30) - 13 * 3600 * 10**9),  # 20:30 the evening before
            ("AAA", 1.0, 20.0, _ns(3, 59)),
            ("AAA", 1.0, 20.0, _ns(4, 0)),  # the first minute kept
            ("AAA", 2.0, 20.0, _ns(9, 30)),
        ],
    )
    rows = read_minute_rows(path)
    assert len(rows) == 2 and rows.n_overnight_rows == 2 and rows.n_untraded_rows == 0
    early = _write(
        tmp_path / "2025-12-04.csv.gz", [("AAA", 1.0, 20.0, _ns(19, 0))]  # 19:00 the day before
    )
    with pytest.raises(ValueError, match="outside the New York calendar day"):
        read_minute_rows(early, date(2025, 12, 4))
