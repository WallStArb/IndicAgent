"""Total-return prices for research panels (todo 428)."""

import dataclasses
from datetime import date

import numpy as np
import pandas as pd
import pytest

from src.intelligence.research import dividends, legs, snapshot
from src.intelligence.research import panel as panel_mod
from src.intelligence.research.dividends import DividendGrid
from src.intelligence.research.panel import Panel, daily_panel, forward_returns
from src.intelligence.research.spec import parse_spec_text
from tests.unit.research.test_spec import FAMILY, _hash

SUSPECT = 0.10
RULE = dividends.DisputeRule(rel_tolerance=0.10, noise_margin=1.25)


def _grid(symbols, n_sessions, yields=None, events=(), single=(), uncovered=()):
    """yields: a full [S, m] array, or events {(session, col): yield}; single: (session, col)
    events only one source reports; uncovered: (session, col) pairs outside coverage."""
    m = len(symbols)
    y = np.zeros((n_sessions, m)) if yields is None else yields
    s = np.zeros((n_sessions, m))
    c = np.ones((n_sessions, m), dtype=bool)
    for (k, j), v in dict(events).items():
        y[k, j] = v
    for k, j in single:
        s[k, j] = y[k, j]
    for k, j in uncovered:
        c[k, j] = False
    return DividendGrid(tuple(symbols), y, s, c)


def _hy_daily(n=1500, m=6, seed=0, annual_yield=0.08):
    """Zero-alpha total-return walks; the first half of the names pay a quarterly dividend, so
    their stored (price-only) series drift down by the yield. Returns (raw panel, grid, TR
    closes, TR opens)."""
    rng = np.random.default_rng(seed)
    tr = 100 * np.exp(np.cumsum(rng.normal(0, 0.012, (n, m)), axis=0))
    tr_open = tr * np.exp(rng.normal(0, 0.003, (n, m)))
    y = np.zeros((n, m))
    y[63::63, : m // 2] = annual_yield / 4
    factor = np.cumprod(1 - y, axis=0)  # the price-only series: TR x product of (1 - y)
    raw = daily_panel(tr * factor, opens=tr_open * factor)
    return raw, _grid(raw.symbols, n, yields=y), tr, tr_open


def test_grid_maps_ex_dates_to_sessions():
    sessions = np.array(["2024-01-02", "2024-01-03", "2024-01-05"], dtype="datetime64[D]")
    grid = dividends.dividend_grid(
        sessions,
        ("A", "B"),
        {"A": (date(2024, 1, 3), date(2024, 1, 5))},
        [
            ("A", date(2024, 1, 4), 0.01, 0.01, 100.0),  # a holiday: shows on the next session
            ("A", date(2024, 1, 5), 0.02, None, None),  # same session, Yahoo only: compounds
            ("A", date(2023, 12, 29), 0.5, 0.5, 10.0),  # before the panel
            ("A", date(2024, 1, 8), 0.5, 0.5, 10.0),  # after it
            ("Z", date(2024, 1, 3), 0.5, 0.5, 10.0),  # not a panel symbol
        ],
        RULE,
    )
    assert grid.div_yield[:, 0] == pytest.approx([0, 0, 0.03])  # one prior close: yields add
    assert grid.div_unconfirmed_yield[:, 0].tolist() == [0, 0, 0.02]  # per event, not compound
    assert grid.div_covered[:, 0].tolist() == [False, True, True]
    assert not grid.div_covered[:, 1].any()  # B has no coverage row: unknown everywhere


def test_session_dates_are_exchange_local():
    ts = np.array(["2024-01-02T14:30", "2024-01-02T20:45", "2024-01-03T14:30", "2024-01-03T20:45"])
    p = dataclasses.replace(
        daily_panel(np.ones((4, 1))), timestamps=ts.astype("datetime64[m]"), bars_per_session=2
    )
    assert snapshot.session_dates(p).tolist() == [date(2024, 1, 2), date(2024, 1, 3)]


def test_daily_total_return_recovers_the_total_return_series_exactly():
    raw, grid, tr, tr_open = _hy_daily()
    out = dividends.total_return(raw, grid, SUSPECT)
    np.testing.assert_allclose(out.close, tr, rtol=1e-12)
    np.testing.assert_allclose(out.open, tr_open, rtol=1e-12)
    assert out.manifest["total_return"]["events_applied"] == int((grid.div_yield > 0).sum())
    # The raw daily open-to-open target carries every ex-date drop; the corrected one does not.
    raw_fwd, tr_fwd = forward_returns(raw.open), forward_returns(out.open)
    ex_rows = np.flatnonzero(grid.div_yield[:, 0] > 0) - 2  # entry t+1, exit t+2
    assert np.all(tr_fwd[ex_rows, 0] - raw_fwd[ex_rows, 0] == pytest.approx(-np.log1p(-0.02)))


def test_a_price_drop_of_exactly_the_dividend_is_a_zero_total_return():
    """Code review counterexample: 100 then 90 ex a $10 dividend (y = 0.10) must be flat."""
    raw = daily_panel(np.array([[100.0], [90.0]]), opens=np.array([[100.0], [90.0]]))
    out = dividends.total_return(raw, _grid(raw.symbols, 2, events={(1, 0): 0.10}), SUSPECT)
    assert np.log(out.close[1, 0] / out.close[0, 0]) == pytest.approx(0.0, abs=1e-15)


def test_family9_guard_a_high_yield_name_with_no_alpha_shows_no_price_level_signal():
    """done-when of todo 428: a price-level feature (distance from the trailing 252-session high)
    on the total-return panel is the feature of the zero-alpha total-return walk itself, so a
    high-yield name carries no dividend-made signal. On price-only data it does."""

    def dist_from_high(close):
        return np.log(close / pd.DataFrame(close).rolling(252).max().to_numpy())

    def payer_gap(close):
        d = dist_from_high(close)
        return np.nanmean(d[:, :3]) - np.nanmean(d[:, 3:])

    raw, grid, tr, _ = _hy_daily(n=2000)
    out = dividends.total_return(raw, grid, SUSPECT)
    np.testing.assert_allclose(dist_from_high(out.close), dist_from_high(tr), atol=1e-12)
    assert payer_gap(raw.close) < payer_gap(out.close) - 0.02  # price-only pushes payers down


def _intraday(n_sessions=4, bps=4, m=2, seed=1):
    rng = np.random.default_rng(seed)
    n = n_sessions * bps
    close = 50 * np.exp(np.cumsum(rng.normal(0, 0.004, (n, m)), axis=0))
    start = np.datetime64("2024-01-02T14:30", "m")
    day, bar = np.timedelta64(1, "D"), np.timedelta64(15, "m")
    ts = np.array([start + d * day + b * bar for d in range(n_sessions) for b in range(bps)])
    return Panel(
        tf="15m",
        symbols=tuple(f"s{j}" for j in range(m)),
        timestamps=ts,
        bars_per_session=bps,
        valid=np.ones(n, dtype=bool),
        open=close * np.exp(rng.normal(0, 0.001, (n, m))),
        close=close,
        volume=np.ones((n, m)),
    )


def test_intraday_returns_are_unchanged_and_the_overnight_leg_gains_the_dividend():
    raw = _intraday()
    out = dividends.total_return(raw, _grid(raw.symbols, 4, events={(2, 0): 0.03}), SUSPECT)
    np.testing.assert_allclose(  # targets never cross the gap: unchanged up to rounding
        forward_returns(out.open, 1, raw.session, closes=out.close),
        forward_returns(raw.open, 1, raw.session, closes=raw.close),
        rtol=0,
        atol=1e-14,
    )
    r_raw = panel_mod.bar_returns(legs.session_legs(raw))
    r_tr = panel_mod.bar_returns(legs.session_legs(out))
    overnight = 2 * legs.LEGS  # session 2's row 0: previous close to this open
    assert r_tr[overnight, 0] - r_raw[overnight, 0] == pytest.approx(-np.log1p(-0.03))
    others = np.ones(r_raw.shape, dtype=bool)
    others[overnight, 0] = False
    np.testing.assert_allclose(r_tr[others], r_raw[others], rtol=1e-12, equal_nan=True)


def test_prices_outside_coverage_are_nan_and_an_uncovered_symbol_is_dropped():
    n = 30
    raw = daily_panel(np.full((n, 3), 10.0), opens=np.full((n, 3), 10.0))
    uncovered = [(k, 0) for k in range(5)] + [(k, 2) for k in range(n)]
    out = dividends.total_return(raw, _grid(raw.symbols, n, uncovered=uncovered), SUSPECT)
    assert out.symbols == ("s0", "s1")
    assert np.isnan(out.close[:5, 0]).all() and np.isfinite(out.close[5:, 0]).all()
    assert out.manifest["total_return"]["symbols_without_coverage"] == ["s2"]


def test_a_large_single_source_yield_splits_the_symbol_instead_of_being_applied():
    n = 40
    raw = daily_panel(np.full((n, 2), 10.0), opens=np.full((n, 2), 10.0))
    grid = _grid(
        raw.symbols, n, events={(20, 0): 0.5, (20, 1): 0.5, (30, 0): 0.01}, single=[(20, 0)]
    )
    out = dividends.total_return(raw, grid, SUSPECT)
    assert out.symbols == ("s0", "s0~1", "s1")  # s1's 50% is confirmed by both: applied
    before, after = out.close[:, 0], out.close[:, 1]
    assert np.isfinite(before[:20]).all() and np.isnan(before[20:]).all()
    assert np.isnan(after[:20]).all() and np.isfinite(after[20:]).all()
    fwd = forward_returns(out.open)
    assert np.isnan(fwd[18, :2]).all()  # the one return spanning the suspect ex-date (19 -> 20)
    assert fwd[17, 0] == 0 and fwd[19, 1] == 0  # returns on either side are intact
    assert fwd[28, 1] == pytest.approx(-np.log1p(-0.01))  # later dividends still apply
    assert fwd[18, 2] == pytest.approx(-np.log1p(-0.5))
    assert out.manifest["total_return"]["splits"] == [["s0~1", str(raw.timestamps[20])]]


def test_suspect_is_judged_per_event_and_a_yield_of_one_always_splits():
    n = 10
    raw = daily_panel(np.full((n, 3), 10.0), opens=np.full((n, 3), 10.0))
    sessions = np.datetime64("2024-01-01") + np.arange(n)
    cover = {s: (date(2024, 1, 1), date(2024, 1, 10)) for s in raw.symbols}
    grid = dividends.dividend_grid(
        sessions,
        raw.symbols,
        cover,
        [
            ("s0", date(2024, 1, 5), 0.02, None, None),  # small, unconfirmed
            ("s0", date(2024, 1, 5), 0.30, 0.30, 50.0),  # large, confirmed, same session
            ("s1", date(2024, 1, 5), 1.0, 1.0, 50.0),  # confirmed but no finite factor
        ],
        RULE,
    )
    out = dividends.total_return(raw, grid, SUSPECT)
    assert out.symbols == ("s0", "s1", "s1~1", "s2")
    fwd = forward_returns(out.open)
    # s0's session (index 4) compounds both events and applies them: the small unconfirmed one
    # does not taint the confirmed special.
    assert fwd[2, 0] == pytest.approx(-np.log(1 - 0.32), rel=1e-12)


def test_a_real_snapshot_in_synthetic_mode_is_refused_under_a_total_return_spec():
    import asyncio

    from src.intelligence.research import runner as runner_mod

    spec = parse_spec_text(
        FAMILY.replace(
            '  end_exclusive: "2025-12-24"\n',
            '  end_exclusive: "2025-12-24"\n  total_return: {suspect_yield: 0.1}\n',
        )
    )
    raw, _, _, _ = _hy_daily(n=50)
    real = dataclasses.replace(raw, manifest={"source": snapshot.PRICE_SOURCE})
    with pytest.raises(ValueError, match="real mode"):
        asyncio.run(runner_mod._analysis_panel(spec, None, real=False, panel=real))


def test_grid_aligns_by_name_and_a_missing_symbol_is_uncovered():
    raw, grid, _, _ = _hy_daily(n=50)
    narrowed = panel_mod.select_symbols(raw, ["s4", "s1"])
    out = dividends.total_return(narrowed, grid, SUSPECT)
    assert out.symbols == ("s1", "s4")
    aligned = grid.aligned(("s4", "zz"))
    np.testing.assert_array_equal(aligned.div_yield[:, 0], grid.div_yield[:, 4])
    assert not aligned.div_covered[:, 1].any()
    with pytest.raises(ValueError, match="sessions"):
        dividends.total_return(raw, _grid(raw.symbols, 49), SUSPECT)


def test_identity_grid_changes_nothing():
    raw, _, _, _ = _hy_daily(n=50)
    out = dividends.total_return(raw, dividends.no_dividends(raw), SUSPECT)
    np.testing.assert_array_equal(out.close, raw.close)
    assert out.symbols == raw.symbols


def test_snapshot_without_dividends_keeps_its_bytes_and_one_with_them_round_trips(tmp_path):
    raw, grid, _, _ = _hy_daily(n=50)
    plain = panel_mod.save(raw, tmp_path / "a")
    assert not list(plain.glob("div_*.npy")) and dividends.load_grid(plain) is None
    assert plain.name == panel_mod.save(raw, tmp_path / "c", None).name
    with_div = panel_mod.save(raw, tmp_path / "b", grid.arrays())
    loaded = dividends.load_grid(with_div)
    assert loaded.symbols == raw.symbols
    np.testing.assert_array_equal(loaded.div_yield, grid.div_yield)
    assert panel_mod.load(with_div).symbols == raw.symbols


@pytest.mark.parametrize("seed", range(5))
def test_future_dividend_facts_never_move_an_earlier_price(seed):
    """Causality of the transform itself (S3's probe perturbs prices, not the dividend grid)."""
    rng = np.random.default_rng(seed)
    raw, g, _, _ = _hy_daily(n=300, seed=seed)
    t = int(rng.integers(50, 250))
    late = np.arange(300)[:, None] > t
    future = DividendGrid(
        g.symbols,
        np.where(late, rng.uniform(0, 0.3, g.div_yield.shape), g.div_yield),
        np.where(late, rng.uniform(0, 0.3, g.div_yield.shape), g.div_unconfirmed_yield),
        np.where(late, rng.random(g.div_covered.shape) > 0.3, g.div_covered),
    )
    base = dividends.total_return(raw, g, SUSPECT)
    moved = dividends.total_return(raw, future, SUSPECT)
    for j, sym in enumerate(base.symbols):
        if sym in moved.symbols:
            k = moved.symbols.index(sym)
            np.testing.assert_array_equal(moved.close[: t + 1, k], base.close[: t + 1, j])
            np.testing.assert_array_equal(moved.open[: t + 1, k], base.open[: t + 1, j])


def test_total_return_is_hashed_only_when_set():
    """Specs written before todo 428 (family 1, book_v1) keep their recorded hashes."""
    with_tr = FAMILY.replace(
        '  end_exclusive: "2025-12-24"\n',
        '  end_exclusive: "2025-12-24"\n  total_return: {suspect_yield: 0.1}\n',
    )
    assert parse_spec_text(with_tr).panel.total_return.suspect_yield == 0.1
    assert _hash(with_tr) != _hash(FAMILY)
    assert parse_spec_text(FAMILY).panel.total_return is None


@pytest.mark.parametrize(
    ("yahoo", "ibkr", "close", "expected"),
    [
        (0.004, 0.0041, 15.0, (0.004, 0.0)),  # agree within rounding (0.02 / 15): Yahoo, confirmed
        (0.150, 0.1485, 100.0, (0.150, 0.0)),  # code review: 1% apart on $100 is vendor noise
        (0.6316, 0.2360, 40.0, (0.2360, 0.6316)),  # WY 2010: disputed, IBKR applied, unconfirmed
        (0.01, None, None, (0.01, 0.01)),  # Yahoo only
        (None, 0.01, 30.0, (0.01, 0.01)),  # IBKR only (a Yahoo hole)
    ],
)
def test_resolve_event(yahoo, ibkr, close, expected):
    assert dividends.resolve_event(yahoo, ibkr, close, RULE) == pytest.approx(expected)


def test_a_disputed_large_special_splits_and_a_disputed_small_one_uses_ibkr():
    n = 10
    raw = daily_panel(np.full((n, 2), 40.0), opens=np.full((n, 2), 40.0))
    sessions = np.datetime64("2024-01-01") + np.arange(n)
    cover = {s: (date(2024, 1, 1), date(2024, 1, 10)) for s in raw.symbols}
    events = [
        ("s0", date(2024, 1, 5), 0.6316, 0.2360, 40.0),  # WY-like: above suspect_yield
        ("s1", date(2024, 1, 5), 0.0441, 0.0036, 40.0),  # GLNG-like: disputed, below it
    ]
    out = dividends.total_return(
        raw, dividends.dividend_grid(sessions, raw.symbols, cover, events, RULE), SUSPECT
    )
    assert out.symbols == ("s0", "s0~1", "s1")
    assert forward_returns(out.open)[2, 2] == pytest.approx(-np.log1p(-0.0036))


# Massive as a coverage source (todo 651).

D = np.datetime64("2024-01-01") + np.arange(12)  # sessions 2024-01-01 .. 2024-01-12


def _day(k: int) -> date:
    return D[k].astype(date)


def _massive(sym, k, y, declared=None):
    return dividends.MassiveYieldEvent(sym, _day(k), y, declared)


def _massive_grid(symbols, span, events=(), gaps=None, yahoo=None, reconciled=()):
    return dividends.dividend_grid(
        D,
        tuple(symbols),
        yahoo or {},
        list(reconciled),
        RULE,
        gaps=gaps,
        massive_coverage=dict.fromkeys(symbols, span),
        massive_events=events,
    )


def test_covered_mask_is_the_closed_span_minus_closed_gaps():
    got = dividends.covered_mask(D, (_day(2), _day(9)), [(_day(4), _day(5)), (_day(9), _day(11))])
    assert np.flatnonzero(got).tolist() == [2, 3, 6, 7, 8]


def test_massive_covers_inside_its_claim_and_outside_its_gaps():
    grid = _massive_grid(
        ["M"],
        (_day(2), _day(9)),
        [_massive("M", 3, 0.02), _massive("M", 5, 0.03), _massive("M", 11, 0.04)],
        gaps={("M", "massive"): [(_day(5), _day(6))]},
    )
    assert np.flatnonzero(grid.div_covered[:, 0]).tolist() == [2, 3, 4, 7, 8, 9]
    assert np.flatnonzero(grid.div_yield[:, 0]).tolist() == [3]  # gap and post-claim events drop
    # one source: unconfirmed at its yield, so suspect_yield judges it like any lone event
    assert grid.div_unconfirmed_yield[3, 0] == pytest.approx(0.02)


def test_yahoo_wins_where_it_covers_and_never_meets_massive_on_one_session():
    grid = _massive_grid(
        ["A"],
        (_day(0), _day(8)),
        [_massive("A", 6, 0.40), _massive("A", 1, 0.02)],
        yahoo={"A": (_day(4), _day(11))},
        reconciled=[("A", _day(6), 0.01, 0.01, 50.0), ("A", _day(2), None, 0.05, 50.0)],
    )
    assert grid.div_covered[:, 0].all()
    # session 6 is Yahoo's: its confirmed event only; Massive's 0.40 on that date is not read
    assert grid.div_yield[6, 0] == pytest.approx(0.01) and grid.div_unconfirmed_yield[6, 0] == 0
    # sessions 0..3 are Massive's: its event at 1 applies, the IBKR-only fact at 2 does not
    assert grid.div_yield[1, 0] == pytest.approx(0.02) and grid.div_yield[2, 0] == 0


def test_two_massive_ex_dates_on_one_session_add_and_keep_the_larger_unconfirmed():
    sessions = np.array(["2024-01-02", "2024-01-03", "2024-01-05"], dtype="datetime64[D]")
    grid = dividends.dividend_grid(
        sessions,
        ("M",),
        {},
        [],
        RULE,
        massive_coverage={"M": (date(2024, 1, 2), date(2024, 1, 5))},
        massive_events=[
            dividends.MassiveYieldEvent(
                "M", date(2024, 1, 4), 0.01, None
            ),  # a holiday: next session
            dividends.MassiveYieldEvent("M", date(2024, 1, 5), 0.02, date(2023, 12, 1)),
        ],
    )
    assert grid.div_yield[:, 0] == pytest.approx([0, 0, 0.03])
    assert grid.div_unconfirmed_yield[:, 0] == pytest.approx([0, 0, 0.02])


def test_a_massive_event_declared_after_its_ex_date_leaves_its_session_unknown():
    grid = _massive_grid(
        ["M"],
        (_day(0), _day(11)),
        [
            _massive("M", 3, 0.02, declared=_day(4)),  # declared the day after: look-ahead
            _massive("M", 6, 0.02, declared=_day(6)),  # declared on the ex-date: knowable
        ],
    )
    assert not grid.div_covered[3, 0] and grid.div_yield[3, 0] == 0
    assert grid.div_covered[6, 0] and grid.div_yield[6, 0] == pytest.approx(0.02)


def test_a_yahoo_only_symbol_keeps_its_grid_bit_for_bit_next_to_massive_names():
    yahoo = {"A": (_day(1), _day(10))}
    reconciled = [("A", _day(3), 0.01, 0.0101, 40.0), ("A", _day(5), None, 0.02, 40.0)]
    before = dividends.dividend_grid(D, ("A",), yahoo, reconciled, RULE)
    after = dividends.dividend_grid(
        D,
        ("A", "M"),
        yahoo,
        reconciled + [("M", _day(4), 0.03, None, None)],
        RULE,
        gaps={("M", "massive"): [(_day(2), _day(2))]},
        massive_coverage={"M": (_day(0), _day(11))},
        massive_events=[_massive("M", 4, 0.03), _massive("A", 3, 0.5)],  # A has no claim
    )
    for name, a in before.arrays().items():
        assert a[:, 0].tobytes() == after.arrays()[name][:, 0].tobytes(), name


def test_a_hole_inside_coverage_reopens_the_name_as_a_new_segment():
    raw = daily_panel(np.full((12, 1), 20.0), opens=np.full((12, 1), 20.0))
    grid = _massive_grid(
        raw.symbols, (_day(2), _day(11)), gaps={("s0", "massive"): [(_day(5), _day(6))]}
    )
    out = dividends.total_return(raw, grid, SUSPECT)
    assert out.symbols == ("s0", "s0~1")
    assert np.flatnonzero(np.isfinite(out.close[:, 0])).tolist() == [2, 3, 4]
    assert np.flatnonzero(np.isfinite(out.close[:, 1])).tolist() == list(range(7, 12))
    fwd = forward_returns(out.open)  # fwd[t] spans open[t+1] -> open[t+2]: none spans the hole
    assert np.flatnonzero(np.isfinite(fwd[:, 0])).tolist() == [1, 2]
    assert np.flatnonzero(np.isfinite(fwd[:, 1])).tolist() == [6, 7, 8, 9]
    assert out.manifest["total_return"]["splits"] == [["s0~1", str(raw.timestamps[7])]]


def test_a_large_lone_massive_event_splits_like_any_one_source_event():
    raw = daily_panel(np.full((12, 1), 20.0), opens=np.full((12, 1), 20.0))
    grid = _massive_grid(raw.symbols, (_day(0), _day(11)), [_massive("s0", 6, 0.25)])
    out = dividends.total_return(raw, grid, SUSPECT)
    assert out.symbols == ("s0", "s0~1")
    assert out.manifest["total_return"]["events_applied"] == 0


def test_a_late_declared_event_still_splits_a_panel_that_takes_unknown_as_price():
    """Todo 846 option A: it is never applied, but above suspect_yield it must not leave a step."""
    grid = _massive_grid(
        ["M"],
        (_day(0), _day(11)),
        [_massive("M", 3, 0.5, declared=_day(4)), _massive("M", 3, 0.3, declared=_day(5))],
    )
    assert not grid.div_covered[3, 0] and grid.div_yield[3, 0] == 0
    assert grid.div_unconfirmed_yield[3, 0] == pytest.approx(0.5)
    outside = _massive_grid(["M"], (_day(6), _day(11)), [_massive("M", 3, 0.5, declared=_day(4))])
    assert outside.div_unconfirmed_yield[3, 0] == 0  # no claim there: nothing recorded


_DAYS = np.array(["2024-01-02", "2024-01-03", "2024-01-04"], dtype="datetime64[D]")
_COVERED = {"A": (date(2024, 1, 2), date(2024, 1, 4))}
_T = date(2024, 1, 3)


def _spin(value_yield, prev=100.0, close=80.0, split=1.0, ratio=0.5):
    """A distribution whose value over the parent's prior close is value_yield."""
    if value_yield is None:
        return dividends.Distribution("A", _T, None)
    return dividends.Distribution(
        "A", _T, dividends.Parts(ratio, split, prev, close, value_yield * prev / ratio)
    )


def _with(distributions, events=(), massive=(), covered=_COVERED, suspect=SUSPECT):
    return dividends.dividend_grid(
        _DAYS,
        ("A",),
        covered,
        list(events),
        RULE,
        massive_events=list(massive),
        massive_coverage={"A": (date(2024, 1, 2), date(2024, 1, 4))},
        distributions=distributions,
        suspect_yield=suspect,
    )


def _cash(y):
    return ("A", _T, y, y, 100.0)


def _return_across_t(grid, prev, close):
    """The total-return close-to-close return over T of a panel holding prev then close."""
    prices = np.array([[prev], [close], [close]])
    raw = daily_panel(prices, opens=prices)
    out = dividends.total_return(raw, dataclasses.replace(grid, symbols=raw.symbols), SUSPECT)
    assert out.symbols == raw.symbols
    return out.close[1, 0] / out.close[0, 0] - 1


# The rule: r = (s*P(T) + q*C(T)) / P(T-1) - 1, with P as traded; the panel's prices are
# split-adjusted, so its prior close is P(T-1)/s. A cash dividend d = D/P(T-1) beside the
# distribution is grossed up as every cash dividend is: (1 + r) / (1 - d) - 1.
@pytest.mark.parametrize("split", [1.0, 3.0])
@pytest.mark.parametrize(
    ("children", "cash"),
    [
        ([(0.5, 60.0)], 0.0),
        ([(0.5, 40.0), (0.25, 12.0)], 0.0),
        ([(0.5, 60.0)], 0.01),
    ],
)
def test_the_panel_return_over_a_distribution_is_the_rules_return(split, children, cash):
    prev, close = 100.0, 70.0 / split
    rows = [
        dividends.Distribution("A", _T, dividends.Parts(q, split, prev, close, c))
        for q, c in children
    ]
    value = sum(q * c for q, c in children)
    r = (split * close + value) / prev - 1
    grid = _with(rows, events=[_cash(cash)] if cash else ())
    got = _return_across_t(grid, prev / split, close)
    assert got == pytest.approx((1 + r) / (1 - cash) - 1, abs=1e-12)


def test_a_large_known_distribution_is_confirmed_and_never_splits():
    grid = _with([_spin(0.22)])
    assert grid.div_unconfirmed_yield[1, 0] == 0
    assert grid.div_yield[1, 0] == pytest.approx(0.5 * 44.0 / (80.0 + 0.5 * 44.0))


def test_an_unknown_distribution_breaks_the_series_at_its_date():
    grid = _with([_spin(None)], events=[_cash(0.01)])
    raw = daily_panel(np.full((3, 1), 10.0), opens=np.full((3, 1), 10.0))
    out = dividends.total_return(raw, dataclasses.replace(grid, symbols=raw.symbols), SUSPECT)
    assert out.symbols == ("s0", "s0~1")


@pytest.mark.parametrize(
    ("value_yield", "event", "kept"),
    [
        (0.02, 0.019, False),  # within 0.2 y: the same distribution, under suspect_yield too
        (0.02, 0.024, False),
        (0.02, 0.005, True),  # a cash dividend on the same day stays
        (0.02, 0.15, False),  # above suspect_yield: the distribution, however far off
    ],
)
def test_a_dividend_source_event_that_is_the_distribution_is_counted_once(value_yield, event, kept):
    alone = _with([_spin(value_yield)]).div_yield[1, 0]
    yahoo = _with([_spin(value_yield)], events=[_cash(event)])
    massive = _with(
        [_spin(value_yield)],
        massive=[dividends.MassiveYieldEvent("A", _T, event, None)],
        covered={},
    )
    total = 1 - (1 - event) * (1 - alone) if kept else alone
    for grid in (yahoo, massive):
        assert grid.div_yield[1, 0] == pytest.approx(total, abs=1e-12)
    assert yahoo.div_unconfirmed_yield[1, 0] == 0


def test_a_late_declared_copy_of_the_distribution_does_not_uncover_the_day():
    late = dividends.MassiveYieldEvent("A", _T, 0.22, date(2024, 2, 1))
    grid = _with([_spin(0.22)], massive=[late], covered={})
    assert grid.div_covered[1, 0] and grid.div_unconfirmed_yield[1, 0] == 0


def test_one_unknown_distribution_on_a_day_breaks_it():
    assert _with([_spin(0.1), _spin(None)]).div_unconfirmed_yield[1, 0] == np.inf


def test_distributions_that_disagree_on_the_parent_are_refused():
    with pytest.raises(ValueError, match="parent"):
        _with([_spin(0.1), _spin(0.05, close=81.0)])


def test_distributions_without_a_suspect_yield_are_refused():
    with pytest.raises(ValueError, match="suspect_yield"):
        _with([_spin(0.1)], suspect=None)


def _intraday_panel(prices):
    """A two-bar panel of the three days, open = close = prices."""
    return panel_mod.Panel(
        timestamps=np.array(
            [f"{d}T{h}" for d in _DAYS.astype(str) for h in ("14:30", "15:30")],
            dtype="datetime64[ns]",
        ),
        symbols=("s0",), open=prices, close=prices, volume=np.ones_like(prices),
        valid=np.ones(len(prices), dtype=bool), tf="1h", bars_per_session=2,
        manifest={},
    )  # fmt: skip


def test_on_intraday_bars_a_known_distribution_breaks_so_no_bar_reads_that_days_close():
    def first_bars(close, child):
        prices = np.array([[100.0], [101.0], [67.0], [close], [close], [close]])  # 2 bars a day
        raw = _intraday_panel(prices)
        rows = [dividends.Distribution("s0", _T, dividends.Parts(0.5, 1.0, 101.0, close, child))]
        grid = dividends.dividend_grid(
            _DAYS, ("s0",), {"s0": (date(2024, 1, 2), date(2024, 1, 4))}, [], RULE,
            distributions=rows, suspect_yield=SUSPECT, intraday=True,
        )  # fmt: skip
        out = dividends.total_return(raw, grid, SUSPECT)
        assert out.symbols == ("s0", "s0~1")
        return out.open[:3]  # up to the signal bar: the first bar of T

    np.testing.assert_array_equal(first_bars(67.0, 66.0), first_bars(74.0, 40.0))


@pytest.mark.parametrize(("yahoo", "ibkr"), [(0.01, 0.33), (0.33, 0.01)])
def test_the_repeat_rule_judges_each_source_before_the_two_are_resolved(yahoo, ibkr):
    # one source carries the distribution, the other a real 1% cash dividend
    grid = _with([_spin(0.33)], events=[("A", _T, yahoo, ibkr, 100.0)])
    alone = _with([_spin(0.33)]).div_yield[1, 0]
    assert grid.div_yield[1, 0] == pytest.approx(1 - 0.99 * (1 - alone), abs=1e-12)
    assert grid.div_unconfirmed_yield[1, 0] == pytest.approx(0.01)
