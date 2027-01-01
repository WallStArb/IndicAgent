"""The quote days of ledger 2027-01-01a come from the written rule alone."""

import datetime as dt
import gzip

import numpy as np
import pytest

from scripts.research import quote_day_picks as q


def test_the_window_ends_on_the_session_itself():
    days = [dt.date(2004, 1, 1) + dt.timedelta(days=i) for i in range(24)]
    closes = dict(zip(days, [100.0] * 22 + [110.0, 110.0], strict=True))
    vol = q.volatility(closes)
    assert sorted(vol) == days[21:]
    assert vol[days[21]] == 0.0
    jump = np.r_[np.zeros(20), np.log(1.1)]
    assert vol[days[22]] == pytest.approx(np.std(jump, ddof=1))


def test_lowest_and_highest_full_session_of_each_year_the_earlier_on_a_tie():
    vol, full = {}, set()
    for year in range(2004, 2026):
        for day, value in ((5, 0.1), (6, 0.2), (7, 0.2), (8, 0.3), (9, 0.3), (12, 9.0), (13, 0.0)):
            vol[dt.date(year, 1, day)] = value
            if day < 12:  # the two extremes are early closes
                full.add(dt.date(year, 1, day))
    got = q.picks(vol, full)
    assert len(got) == 22
    day = lambda *ds: [dt.date(2004, 1, d) for d in ds]  # noqa: E731
    assert got[2004] == {"calm": day(5, 6, 7, 8, 9), "stressed": day(8, 9, 6, 7, 5)}


def test_a_held_out_session_is_refused():
    with pytest.raises(ValueError, match="held-out"):
        q.picks({q.OOS_START: 0.1}, {q.OOS_START})


def test_a_year_without_sessions_fails():
    with pytest.raises(ValueError, match="2004"):
        q.picks({}, set())


def test_the_close_is_read_by_column_name_and_a_missing_row_fails(tmp_path):
    path = tmp_path / "d.csv.gz"
    head = "ticker,volume,open,close,high,low,window_start,transactions\n"
    path.write_bytes(gzip.compress((head + "SPYG,1,1,7,1,1,1,1\nSPY,1,2,3.5,4,1,1,1\n").encode()))
    assert q.spy_close(path) == 3.5
    path.write_bytes(gzip.compress((head + "SPYG,1,1,7,1,1,1,1\n").encode()))
    with pytest.raises(ValueError, match="no SPY"):
        q.spy_close(path)
