"""A finer source's grid rides the shared IntradayAxis (todo 715). The old construction, a pseudo
symbol joined into every chunk's build, is kept here as the oracle: the new one must give the same
timestamps, the same `valid` rows and the same chunk arrays, byte for byte."""

from __future__ import annotations

import asyncio
import dataclasses
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from src.intelligence.research import snapshot

_DAYS = ("2024-01-08", "2024-01-09", "2024-01-11", "2024-01-12")  # nobody trades Wed 2024-01-10
_TIMES = ("14:30", "14:35", "14:40")


def _stamps(days, times=_TIMES):
    return np.array([f"{d}T{t}" for d in days for t in times], dtype="datetime64[ns]")


def _bars(stamps, close=10.0, nan_at=()):
    n = len(stamps)
    closes = np.full(n, close)
    for i in nan_at:
        closes[i] = np.nan
    return stamps, np.full(n, 10.0), closes, np.full(n, 1.0)


def _old_axis_and_chunk(all_bars, chunk_bars, tf="5m", fields=()):
    """The pre-715 construction: the union of every symbol's timestamps as one pseudo symbol."""
    union = np.unique(np.concatenate([b[0] for b in all_bars.values()]))
    finite = np.concatenate([b[0][np.isfinite(b[2])] for b in all_bars.values()])
    axis_close = np.where(np.isin(union, finite), 1.0, np.nan)
    ones = np.ones(len(union))
    axis_bars = (union, ones, axis_close, ones)
    axis = snapshot.build_grid({"__axis__": axis_bars}, tf, fields)
    full = snapshot.build_grid({**chunk_bars, "__axis__": axis_bars}, tf, fields)
    keep = len(chunk_bars)
    names = ("open", "close", "volume")
    chunk = dataclasses.replace(
        full, symbols=full.symbols[:keep], **{f: getattr(full, f)[:, :keep] for f in names}
    )
    return axis, chunk


class _Pool:
    """Rows the universe pass reads: one (timestamp, finite) pair per distinct time per chunk."""

    def __init__(self, bars):
        self.bars = bars

    async def fetch(self, sql, symbols, tf, lo, hi):
        assert sql == snapshot._CHUNK_STAMPS_SQL
        rows = {
            (pd.Timestamp(t).tz_localize("UTC").to_pydatetime(), bool(np.isfinite(c)))
            for s in symbols
            for t, c in zip(self.bars[s][0], self.bars[s][2], strict=True)
        }
        return [{"timestamp": t, "finite": f} for t, f in sorted(rows)]


_WINDOW = (datetime(2024, 1, 1, tzinfo=UTC), datetime(2024, 2, 1, tzinfo=UTC))


@pytest.mark.parametrize("chunk", [1, 2, 5])
def test_the_new_source_grid_equals_the_pseudo_symbol_construction(chunk):
    bars = {
        "a": _bars(_stamps(_DAYS)),
        "b": _bars(_stamps(_DAYS[:2]), nan_at=(0, 1)),  # a NaN close is a bar, not a live row
        "c": _bars(_stamps(_DAYS[2:], ("14:30", "14:45"))),  # 14:45 is off the regular slots
        "d": _bars(_stamps(_DAYS[1:3])),
        "e": _bars(_stamps(("2024-01-09",), ("14:30",)), nan_at=(0,)),  # only a NaN bar at 14:30
    }
    new_axis = asyncio.run(snapshot._universe_axis(_Pool(bars), list(bars), "5m", *_WINDOW, chunk))
    old_axis, _ = _old_axis_and_chunk(bars, {"a": bars["a"]})
    assert np.array_equal(new_axis.timestamps(), old_axis.timestamps)
    assert np.array_equal(new_axis.valid(), old_axis.valid)
    assert len(new_axis.slots) == old_axis.bars_per_session
    names = sorted(bars)
    for i in range(0, len(names), chunk):
        part = {s: bars[s] for s in names[i : i + chunk]}
        _, old_chunk = _old_axis_and_chunk(bars, part)
        new_chunk = dataclasses.replace(
            snapshot.build_grid(part, "5m", axis=new_axis), valid=new_axis.valid()
        )
        assert new_chunk.symbols == old_chunk.symbols
        assert np.array_equal(new_chunk.timestamps, old_chunk.timestamps)
        assert np.array_equal(new_chunk.valid, old_chunk.valid)
        for f in ("open", "close", "volume"):
            assert np.array_equal(getattr(new_chunk, f), getattr(old_chunk, f), equal_nan=True)


def test_a_row_only_nan_closes_traded_is_in_the_clock_but_not_valid():
    # "e" has a bar at 14:30 on the two days "a" does not trade it; its closes are NaN, so those
    # rows stay on the clock (a time some name has a bar) but are not valid; the empty Wednesday too.
    bars = {
        "a": _bars(_stamps(_DAYS, ("14:35", "14:40"))),
        "e": _bars(_stamps(_DAYS, ("14:30",)), nan_at=range(4)),
    }
    axis = asyncio.run(snapshot._universe_axis(_Pool(bars), list(bars), "5m", *_WINDOW, 1))
    assert [int(m) for m in axis.slots.astype(int)] == [570, 575, 580]
    valid = axis.valid().reshape(len(axis.sessions), len(axis.slots))
    assert valid[:, 0].sum() == 0  # 14:30 is never live: every close there is NaN
    assert valid[:, 1:].sum() == 8  # four traded days, two live slots each; Wednesday has none


def test_build_panel_refuses_an_axis_read_over_another_window():
    axis = snapshot.IntradayAxis.from_keys(snapshot.session_keys(_stamps(_DAYS)), window=_WINDOW)
    with pytest.raises(ValueError, match="the intraday axis was read over"):
        asyncio.run(
            snapshot.build_panel(
                "dsn",
                None,
                symbols=["a"],
                tf="5m",
                start="2024-01-02T00:00:00+00:00",
                end_exclusive="2024-02-01T00:00:00+00:00",
                axis=axis,
            )
        )
