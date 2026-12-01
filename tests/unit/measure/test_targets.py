from __future__ import annotations

import asyncio
import dataclasses

import numpy as np
import pytest
import structlog

from src.intelligence.measure import targets
from src.intelligence.measure.params import MeasureParams
from src.intelligence.measure.targets import (
    build_target_panels,
    check_horizon,
    chunk_targets,
    stack_grid,
    stack_targets,
)
from src.intelligence.research import panel as panel_mod
from src.intelligence.research import snapshot
from src.intelligence.research.panel import forward_returns
from tests.unit.measure.conftest import SLOTS, make_panel


def _split(panel, sizes):
    out, start = [], 0
    for size in sizes:
        idx = slice(start, start + size)
        out.append(
            dataclasses.replace(
                panel,
                symbols=panel.symbols[idx],
                open=panel.open[:, idx],
                close=panel.close[:, idx],
                volume=panel.volume[:, idx],
            )
        )
        start += size
    return out


def test_chunk_targets_daily_is_the_kernel(daily_panel_fx):
    got = chunk_targets(daily_panel_fx, 2)
    want = forward_returns(daily_panel_fx.open, 2, session=None)
    assert np.array_equal(got, want, equal_nan=True)


def test_chunk_targets_intraday_never_crosses_a_session(intraday_panel_fx):
    p = intraday_panel_fx
    got = chunk_targets(p, 3)
    want = forward_returns(p.open, 3, session=p.session)
    assert np.array_equal(got, want, equal_nan=True)
    session = p.session
    for t in np.flatnonzero(np.isfinite(got).any(axis=1)):
        assert session[t + 1] == session[t + 1 + 3]
    # entry and exit straddling the session boundary are NaN; a signal on the session's last
    # bar enters at the next session's first open and stays inside that session
    assert np.isnan(got[SLOTS - 2]).all() and np.isnan(got[SLOTS - 3]).all()
    assert np.isfinite(got[SLOTS - 1]).all()


def test_check_horizon():
    with pytest.raises(ValueError, match="1d clock"):
        check_horizon("15m", SLOTS, SLOTS)
    check_horizon("15m", SLOTS, SLOTS - 1)
    with pytest.raises(ValueError):
        check_horizon("15m", SLOTS, 0)
    with pytest.raises(ValueError):
        check_horizon("1d", 1, 0)
    check_horizon("1d", 1, 40)


@pytest.mark.parametrize("kind", ["daily", "intraday"])
def test_chunked_equals_unchunked(kind, daily_panel_fx, intraday_panel_fx):
    panel = daily_panel_fx if kind == "daily" else intraday_panel_fx
    stack = stack_targets(_split(panel, [5, 5, 2]), 2, "2027-01-01")
    assert stack.symbols == panel.symbols
    assert np.array_equal(stack.targets, chunk_targets(panel, 2), equal_nan=True)


def test_interior_gap_in_a_chunk_raises(daily_panel_fx):
    a, b = _split(daily_panel_fx, [6, 6])
    keep = np.ones(len(b.timestamps), dtype=bool)
    keep[10] = False
    gappy = dataclasses.replace(
        b,
        timestamps=b.timestamps[keep],
        valid=b.valid[keep],
        open=b.open[keep],
        close=b.close[keep],
        volume=b.volume[keep],
    )
    with pytest.raises(ValueError, match=b.symbols[0]):
        stack_targets([a, gappy], 1, "2027-01-01")


def test_sparse_tail_chunk_with_a_common_gap_stacks_on_the_calendar():
    # The 1d tail chunk of 2026-11-30 (ZY ... ZZ, 7 names): its names share a multi-session hole
    # that the full chunks trade through. Built by S0's grid, it now stacks, and every name's
    # targets equal those of one panel holding every name (where no session is missing).
    days = np.arange("2024-01-02", "2024-02-01", dtype="datetime64[D]")
    trading = [d for d in days if np.is_busday(d) and str(d) != "2024-01-15"]  # Jan 15: MLK Day
    rng = np.random.default_rng(7)

    def bars(stamps):
        ts = np.array([f"{d}T05:00" for d in stamps], dtype="datetime64[ns]")
        opens = np.exp(np.cumsum(rng.normal(0, 0.01, len(stamps)))) * 50
        return ts, opens, opens * 1.001, np.full(len(stamps), 1e5)

    every = {f"f{i}": bars(trading) for i in range(3)}
    tail = {"ta": bars(trading[:4]), "tb": bars(trading[9:])}  # no tail name on trading[4:9]
    full_chunk = snapshot.build_grid(every, "1d")
    tail_chunk = snapshot.build_grid(tail, "1d")
    assert len(tail_chunk.timestamps) == len(trading)  # the hole is rows, not skipped
    stack = stack_targets([full_chunk, tail_chunk], 2, "2027-01-01")
    one = snapshot.build_grid({**every, **tail}, "1d")
    expected = forward_returns(np.asarray(one.open), 2)
    np.testing.assert_array_equal(stack.targets, expected)
    assert np.isnan(stack.targets[4:8, 3:]).all()  # a hole row has no tail target
    assert np.isnan(stack.targets[1:8, 3]).all()  # ta's targets stop before reaching the hole
    assert np.isfinite(stack.targets[8, 4])  # tb enters at row 9's open, its first bar


def test_late_start_chunk_is_accepted(symbols):
    full = make_panel(symbols[:5], 30, 1)
    late = make_panel(symbols[5:8], 30, 1, seed=1)
    cut = 8
    late = dataclasses.replace(
        late,
        timestamps=late.timestamps[cut:],
        valid=late.valid[cut:],
        open=late.open[cut:],
        close=late.close[cut:],
        volume=late.volume[cut:],
    )
    stack = stack_targets([full, late], 1, "2027-01-01")
    assert np.isnan(stack.targets[:cut, 5:]).all()
    assert np.isfinite(stack.targets[cut:-2, 5:]).all()


def test_mixed_clock_raises(daily_panel_fx, intraday_panel_fx):
    with pytest.raises(ValueError, match="clock"):
        stack_targets([daily_panel_fx, intraday_panel_fx], 1, "2027-01-01")


def test_duplicate_symbol_across_chunks_raises(daily_panel_fx):
    a = _split(daily_panel_fx, [5])[0]
    with pytest.raises(ValueError, match="more than one"):
        stack_targets([a, a], 1, "2027-01-01")


def test_max_target_end_is_before_end_exclusive(symbols):
    panel = make_panel(symbols, 20, 1, start="2026-01-05")
    end = str(panel.timestamps[-1] + np.timedelta64(1, "D"))  # first day past the panel
    stack = stack_targets([panel], 3, end)
    assert stack.max_target_end() < stack.end_exclusive
    assert stack.max_target_end() == panel.timestamps[-1]


def test_build_target_panels_chunks_and_guards(monkeypatch, tmp_path, params, symbols):
    calls = []

    async def fake_build_panel(dsn, out_dir, *, symbols, tf, start, end_exclusive, **kw):
        calls.append((list(symbols), tf, start, end_exclusive))
        return panel_mod.save(make_panel(tuple(symbols), 5, 1), out_dir)

    monkeypatch.setattr(targets.snapshot, "build_panel", fake_build_panel)
    oos = "2026-06-01T00:00:00+00:00"
    shuffled = list(reversed(symbols))
    paths = asyncio.run(
        build_target_panels("dsn", tmp_path, shuffled, "1d", "2026-01-01", oos, oos, params)
    )
    assert len(paths) == 3
    assert [c[0] for c in calls] == [
        sorted(symbols)[0:5],
        sorted(symbols)[5:10],
        sorted(symbols)[10:],
    ]
    assert all(c[3] == oos for c in calls)

    calls.clear()
    with pytest.raises(ValueError, match="later than oos_start"):
        asyncio.run(
            build_target_panels(
                "dsn",
                tmp_path,
                shuffled,
                "1d",
                "2026-01-01",
                "2026-06-02T00:00:00+00:00",
                oos,
                params,
            )
        )
    assert calls == []


def test_build_target_panels_logs_one_progress_line_per_panel(
    monkeypatch, tmp_path, params, symbols
):
    async def fake_build_panel(dsn, out_dir, *, symbols, **kw):
        return panel_mod.save(make_panel(tuple(symbols), 5, 1), out_dir)

    monkeypatch.setattr(targets.snapshot, "build_panel", fake_build_panel)
    oos = "2026-06-01T00:00:00+00:00"
    with structlog.testing.capture_logs() as logs:
        asyncio.run(
            build_target_panels("dsn", tmp_path, symbols, "1d", "2026-01-01", oos, oos, params)
        )
    lines = [line for line in logs if line["event"] == "measure.panel_built"]
    assert [(line["panel"], line["of"], line["first_symbol"]) for line in lines] == [
        (1, 3, sorted(symbols)[0]),
        (2, 3, sorted(symbols)[5]),
        (3, 3, sorted(symbols)[10]),
    ]
    assert all(line["seconds"] >= 0 and line["peak_rss_mb"] > 0 for line in lines)


def test_params_validation(params):
    with pytest.raises(ValueError):
        dataclasses.replace(params, min_stride=0)
    with pytest.raises(ValueError):
        dataclasses.replace(params, fdr_alpha=1.0)
    assert isinstance(params, MeasureParams)


def _intraday_bars(days, rng, minutes=("14:30", "14:35", "14:40")):
    """5m bars at the given UTC times (09:30, 09:35, 09:40 New York in January) on each day."""
    ts = np.array([f"{d}T{m}" for d in days for m in minutes], dtype="datetime64[ns]")
    opens = np.exp(np.cumsum(rng.normal(0, 0.001, len(ts)))) * 50
    return ts, opens, opens * 1.0005, np.full(len(ts), 1e4)


def _january_sessions():
    days = np.arange("2024-01-02", "2024-02-01", dtype="datetime64[D]")
    return [d for d in days if np.is_busday(d) and str(d) != "2024-01-15"]  # Jan 15: MLK Day


def test_a_sparse_intraday_chunk_stacks_with_the_missing_session_as_nan_rows():
    """Todo 708, chunk 80's shape (2003-11: SF alone, no 5m bar on 2003-11-05): a chunk whose only
    name skips a session the other chunk trades. The intraday axis used to be the chunk's own bar
    dates, so the session was skipped and stack_grid refused the chunk. Now it is a NaN row block
    on the chunk's own calendar-complete axis and on the universe axis alike, and the targets
    equal those of one panel holding every name."""
    rng = np.random.default_rng(11)
    trading = _january_sessions()
    dense = {f"d{i}": _intraday_bars(trading, rng) for i in range(3)}
    sparse = {"sf": _intraday_bars([d for d in trading if str(d) != "2024-01-10"], rng)}
    one = snapshot.build_grid({**dense, **sparse}, "5m")
    hole = trading.index(np.datetime64("2024-01-10")) * 3

    keys = np.concatenate(
        [snapshot.session_keys(b[0]) for b in (*dense.values(), *sparse.values())]
    )
    axis = snapshot.IntradayAxis.from_keys(keys)
    for build in (
        lambda c: snapshot.build_grid(c, "5m"),
        lambda c: snapshot.build_grid(c, "5m", axis=axis),
    ):
        chunks = [build(c) for c in (dense, sparse)]
        np.testing.assert_array_equal(np.asarray(chunks[1].timestamps), np.asarray(one.timestamps))
        assert np.isnan(np.asarray(chunks[1].close)[hole : hole + 3]).all()
        assert not np.asarray(chunks[1].valid)[hole : hole + 3].any()
        stack = stack_targets(chunks, 1, "2027-01-01")
        np.testing.assert_array_equal(stack.targets, chunk_targets(one, 1))


def test_a_dense_and_a_sparse_chunk_get_one_slot_set_from_the_universe_axis():
    """Per-chunk slot choice can disagree: a chunk whose few names trade an extra time of day on
    most of their sessions keeps it as a slot, the dense chunk does not, and stack_grid refuses
    the mixed clock. The universe axis gives both the same slots."""
    rng = np.random.default_rng(12)
    trading = _january_sessions()
    dense = {f"d{i}": _intraday_bars(trading, rng) for i in range(4)}
    extra = ("14:30", "14:35", "14:40", "21:00")  # 16:00 New York: an after-hours print
    sparse = {"x": _intraday_bars(trading, rng, extra)}
    own = [snapshot.build_grid(c, "5m") for c in (dense, sparse)]
    assert own[0].bars_per_session != own[1].bars_per_session
    with pytest.raises(ValueError, match="disagree on the clock"):
        stack_grid(own, "2027-01-01")

    keys = np.concatenate(
        [snapshot.session_keys(b[0]) for b in (*dense.values(), *sparse.values())]
    )
    axis = snapshot.IntradayAxis.from_keys(keys)
    shared = [snapshot.build_grid(c, "5m", axis=axis) for c in (dense, sparse)]
    np.testing.assert_array_equal(
        np.asarray(shared[0].timestamps), np.asarray(shared[1].timestamps)
    )
    stack_grid(shared, "2027-01-01")
