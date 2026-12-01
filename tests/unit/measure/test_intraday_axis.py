"""The intraday grid axis (todo 708): sessions are every trading day of the data span, slots are
the times of day on at least half of the days with data, and a chunked build shares one axis from
the whole universe."""

from __future__ import annotations

import asyncio
import hashlib

import numpy as np
import pandas as pd
import pytest
import structlog.testing

from src.core.market_calendar import get_market_calendar
from src.intelligence.measure import targets
from src.intelligence.measure.targets import build_target_panels
from src.intelligence.research import panel as panel_mod
from src.intelligence.research import snapshot
from tests.unit.measure.conftest import make_panel

_DAYS = ("2024-01-08", "2024-01-09", "2024-01-11", "2024-01-12")  # no data on Wed 2024-01-10


def _stamps(days, times=("14:30", "14:35", "14:40")):
    return np.array([f"{d}T{t}" for d in days for t in times], dtype="datetime64[ns]")


def _bars(stamps):
    n = len(stamps)
    return stamps, np.full(n, 10.0), np.full(n, 10.0), np.full(n, 1.0)


def test_sessions_are_every_trading_day_of_the_data_span():
    axis = snapshot.IntradayAxis.from_keys(snapshot.session_keys(_stamps(_DAYS)))
    assert [str(d) for d in axis.sessions] == [
        "2024-01-08",
        "2024-01-09",
        "2024-01-10",
        "2024-01-11",
        "2024-01-12",
    ]
    assert [int(m) for m in axis.slots.astype(int)] == [570, 575, 580]  # 09:30 .. 09:40 New York


def test_the_slot_rule_counts_only_days_with_data():
    """A time of day on 2 of the 4 data days is a slot (half of them); counting the empty trading
    day too would make it 2 of 5 and drop it."""
    stamps = np.concatenate([_stamps(_DAYS), _stamps(_DAYS[:2], ("14:45",))])
    axis = snapshot.IntradayAxis.from_keys(snapshot.session_keys(stamps))
    assert 585 in axis.slots.astype(int)
    late = np.concatenate([_stamps(_DAYS), _stamps(_DAYS[:1], ("14:45",))])
    assert 585 not in snapshot.IntradayAxis.from_keys(snapshot.session_keys(late)).slots.astype(int)


def test_a_grid_on_its_own_axis_equals_one_on_the_axis_of_its_keys():
    bars = {"a": _bars(_stamps(_DAYS)), "b": _bars(_stamps(_DAYS[1:]))}
    own = snapshot.build_grid(bars, "5m")
    keys = np.concatenate([snapshot.session_keys(b[0]) for b in bars.values()])
    given = snapshot.build_grid(bars, "5m", axis=snapshot.IntradayAxis.from_keys(keys))
    for field in ("timestamps", "open", "close", "volume", "valid"):
        np.testing.assert_array_equal(
            np.asarray(getattr(own, field)), np.asarray(getattr(given, field))
        )
    assert own.manifest == given.manifest
    assert not np.asarray(own.valid)[6:9].any()  # the empty trading day is 3 invalid rows


# The grid of _full_coverage_bars() built by build_grid as of c34809583 (before todo 708), digested
# by _grid_digest: a panel whose data covers every trading day of its span keeps these bytes.
_PRE_708_DIGEST = "b1a132e068130108984217132fecb813376dbad2b81d52d8fb1a765ad8e5fedf"
_EARLY_CLOSES = {"2024-07-03", "2024-11-29"}


def _full_coverage_bars():
    """5m bars 2024-02-20 .. 2024-12-05 (both DST switches, two early closes): 'a' on every NYSE
    trading day, 'b' on every other one, 'c' with a premarket 08:00 bar on Mondays (off grid)."""
    cal = get_market_calendar()
    days = [
        d.date()
        for d in pd.date_range("2024-02-20", "2024-12-05")
        if cal.is_trading_day("NYSE", d.date())
    ]

    def stamps(ds, extra=False):
        out = []
        for d in ds:
            n = 42 if str(d) in _EARLY_CLOSES else 78
            local = pd.date_range(f"{d} 09:30", periods=n, freq="5min", tz="America/New_York")
            if extra and d.weekday() == 0:
                local = local.insert(0, pd.Timestamp(f"{d} 08:00", tz="America/New_York"))
            out.append(local.tz_convert("UTC").tz_localize(None).values)
        return np.concatenate(out)

    def bars(ts, seed):
        rng = np.random.default_rng(seed)
        px = np.round(np.exp(np.cumsum(rng.normal(0, 1e-3, len(ts)))) * 100, 4)
        return ts.astype("datetime64[ns]"), px, px * 1.0001, np.full(len(ts), 100.0)

    return {
        "a": bars(stamps(days), 1),
        "b": bars(stamps(days[::2]), 2),
        "c": bars(stamps(days, True), 3),
    }


def _grid_digest(grid):
    h = hashlib.sha256()
    for f in ("timestamps", "open", "close", "volume", "valid"):
        h.update(np.ascontiguousarray(np.asarray(getattr(grid, f))).tobytes())
    h.update(repr(sorted(grid.manifest.items())).encode())
    h.update(repr((grid.bars_per_session, grid.symbols)).encode())
    return h.hexdigest()


def test_a_calendar_complete_panel_keeps_its_pre_708_bytes():
    """Data on every trading day of the span, across both DST switches, two early closes and
    off-grid premarket bars: the same bytes as build_grid before todo 708 (202 sessions, 78
    slots, 39 bars dropped), on its own axis and on the axis of its own keys."""
    bars = _full_coverage_bars()
    own = snapshot.build_grid(bars, "5m")
    assert _grid_digest(own) == _PRE_708_DIGEST
    keys = np.concatenate([snapshot.session_keys(b[0]) for b in bars.values()])
    given = snapshot.build_grid(bars, "5m", axis=snapshot.IntradayAxis.from_keys(keys))
    assert _grid_digest(given) == _PRE_708_DIGEST


def test_an_empty_chunk_is_an_all_nan_panel_on_the_given_axis():
    axis = snapshot.IntradayAxis.from_keys(snapshot.session_keys(_stamps(_DAYS)))
    grid = snapshot.build_grid({}, "5m", axis=axis)
    assert len(grid.timestamps) == 5 * 3 and grid.symbols == ()
    assert not np.asarray(grid.valid).any()


def test_the_axis_manifest_names_the_universe_span_and_slots():
    axis = snapshot.IntradayAxis.from_keys(snapshot.session_keys(_stamps(_DAYS)))
    record = axis.manifest()
    assert record["source"] == "universe"
    assert (record["first_session"], record["last_session"]) == ("2024-01-08", "2024-01-12")
    assert record["n_sessions"] == 5 and record["slots_minutes"] == [570, 575, 580]
    other = snapshot.IntradayAxis.from_keys(snapshot.session_keys(_stamps(_DAYS[:2])))
    assert other.manifest()["sha256"] != record["sha256"]


def test_a_bar_outside_the_given_axis_is_refused():
    axis = snapshot.IntradayAxis.from_keys(snapshot.session_keys(_stamps(_DAYS[:2])))
    with pytest.raises(ValueError, match="outside the given intraday axis"):
        snapshot.build_grid({"a": _bars(_stamps(_DAYS))}, "5m", axis=axis)


def test_no_bars_give_an_empty_axis_and_a_clear_refusal():
    axis = snapshot.IntradayAxis.from_keys(np.array([], np.int64))
    assert len(axis.sessions) == 0 and len(axis.slots) == 0
    with pytest.raises(ValueError, match="no intraday bars in the span"):
        snapshot.build_grid({}, "5m")
    with pytest.raises(ValueError, match="no intraday bars in the span"):
        snapshot.build_grid({}, "5m", axis=axis)


class _Pool:
    def __init__(self, by_chunk):
        self.by_chunk, self.calls = by_chunk, []

    async def fetch(self, sql, symbols, tf, lo, hi):
        assert sql == snapshot._CHUNK_STAMPS_SQL
        self.calls.append((list(symbols), tf))
        stamps = self.by_chunk.get(tuple(symbols), np.array([], "datetime64[ns]"))
        return [
            {"timestamp": pd.Timestamp(t).tz_localize("UTC").to_pydatetime(), "finite": True}
            for t in stamps
        ]

    async def close(self):
        pass


def test_the_universe_pass_reads_each_chunk_once_and_merges_the_keys(monkeypatch):
    pool = _Pool(
        {("a", "b"): _stamps(_DAYS[:2]), ("c", "d"): _stamps(_DAYS[2:]), ("e",): _stamps(())}
    )

    async def fake_pool(_dsn):
        return pool

    monkeypatch.setattr(snapshot, "read_only_pool", fake_pool)
    with structlog.testing.capture_logs() as logs:
        axis = asyncio.run(
            snapshot.intraday_axis(
                "dsn",
                symbols=["e", "d", "c", "b", "a"],
                tf="5m",
                start="2024-01-01T00:00:00+00:00",
                end_exclusive="2024-02-01T00:00:00+00:00",
                chunk=2,
            )
        )
    assert pool.calls == [(["a", "b"], "5m"), (["c", "d"], "5m"), (["e"], "5m")]
    assert len(axis.sessions) == 5 and len(axis.slots) == 3
    # one summary line for the whole pass, none per chunk
    [line] = [entry for entry in logs if entry["event"] == "snapshot.intraday_axis_built"]
    assert len(logs) == 1
    assert {k: line[k] for k in ("tf", "names", "chunks", "sessions", "slots")} == {
        "tf": "5m",
        "names": 5,
        "chunks": 3,
        "sessions": 5,
        "slots": 3,
    }
    assert line["seconds"] >= 0


def test_a_1d_grid_refuses_an_intraday_axis():
    axis = snapshot.IntradayAxis.from_keys(snapshot.session_keys(_stamps(_DAYS)))
    with pytest.raises(ValueError, match="intraday axis was given for a 1d grid"):
        snapshot.build_grid({"a": _bars(_stamps(_DAYS))}, "1d", axis=axis)


def test_intraday_axis_refuses_1d():
    with pytest.raises(ValueError, match="1d is calendar-complete"):
        asyncio.run(
            snapshot.intraday_axis(
                "dsn", symbols=["a"], tf="1d", start="2024", end_exclusive="2025", chunk=1
            )
        )


@pytest.mark.parametrize(
    ("tf", "n_symbols", "shared"), [("5m", 12, True), ("5m", 5, False), ("1d", 12, False)]
)
def test_chunked_intraday_targets_share_one_axis(
    monkeypatch, tmp_path, params, tf, n_symbols, shared
):
    """Every chunk of an intraday build gets the one axis; a single chunk and 1d get none."""
    sentinel = object()
    calls, axis_calls = [], []

    async def fake_axis(dsn, *, symbols, tf, start, end_exclusive, chunk):
        axis_calls.append((list(symbols), chunk))
        return sentinel

    async def fake_build_panel(dsn, out_dir, *, symbols, tf, start, end_exclusive, axis=None, **kw):
        calls.append(axis)
        return panel_mod.save(make_panel(tuple(symbols), 5, 1), out_dir)

    monkeypatch.setattr(targets.snapshot, "intraday_axis", fake_axis)
    monkeypatch.setattr(targets.snapshot, "build_panel", fake_build_panel)
    symbols = [f"S{i:02d}" for i in range(n_symbols)]
    oos = "2026-06-01T00:00:00+00:00"
    asyncio.run(build_target_panels("dsn", tmp_path, symbols, tf, "2026-01-01", oos, oos, params))
    assert calls == [sentinel if shared else None] * len(calls)
    assert len(axis_calls) == (1 if shared else 0)
    if shared:
        assert axis_calls[0] == (sorted(symbols), params.symbol_chunk_size)
