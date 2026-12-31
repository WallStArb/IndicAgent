"""The S0 reader of session_window_price: the floor, the basis check and the build's coverage."""

from datetime import date

import numpy as np
import pytest

from src.intelligence.research.window_source import WindowGrid, under_floor_by_year

_DATES = np.array(["2010-01-04", "2010-01-05"], dtype="datetime64[D]")
_CLOSE = np.array([[10.0, 20.0], [11.0, np.nan]])
_H1, _H2 = date(2010, 1, 4), date(2010, 1, 5)


def _row(symbol="a", day=_H1, avg=9.9, n=60, of=66, close=10.0, horizon="h1", **k):
    return dict(
        symbol=symbol,
        session_date=day,
        avg_close=avg,
        n_bars=n,
        n_window_bars=of,
        daily_close=close,
        split_horizon=k.get("split", horizon),
        build_start=k.get("start", date(2003, 9, 1)),
        build_end=k.get("end", date(2026, 1, 1)),
    )


_RECORD = dict(
    code_key="k", params={"a": 1}, names=["a", "b"], off_basis=[], completed_at="2026-12-31"
)


def _read(rows, share=0.2, names=("a", "b"), record=_RECORD):
    grid = WindowGrid(_DATES, names, _CLOSE, min_bar_share=share)
    for row in rows:  # one row a chunk: nothing may depend on the chunking
        grid.add([row])
    return grid.finish(
        start=date(2007, 5, 1),
        end_exclusive=date(2025, 12, 1),
        record=record,
        code_key="k",
        params={"a": 1},
    )


def test_a_row_lands_in_its_cell_and_the_rest_are_missing():
    array, _, info = _read([_row()])
    assert array[0, 0] == 9.9 and np.isnan(array).sum() == 3
    assert info["names_without_rows"] == ["b"]
    assert info["closes_without_window_price"] == 2


def test_a_name_day_under_the_floor_has_no_price():
    array, below, info = _read([_row(n=13), _row(day=_H2, n=14, close=11.0)])
    assert np.isnan(array[0, 0]) and array[1, 0] == 9.9
    assert info["name_days_below_floor"] == 1
    member = np.ones(below.shape, dtype=bool)
    assert under_floor_by_year(below, member, _DATES) == {"2010": 1}
    assert under_floor_by_year(below, ~member, _DATES) == {"2010": 0}


@pytest.mark.parametrize("row", [_row(close=10.01), _row(symbol="b", day=_H2)])
def test_a_stored_close_that_is_not_the_panels_refuses(row):
    with pytest.raises(ValueError, match="daily_close"):
        _read([row])


def test_two_split_horizons_refuse():
    with pytest.raises(ValueError, match="2 builds"):
        _read([_row(), _row(day=_H2, close=11.0, split="h2")])


@pytest.mark.parametrize("change", [{"start": date(2004, 1, 1)}, {"end": date(2026, 6, 1)}])
def test_two_build_ranges_under_one_horizon_refuse(change):
    with pytest.raises(ValueError, match="2 builds"):
        _read([_row(), _row(day=_H2, close=11.0, **change)])


@pytest.mark.parametrize("change", [{"start": date(2008, 1, 1)}, {"end": date(2025, 1, 1)}])
def test_a_build_that_does_not_cover_the_panel_refuses(change):
    with pytest.raises(ValueError, match="does not cover"):
        _read([_row(**change)])


def test_an_empty_table_refuses():
    with pytest.raises(ValueError, match="no session_window_price"):
        _read([])


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (dict(completed_at=None), "not finished"),
        (dict(code_key="old"), "other code"),
        (dict(params={"a": 2}), "other parameters"),
        (dict(names=["a"]), "did not cover"),
    ],
)
def test_a_build_that_is_unfinished_stale_or_partial_refuses(change, words):
    with pytest.raises(ValueError, match=words):
        _read([_row()], record={**_RECORD, **change})


def test_no_build_record_refuses():
    with pytest.raises(ValueError, match="no build record"):
        _read([_row()], record=None)
