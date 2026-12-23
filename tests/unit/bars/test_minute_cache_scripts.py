"""Pure parts of the minute cache loader and checks (offline)."""

from __future__ import annotations

from datetime import date

import numpy as np

from scripts.ops.bars import ops_minute_cache_check as chk
from scripts.ops.bars import ops_minute_cache_load as load
from src.intelligence.bars.massive_flat import MinuteRows
from src.intelligence.bars.massive_symbol_map import TickerSpan
from src.intelligence.bars.split_rescale import SplitFactor


def test_split_failure_flags_a_missed_split_and_passes_continuity() -> None:
    assert chk.split_failure(1116.98, 112.0, 0.2) is not None
    assert chk.split_failure(111.7, 112.0, 0.2) is None
    assert chk.split_failure(None, 1.0, 0.2) is not None


def test_close_failure_and_sample_days() -> None:
    assert chk.close_failure(100.0, 100.5, 0.01, "1d") is None
    assert chk.close_failure(100.0, 110.0, 0.01, "15m") is not None
    assert chk.close_failure(100.0, None, 0.01, "1d") is None
    days = [date(2026, 1, d) for d in range(1, 21)]
    assert chk.sample_days(days, 3) == [days[0], days[10], days[19]]
    assert chk.sample_days(days[:2], 5) == days[:2]


def test_day_blocks_adjusts_balances_and_counts_unmapped() -> None:
    rows = MinuteRows(
        tickers=np.array(["NFLX", "OTHER"]),
        ticker_index=np.array([0, 0, 1]),
        t_ns=np.array(
            [1_700_000_000_000_000_000, 1_700_000_060_000_000_000, 1_700_000_000_000_000_000]
        ),
        open=np.array([1000.0, 1000.0, 5.0]),
        high=np.array([1000.0, 1000.0, 5.0]),
        low=np.array([1000.0, 1000.0, 5.0]),
        close=np.array([1000.0, 1010.0, 5.0]),
        volume_micro=np.array([1_000_000, 2_000_000, 1_000_000]),
        regular=np.array([True, True, True]),
        n_untraded_rows=2,
        n_rows=5,
    )
    splits = {"NFLX": [SplitFactor(date(2025, 11, 14), 10.0)]}
    bal = load.Balance()
    out = load.day_blocks(date(2025, 11, 14), rows, ["NFLX", "GONE"], [], splits, {}, bal)
    assert out["NFLX"].close.tolist() == [100.0, 101.0]
    assert out["NFLX"].volume.tolist() == [10, 20]
    assert bal.unmapped == {"GONE"} and bal.bars_out == 2
    assert bal.rows_in == 5 and bal.untraded == 2 and bal.files == 1
    # a name past its listing end gets no bars
    bal2 = load.Balance()
    assert (
        load.day_blocks(
            date(2025, 11, 14), rows, ["NFLX"], [], splits, {"NFLX": date(2025, 11, 13)}, bal2
        )
        == {}
    )


# ---- rebuild transaction, filter and bounded window ----------------------------------------------

from concurrent.futures import Future  # noqa: E402
from datetime import UTC, datetime  # noqa: E402

import pytest  # noqa: E402

from src.intelligence.bars.minute_adjust import AdjustedMinutes  # noqa: E402


class _Copy:
    def __init__(self, txn: dict) -> None:
        self.txn = txn

    def __enter__(self) -> _Copy:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def write_row(self, row: tuple) -> None:
        key = (row[0], datetime.fromisoformat(row[1]))
        if key in self.txn:
            raise RuntimeError(f"duplicate key {key}")
        self.txn[key] = row


class _Cur:
    def __init__(self, conn: _Conn) -> None:
        self.conn = conn

    def __enter__(self) -> _Cur:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def execute(self, sql: str, params: tuple) -> None:
        assert sql.startswith("DELETE FROM minute_bar_cache")
        names, lo, hi = params
        for key in [k for k in self.conn.txn if k[0] in names and lo <= k[1] <= hi]:
            del self.conn.txn[key]

    def copy(self, sql: str) -> _Copy:
        return _Copy(self.conn.txn)


class _Conn:
    def __init__(self) -> None:
        self.committed: dict = {}
        self.txn: dict = {}

    def cursor(self) -> _Cur:
        return _Cur(self)

    def commit(self) -> None:
        self.committed = dict(self.txn)

    def rollback(self) -> None:
        self.txn = dict(self.committed)


def _winter_block(day_utc_stamps: list[datetime]) -> dict[str, AdjustedMinutes]:
    n = len(day_utc_stamps)
    ones = np.ones(n)
    t = np.array([int(s.timestamp()) * 10**9 for s in day_utc_stamps])
    block = AdjustedMinutes(
        t, ones, ones, ones, ones, np.ones(n, dtype=np.int64), np.zeros(n, dtype=bool), 1.0
    )
    return {"NFLX": block}


def test_rebuild_deletes_the_new_york_day_including_after_hours_next_utc_day() -> None:
    day = date(2025, 11, 14)
    stamps = [
        datetime(2025, 11, 14, 9, 0, tzinfo=UTC),  # 04:00 ET
        datetime(2025, 11, 15, 0, 59, tzinfo=UTC),  # 19:59 ET, next UTC day
    ]
    conn = _Conn()
    load.write_day(conn, day, _winter_block(stamps), ["NFLX"])
    first = dict(conn.committed)
    assert len(first) == 2
    load.write_day(conn, day, _winter_block(stamps), ["NFLX"])  # rebuild twice, no PK failure
    assert conn.committed == first
    # the previous session's evening row (UTC day of the span start) is not touched
    prev = datetime(2025, 11, 14, 0, 59, tzinfo=UTC)  # 19:59 ET on 2025-11-13
    load.write_day(conn, date(2025, 11, 13), _winter_block([prev]), ["NFLX"])
    load.write_day(conn, day, _winter_block(stamps), ["NFLX"])
    assert len(conn.committed) == 3


def test_killed_run_between_delete_and_copy_commits_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    day = date(2025, 11, 14)
    stamps = [datetime(2025, 11, 14, 15, 0, tzinfo=UTC)]
    conn = _Conn()
    load.write_day(conn, day, _winter_block(stamps), ["NFLX"])
    before = dict(conn.committed)

    def boom(cur: object, sym: str, block: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(load, "copy_block", boom)
    with pytest.raises(KeyboardInterrupt):
        load.write_day(conn, day, _winter_block(stamps), ["NFLX"])
    assert conn.committed == before and conn.txn == before


def test_filter_tickers_keeps_wanted_and_file_counts() -> None:
    rows = MinuteRows(
        tickers=np.array(["AAA", "BBB", "CCC"]),
        ticker_index=np.array([0, 1, 2, 2]),
        t_ns=np.array([1, 1, 1, 2]),
        open=np.arange(4.0),
        high=np.arange(4.0),
        low=np.arange(4.0),
        close=np.arange(4.0),
        volume_micro=np.ones(4, dtype=np.int64),
        regular=np.ones(4, dtype=bool),
        n_untraded_rows=7,
        n_rows=11,
    )
    out = load.filter_tickers(rows, frozenset({"CCC", "AAA"}))
    assert out.tickers.tolist() == ["AAA", "CCC"]
    assert out.ticker_index.tolist() == [0, 1, 1]
    assert out.close.tolist() == [0.0, 2.0, 3.0]
    assert out.n_rows == 11 and out.n_untraded_rows == 7


def test_bounded_map_caps_files_in_flight() -> None:
    class Pool:
        def __init__(self) -> None:
            self.submitted = 0
            self.consumed = 0
            self.peak = 0

        def submit(self, fn: object, item: int) -> Future:
            self.submitted += 1
            self.peak = max(self.peak, self.submitted - self.consumed)
            fut: Future = Future()
            fut.set_result(item * 2)
            return fut

    pool = Pool()
    out = []
    for value in load.bounded_map(pool, None, list(range(20)), 3):
        pool.consumed += 1
        out.append(value)
    assert out == [i * 2 for i in range(20)]
    assert pool.peak <= 3


def test_raw_ratio_failure_and_ctva_like_pass() -> None:
    assert chk.raw_ratio_failure(1116.98, 112.0, 10.0, 0.2) is None
    assert chk.raw_ratio_failure(111.7, 112.0, 10.0, 0.2) is not None


def test_ticker_spans_end_exclusive_and_fallback_never_takes_another_instruments_ticker() -> None:
    switch = date(2026, 6, 24)
    spans = [
        TickerSpan("1", "NEW", "OLD", date(2020, 1, 1), switch),
        TickerSpan("2", "NEW", "NEW", switch, None),
        TickerSpan("3", "PEER", "DD", date(2020, 1, 1), None),
    ]

    def on(day: date, symbol: str) -> tuple[str | None, bool]:
        holders = load.tickers_on(spans, day)
        return load.ticker_of(symbol, holders, {v.symbol: t for t, v in holders.items()})

    assert on(date(2026, 6, 23), "NEW") == ("OLD", False)
    assert on(switch, "NEW") == ("NEW", False)  # valid_to is exclusive
    assert on(switch, "HON") == ("HON", True)  # no span: the symbol, reported
    assert on(switch, "DD") == (None, False)  # the string is PEER's that day


def test_coverage_failure_names_missing_extra_different_and_unmapped() -> None:
    day = date(2025, 11, 14)
    same = {"A": (2, 10)}
    assert chk.coverage_failure(day, same, same, set()) is None
    why = chk.coverage_failure(day, {"A": (2, 10), "B": (1, 1)}, {"A": (2, 9), "C": (1, 1)}, {"D"})
    assert (
        why is not None and "4 names differ" in why and "D file None cache None (no ticker)" in why
    )


def test_day_blocks_reports_the_days_unmapped_names() -> None:
    empty = MinuteRows(
        tickers=np.array([], dtype=str),
        ticker_index=np.array([], dtype=np.int64),
        t_ns=np.array([], dtype=np.int64),
        open=np.array([]),
        high=np.array([]),
        low=np.array([]),
        close=np.array([]),
        volume_micro=np.array([], dtype=np.int64),
        regular=np.array([], dtype=bool),
        n_untraded_rows=0,
        n_rows=0,
    )
    gone: set[str] = set()
    load.day_blocks(date(2025, 11, 14), empty, ["X"], [], {}, {}, load.Balance(), gone)
    assert gone == {"X"}


def test_apply_before_the_verified_span_refuses() -> None:
    with pytest.raises(SystemExit):
        load.main(["--apply", "--start", "2009-01-02"])
