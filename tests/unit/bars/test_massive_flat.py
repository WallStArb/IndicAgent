"""Massive flat-file reader: definitions as tests, then a naive reference on real sample days."""

from __future__ import annotations

import gzip
import time
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

import numpy as np
import pyarrow.csv as pacsv
import pytest

from src.intelligence.bars import massive_flat as mf

ROOT = Path(__file__).resolve().parents[3] / "data" / "massive" / "files"
# A few-ticker cut of each real day, committed so CI runs the same checks (todo 679;
# tools/cut_massive_test_fixtures.py regenerates it). The host's full days (ROOT, untracked) run too.
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "massive"
MIN = 1_000_000_000 * 60
OPEN_2024_06_11 = int(np.datetime64("2024-06-11T13:30:00", "s").astype(int)) * 1_000_000_000
CLOSE_2024_06_11 = int(np.datetime64("2024-06-11T20:00:00", "s").astype(int)) * 1_000_000_000


def _minutes(rows, *, open_ns=OPEN_2024_06_11, close_ns=CLOSE_2024_06_11):
    """rows: (ticker, offset_minutes_from_open, o, h, l, c, volume)."""
    names = np.array(sorted({r[0] for r in rows}))
    index = {n: i for i, n in enumerate(names)}
    col = lambda i: np.array([r[i] for r in rows], dtype=float)  # noqa: E731
    return mf.aggregate_minutes_to_5m(
        names,
        np.array([index[r[0]] for r in rows], dtype=np.int32),
        np.array([open_ns + int(r[1]) * MIN for r in rows], dtype=np.int64),
        col(2),
        col(3),
        col(4),
        col(5),
        mf._volume_microshares(col(6)),
        session_open_ns=open_ns,
        session_close_ns=close_ns,
    )


class TestDefinitions:
    @pytest.mark.parametrize(
        ("volume", "expected"),
        [(0.5, 0), (1.5, 2), (2.5, 2), (3.5, 4), (0.500001, 1), (2.499999, 2), (7.0, 7)],
    )
    def test_round_half_to_even_once_per_bucket(self, volume, expected):
        micro = mf._volume_microshares(np.array([volume]))
        assert mf.round_half_even_microshares(micro).tolist() == [expected]

    def test_fractional_minutes_sum_before_rounding(self):
        # 0.4 + 0.4 + 0.4 = 1.2 -> 1; rounding each minute first would give 0
        bars = _minutes([("A", i, 1, 1, 1, 1, 0.4) for i in range(3)])
        assert bars.volume.tolist() == [1]

    def test_more_than_six_decimals_raises(self):
        with pytest.raises(ValueError, match="6 decimals"):
            mf._volume_microshares(np.array([1.0000004]))

    def test_large_fractional_volume_survives_float_representation(self):
        # 2026-03-05 style: ~1e9 shares with 6 decimals; v * 1e6 is off by float spacing, not data
        micro = mf._volume_microshares(np.array([1234567890.123456, 2.000001]))
        assert micro.tolist() == [1234567890123456, 2000001]

    def test_open_inclusive_close_exclusive(self):
        bars = _minutes(
            [
                ("A", -1, 9, 9, 9, 9, 10),  # one minute before the open: out
                ("A", 0, 1, 1, 1, 1, 10),  # the open minute: in
                ("A", 389, 2, 2, 2, 2, 10),  # last in-session minute 15:59: in
                ("A", 390, 8, 8, 8, 8, 10),  # the close minute 16:00: out
            ]
        )
        assert bars.open.tolist() == [1.0, 2.0]
        assert bars.volume.tolist() == [10, 10]

    def test_after_close_minute_stays_out_of_the_last_bucket(self):
        # close at offset 210: 205..209 is the last in-session bucket; minute 210 is out of it
        close = OPEN_2024_06_11 + 210 * MIN
        bars = _minutes(
            [("A", 205, 1, 1, 1, 1, 1), ("A", 209, 2, 2, 2, 2, 1), ("A", 210, 99, 99, 99, 99, 50)],
            close_ns=close,
        )
        assert (bars.close.tolist(), bars.high.tolist(), bars.volume.tolist()) == (
            [2.0],
            [2.0],
            [2],
        )

    def test_empty_bucket_has_no_bar_and_one_traded_minute_makes_one(self):
        bars = _minutes([("A", 0, 1, 1, 1, 1, 5), ("A", 14, 2, 3, 1, 2, 5)])
        assert (bars.t_ns - OPEN_2024_06_11).tolist() == [0, 10 * MIN]  # bucket 5..9 absent
        assert bars.volume.tolist() == [5, 5]

    def test_ohlc_first_max_min_last_in_time_order_whatever_the_row_order(self):
        rows = [
            ("A", 3, 4, 5, 4, 4.5, 1),
            ("A", 0, 1, 2, 0.5, 1.5, 1),
            ("A", 4, 4.6, 9, 4.6, 4.7, 1),
        ]
        shuffled = _minutes(rows)
        assert (shuffled.open[0], shuffled.high[0], shuffled.low[0], shuffled.close[0]) == (
            1.0,
            9.0,
            0.5,
            4.7,
        )

    def test_zero_volume_row_is_not_a_traded_minute(self):
        bars = _minutes([("A", 0, 1, 1, 1, 1, 0), ("A", 1, 2, 2, 2, 2, 3)])
        assert (bars.open.tolist(), bars.volume.tolist(), bars.n_untraded_rows) == ([2.0], [3], 1)

    def test_duplicate_minute_raises(self):
        with pytest.raises(ValueError, match="duplicate"):
            _minutes([("A", 0, 1, 1, 1, 1, 1), ("A", 0, 1, 1, 1, 1, 1)])

    def test_tickers_are_independent(self):
        bars = _minutes([("A", 0, 1, 1, 1, 1, 1), ("B", 0, 2, 2, 2, 2, 2), ("A", 1, 1, 1, 1, 1, 1)])
        assert {k: v["v"].tolist() for k, v in bars.frames().items()} == {"A": [2], "B": [2]}

    def test_frames_follow_the_ingress_contract(self):
        frame = _minutes([("A", 0, 1, 2, 0.5, 1.5, 7)]).frames()["A"]
        assert list(frame.columns) == ["t", "o", "h", "l", "c", "v"]
        assert str(frame["t"].dt.tz) == "UTC"
        assert frame["t"].iloc[0].isoformat() == "2024-06-11T13:30:00+00:00"

    def test_rows_with_no_in_session_minute_raise(self):
        with pytest.raises(ValueError, match="no in-session minute"):
            _minutes([("A", -5, 1, 1, 1, 1, 1)])

    def test_session_of_only_untraded_minutes_gives_no_bars(self):
        bars = _minutes([("A", 0, 1, 1, 1, 1, 0)])
        assert (len(bars), bars.n_untraded_rows) == (0, 1)

    def test_file_window_is_the_new_york_calendar_day(self):
        first, last = mf.extended_bounds_ns(date(2024, 6, 11))
        assert str(np.datetime64(first, "ns")) == "2024-06-11T04:00:00.000000000"
        assert str(np.datetime64(last, "ns")) == "2024-06-12T03:59:00.000000000"

    def test_mis_dated_file_raises(self, tmp_path):
        src = FIXTURES / "minute_aggs_v1" / "2024/06/2024-06-11.csv.gz"
        wrong = tmp_path / "2024-06-12.csv.gz"
        wrong.write_bytes(src.read_bytes())
        with pytest.raises(ValueError, match="outside the New York calendar day"):
            mf.read_minute_file(wrong)

    @pytest.mark.parametrize("hours_before_midnight", [3.5, -1.0])
    def test_overnight_rows_are_dropped_and_counted(self, tmp_path, hours_before_midnight):
        src = FIXTURES / "minute_aggs_v1" / "2024/06/2024-06-11.csv.gz"
        with gzip.open(src, "rt") as fh:
            header, *rows = fh.read().splitlines()
        columns = [c.strip('"') for c in header.split(",")]
        extra = rows[0].split(",")
        midnight = mf.extended_bounds_ns(date(2024, 6, 11))[0]
        stamp = midnight - int(hours_before_midnight * 3600 * 10**9)
        extra[columns.index("window_start")] = str(stamp)
        out = tmp_path / "2024-06-11.csv.gz"
        with gzip.open(out, "wt") as fh:
            fh.write("\n".join([header, *rows, ",".join(extra)]) + "\n")
        plain, night = mf.read_minute_file(src), mf.read_minute_file(out)
        assert (plain.n_overnight_rows, night.n_overnight_rows) == (0, 1)
        assert len(night) == len(plain)
        assert night.n_untraded_rows == plain.n_untraded_rows
        np.testing.assert_array_equal(night.volume, plain.volume)

    def test_an_all_untraded_minute_file_keeps_its_traded_minutes(self, tmp_path):
        header = '"ticker","volume","open","close","high","low","window_start","transactions"'
        row = f'"AAA",0,1.0,1.0,1.0,1.0,{OPEN_2024_06_11},0'
        out = tmp_path / "2024-06-11.csv.gz"
        with gzip.open(out, "wt") as fh:
            fh.write(f"{header}\n{row}\n")
        bars = mf.read_minute_file(out)
        assert (len(bars), bars.n_untraded_rows, bars.n_overnight_rows) == (0, 1, 0)
        assert bars.traded_minutes is not None

    def test_session_bounds_regular_early_and_irregular_close(self):
        def hm(day, which):
            return np.datetime64(mf.session_bounds_ns(day)[which], "ns").astype("datetime64[m]")

        assert str(hm(date(2024, 6, 11), 0)) == "2024-06-11T13:30"
        assert str(hm(date(2024, 7, 3), 1)) == "2024-07-03T17:00"  # 13:00 ET early close
        assert str(hm(date(2005, 6, 1), 1)) == "2005-06-01T19:56"  # irregular 15:56 close
        assert str(hm(date(2024, 3, 11), 0)) == "2024-03-11T13:30"  # first session after DST
        with pytest.raises(ValueError, match="not an NYSE session"):
            mf.session_bounds_ns(date(2024, 6, 9))

    def test_file_name_date(self):
        assert mf.file_trading_date(Path("x/2024-06-11.csv.gz")) == date(2024, 6, 11)
        with pytest.raises(ValueError):
            mf.file_trading_date(Path("x/notes.txt"))


def _naive_5m(path: Path, trading_date: date, tickers: set[str]):
    """Row-by-row reference: Decimal volume, plain dict grouping, no numpy reductions."""
    open_ns, close_ns = mf.session_bounds_ns(trading_date)
    table = pacsv.read_csv(path).to_pylist()
    groups: dict[tuple[str, int], list[dict]] = {}
    for row in sorted(table, key=lambda r: (r["ticker"], r["window_start"])):
        if row["ticker"] not in tickers or not open_ns <= row["window_start"] < close_ns:
            continue
        if Decimal(str(row["volume"])) <= 0:
            continue
        key = (row["ticker"], row["window_start"] - row["window_start"] % mf.BUCKET_NS)
        groups.setdefault(key, []).append(row)
    out = {}
    for key, rows in sorted(groups.items()):
        volume = sum((Decimal(str(r["volume"])) for r in rows), Decimal(0))
        out[key] = (
            rows[0]["open"],
            max(r["high"] for r in rows),
            min(r["low"] for r in rows),
            rows[-1]["close"],
            int(volume.quantize(Decimal(1), rounding=ROUND_HALF_EVEN)),
        )
    return out


SAMPLE_DAYS = [
    ("2003/09/2003-09-10", date(2003, 9, 10)),  # first archive day
    ("2005/06/2005-06-01", date(2005, 6, 1)),  # irregular 15:56 close
    ("2024/03/2024-03-11", date(2024, 3, 11)),  # first session after DST start
    ("2024/07/2024-07-03", date(2024, 7, 3)),  # 13:00 early close
    ("2026/02/2026-02-23", date(2026, 2, 23)),  # first fractional-volume day
    ("2026/02/2026-02-25", date(2026, 2, 25)),
]


def _real_day_paths(kind: str, stem: str) -> list[Path]:
    """The committed fixture (always) and the host's full day (when this checkout has it)."""
    paths = [FIXTURES / kind / f"{stem}.csv.gz", ROOT / kind / f"{stem}.csv.gz"]
    assert paths[0].exists(), f"the committed fixture {paths[0]} is missing"
    return [p for p in paths if p.exists()]


@pytest.mark.parametrize(("stem", "day"), SAMPLE_DAYS)
def test_bucketing_matches_naive_reference_on_real_days(stem, day):
    for path in _real_day_paths("minute_aggs_v1", stem):
        _check_bucketing_against_reference(path, day)


def _check_bucketing_against_reference(path: Path, day: date) -> None:
    bars = mf.read_minute_file(path)
    names = bars.tickers[:: max(1, len(bars.tickers) // 150)]  # deterministic spread of tickers
    expected = _naive_5m(path, day, set(map(str, names)))
    picked = np.isin(bars.tickers[bars.ticker_index], names)
    got = {
        (str(bars.tickers[i]), int(t)): (float(o), float(h), float(low), float(c), int(v))
        for i, t, o, h, low, c, v in zip(
            bars.ticker_index[picked],
            bars.t_ns[picked],
            bars.open[picked],
            bars.high[picked],
            bars.low[picked],
            bars.close[picked],
            bars.volume[picked],
            strict=True,
        )
    }
    assert got == expected and len(got) > 0
    if FIXTURES in path.parents:  # the cut keeps rows outside the session, so the filter is tested
        open_ns, close_ns = mf.session_bounds_ns(day)
        window_start = pacsv.read_csv(path)["window_start"].to_numpy()
        assert ((window_start < open_ns) | (window_start >= close_ns)).any()
    open_ns, close_ns = mf.session_bounds_ns(day)
    assert bars.t_ns.min() >= open_ns and bars.t_ns.max() < close_ns
    assert np.all(bars.t_ns % mf.BUCKET_NS == 0)


@pytest.mark.parametrize(
    "path",
    _real_day_paths("day_aggs_v1", "2003/09/2003-09-10"),
    ids=lambda p: "fixture" if FIXTURES in p.parents else "host",
)
def test_day_file_is_served_as_is_one_row_per_ticker(path):
    bars = mf.read_day_file(path)
    raw = {r["ticker"]: r for r in pacsv.read_csv(path).to_pylist()}
    assert len(bars) == len(raw)
    i = int(np.flatnonzero(bars.tickers[bars.ticker_index] == "A")[0])
    assert (bars.open[i], bars.high[i], bars.low[i], bars.close[i], bars.volume[i]) == (
        raw["A"]["open"],
        raw["A"]["high"],
        raw["A"]["low"],
        raw["A"]["close"],
        raw["A"]["volume"],
    )


@pytest.mark.host_data
def test_whole_2024_day_throughput():
    """The full real day (untracked): CI deselects host_data tests and says so (todo 679)."""
    path = ROOT / "minute_aggs_v1" / "2024/06/2024-06-11.csv.gz"
    if not path.exists():  # CI deselects host_data and says so; a checkout without data skips
        pytest.skip(f"{path} is host data")
    mf.read_minute_file(path)  # warm the calendar cache and page cache
    start = time.perf_counter()
    bars = mf.read_minute_file(path)
    assert len(bars) > 100_000
    assert time.perf_counter() - start < 3.0


def _day_bars(tickers, index, stamps):
    n = len(index)
    return mf.FlatBars(
        tickers=np.array(tickers),
        ticker_index=np.array(index, dtype=np.int32),
        t_ns=np.array(stamps, dtype=np.int64),
        open=np.arange(n, dtype=float) + 1,
        high=np.arange(n, dtype=float) + 2,
        low=np.arange(n, dtype=float),
        close=np.arange(n, dtype=float) + 1.5,
        volume=np.arange(n, dtype=np.int64) * 10,
    )


def test_a_day_file_stamped_at_its_own_session_is_returned_untouched():
    day = date(2019, 8, 13)
    own = mf.extended_bounds_ns(day)[0]
    bars = _day_bars(["AAA", "BBB"], [0, 1], [own, own])
    clean, excluded = mf.split_misstamped_day_rows(bars, day)
    assert clean is bars and excluded == []


def test_rows_stamped_at_another_session_are_split_off_verbatim_and_never_kept():
    day = date(2019, 8, 12)
    own, next_day = mf.extended_bounds_ns(day)[0], mf.extended_bounds_ns(date(2019, 8, 13))[0]
    bars = _day_bars(["AAA", "BBB", "CCC"], [0, 1, 2], [own, next_day, own])
    clean, excluded = mf.split_misstamped_day_rows(bars, day)
    assert list(clean.tickers) == ["AAA", "CCC"] and list(clean.tickers[clean.ticker_index]) == [
        "AAA",
        "CCC",
    ]
    assert np.all(clean.t_ns == own) and len(clean) == 2
    assert excluded == [
        {
            "ticker": "BBB",
            "window_start_ns": next_day,
            "open": 2.0,
            "high": 3.0,
            "low": 1.0,
            "close": 2.5,
            "volume": 10,
        }
    ]


def test_the_stamp_is_midnight_new_york_so_daylight_saving_does_not_shift_it():
    for day in (date(2019, 1, 15), date(2019, 7, 15)):  # 05:00Z in winter, 04:00Z in summer
        own = mf.extended_bounds_ns(day)[0]
        clean, excluded = mf.split_misstamped_day_rows(_day_bars(["AAA"], [0], [own]), day)
        assert len(clean) == 1 and excluded == []


def test_a_day_bar_stamped_at_the_previous_evenings_open_is_the_files_session():
    day = date(2026, 12, 22)
    own = mf.extended_bounds_ns(day)[0]
    evening = own - 3 * 3_600 * 10**9  # 21:00 New York the day before, the vendor from 12-07 on
    bars = _day_bars(["AAA", "BBB", "CCC"], [0, 1, 2], [evening, evening - 1, own])
    clean, excluded = mf.split_misstamped_day_rows(bars, day)
    assert list(clean.tickers) == ["AAA", "CCC"] and np.all(clean.t_ns == own)
    assert [row["ticker"] for row in excluded] == ["BBB"]
    clean, excluded = mf.split_misstamped_day_rows(_day_bars(["AAA"], [0], [evening]), day)
    assert np.all(clean.t_ns == own) and excluded == []


def test_the_generic_massive_1d_reader_refuses_a_file_with_a_misstamped_row(tmp_path):
    import csv
    import gzip

    from src.intelligence.bars.vendor_ingress import _read_massive_1d

    day = date(2019, 8, 12)
    own, other = mf.extended_bounds_ns(day)[0], mf.extended_bounds_ns(date(2019, 8, 13))[0]
    path = tmp_path / "2019-08-12.csv.gz"
    header = ["ticker", "volume", "open", "close", "high", "low", "window_start", "transactions"]
    with gzip.open(path, "wt", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerow(["AAA", 5, 1.0, 1.1, 1.2, 0.9, own, 1])
        writer.writerow(["BBB", 0, 2.0, 2.0, 2.0, 2.0, other, 0])
    with pytest.raises(ValueError, match="stamped at another session"):
        _read_massive_1d(path)
