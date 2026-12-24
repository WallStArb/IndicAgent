"""Builders behind the item-8 add-list columns (todo 584 D2): market residual, return
distribution, dividend yield. Daily grain; every statistic is NaN until its window fills."""

from __future__ import annotations

import dataclasses
import math
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

from src.intelligence.features.kernels.distribution import build_distribution_series
from src.intelligence.features.kernels.dividend import (
    CoverageSource,
    build_dividend_yield_series,
    event_yields,
    reconciled_amounts,
    split_adjusted_amounts,
)
from src.intelligence.features.kernels.residual import build_market_residual_series
from src.intelligence.research.dividends import DisputeRule, resolve_event
from tests.unit.intelligence import kernel_parity_reference as ref
from tests.unit.intelligence.macro_basket_fixture import SEEDED_BASKET

CONFIG = dataclasses.replace(
    ref.build_config(ref.load_manifest()["synthetic_config"]),
    factor_beta_window=10,
    market_residual_z_window=8,
    idiosyncratic_volatility_window=5,
    market_residual_lag1_acf_window=8,
    residual_beta_stability_window=4,
    max_daily_return_window=5,
    max_drawdown_window=10,
    downside_deviation_window=10,
    size_proxy_window=5,
    dividend_yield_window=5,
)
START = datetime(2024, 1, 2, tzinfo=UTC)


def _bars(closes, skip=()):
    return [
        {"ts": START + timedelta(days=i), "close": float(c), "high": c, "low": c, "volume": 1e6}
        for i, c in enumerate(closes)
        if i not in skip
    ]


def _walk(n, seed):
    return 100.0 * np.cumprod(1.0 + np.random.default_rng(seed).normal(0, 0.01, n))


def test_residual_is_nan_until_the_windows_fill():
    records = build_market_residual_series(
        _bars(_walk(60, 1)), _bars(_walk(60, 2)), "ABC", CONFIG, SEEDED_BASKET.equity
    )
    dates = sorted(records)

    def first_finite(field):
        return next(d for d in dates if not math.isnan(getattr(records[d], field)))

    # the residual needs a full beta window of returns; every statistic over it needs its own
    assert first_finite("market_residual_return") >= dates[CONFIG.factor_beta_window - 1]
    assert first_finite("market_residual_z") > first_finite("market_residual_return")
    assert first_finite("residual_beta_stability") > first_finite("market_residual_return")


def test_residual_of_spy_is_all_nan():
    spy = _bars(_walk(60, 2))
    records = build_market_residual_series(spy, spy, "SPY", CONFIG, SEEDED_BASKET.equity)
    assert all(math.isnan(v) for r in records.values() for v in r)


def test_residual_ignores_a_date_the_name_has_no_bar_on():
    """A missing bar must not become a stale close and a fabricated 0.0 return."""
    name, spy = _walk(60, 1), _walk(60, 2)
    records = build_market_residual_series(
        _bars(name, skip={30}), _bars(spy), "ABC", CONFIG, SEEDED_BASKET.equity
    )
    assert (START + timedelta(days=30)).date() not in records


def test_distribution_ranges():
    records = build_distribution_series(_bars(_walk(80, 3)), CONFIG)
    finite = [r for r in records.values() if not math.isnan(r.max_drawdown)]
    assert finite
    assert all(0.0 <= r.max_drawdown <= 1.0 for r in finite)
    downside = [
        r.downside_deviation for r in records.values() if not math.isnan(r.downside_deviation)
    ]
    assert downside and all(v >= 0.0 for v in downside)


def test_reconciled_amounts_unknown_outside_coverage_and_none_without_coverage():
    dates = [(START + timedelta(days=i)).date() for i in range(10)]
    out = reconciled_amounts(dates, [CoverageSource((dates[3], dates[8]), {dates[5]: 0.5})])
    assert math.isnan(out[dates[2]]) and math.isnan(out[dates[9]])
    assert out[dates[4]] == 0.0 and out[dates[5]] == 0.5
    assert all(math.isnan(v) for v in reconciled_amounts(dates, []).values())


def test_reconciled_amounts_moves_an_ex_date_without_a_bar_to_the_next_bar():
    dates = [date(2024, 1, 2), date(2024, 1, 3), date(2024, 1, 5)]  # Jan 4 has no bar
    source = CoverageSource((dates[0], dates[-1]), {date(2024, 1, 4): 0.4})
    out = reconciled_amounts(dates, [source])
    assert out[date(2024, 1, 5)] == 0.4 and out[date(2024, 1, 3)] == 0.0
    # an ex-date before the first bar or after the last one is not on the bars: ignored
    edges = CoverageSource((dates[0], dates[-1]), {date(2024, 1, 1): 9.0, date(2024, 1, 8): 9.0})
    assert reconciled_amounts(dates, [edges]) == {d: 0.0 for d in dates}


def test_todo_684_a_name_only_massive_covers_is_known_with_massive_amounts():
    """Unit c6364f4d of run dcb7caa4: no Yahoo coverage, so the stored yield was all NaN while
    the research snapshot counted the Massive span as covered."""
    dates = [(START + timedelta(days=i)).date() for i in range(6)]
    massive = CoverageSource((dates[0], dates[-1]), {dates[2]: 0.3})
    out = reconciled_amounts(dates, [massive])
    assert out == {d: (0.3 if d == dates[2] else 0.0) for d in dates}


def test_todo_684_yahoo_comes_first_and_massive_takes_only_what_yahoo_leaves():
    dates = [(START + timedelta(days=i)).date() for i in range(8)]
    yahoo = CoverageSource((dates[3], dates[7]), {dates[4]: 0.5})
    # Massive also reports the date Yahoo covers (never applied there) and one of its own
    massive = CoverageSource((dates[0], dates[7]), {dates[1]: 0.2, dates[4]: 0.9})
    out = reconciled_amounts(dates, [yahoo, massive])
    assert out[dates[1]] == 0.2 and out[dates[4]] == 0.5 and out[dates[0]] == 0.0


def test_todo_684_a_gap_and_a_late_declaration_are_unknown_never_zero():
    dates = [(START + timedelta(days=i)).date() for i in range(8)]
    massive = CoverageSource(
        (dates[0], dates[7]),
        {dates[1]: 0.2, dates[6]: 0.4},
        gaps=((dates[3], dates[4]),),
        unknowable=frozenset({dates[6]}),  # declared after its ex-date
    )
    out = reconciled_amounts(dates, [massive])
    assert math.isnan(out[dates[3]]) and math.isnan(out[dates[4]])  # the gap
    assert math.isnan(out[dates[6]])  # not knowable at its date
    assert out[dates[1]] == 0.2 and out[dates[5]] == 0.0


def test_todo_684_the_stored_yield_reads_the_snapshots_coverage_order():
    from services.backfill_feature_factory import DIVIDEND_COVERAGE_ORDER
    from src.intelligence.research.dividends import COVERAGE_SOURCES

    assert DIVIDEND_COVERAGE_ORDER == COVERAGE_SOURCES


def test_dividend_yield_is_nan_while_the_window_holds_an_unknown_date():
    bars = _bars([100.0] * 12)
    dates = [b["ts"].date() for b in bars]
    amounts = reconciled_amounts(dates, [CoverageSource((dates[4], dates[-1]), {dates[6]: 1.0})])
    series = build_dividend_yield_series(bars, amounts, CONFIG)
    assert math.isnan(series[dates[7]])  # window still holds the uncovered dates
    assert series[dates[9]] == 0.01  # window fully covered, one 1.0 event over close 100


def test_todo_684_a_late_massive_event_on_a_date_yahoo_owns_changes_nothing():
    dates = [(START + timedelta(days=i)).date() for i in range(5)]
    yahoo = CoverageSource((dates[0], dates[4]), {})
    massive = CoverageSource(
        (dates[0], dates[4]), {dates[2]: 0.7}, unknowable=frozenset({dates[2]})
    )
    assert reconciled_amounts(dates, [yahoo, massive]) == {d: 0.0 for d in dates}


class _Cursor:
    """Answers build_daily_records' four reads by their SQL, and records the parameters."""

    def __init__(self, answers):
        self.answers, self.calls, self._rows = answers, [], []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params):
        self.calls.append(params)
        key = next(k for k in self.answers if k in sql)
        self._rows = self.answers[key]

    def fetchall(self):
        return self._rows


def test_todo_684_build_daily_records_reads_both_sources_in_order(monkeypatch):
    from services import backfill_feature_factory as ff

    bars = _bars([100.0] * 12)
    dates = [b["ts"].date() for b in bars]
    cursor = _Cursor(
        {
            "FROM dividend_event_coverage_gap": [("massive", dates[8], dates[8])],
            "FROM dividend_event_coverage ": [("massive", dates[0], dates[-1])],
            "'ibkr_adjusted_last_ratio'": [],
            "SELECT ex_date, amount, declared_on": [
                (dates[2], 1.0, False, 0.01),
                (dates[5], 2.0, None, 0.02),
            ],
            "FROM dividend_events_reconciled": [],
            "FROM corporate_action_current": [],
        }
    )
    conn = type("C", (), {"cursor": lambda self: cursor})()
    seen = {}
    monkeypatch.setattr(ff, "build_market_residual_series", lambda *a: None)
    monkeypatch.setattr(ff, "build_distribution_series", lambda *a: None)

    def spy(symbol_bars, amounts, config):
        seen["amounts"] = amounts
        return {}

    monkeypatch.setattr(ff, "build_dividend_yield_series", spy)
    ff.build_daily_records(conn, "ACC", bars, bars, CONFIG, SEEDED_BASKET.equity)
    amounts = seen["amounts"]
    assert amounts[dates[2]] == 1.0 and amounts[dates[5]] == 2.0  # a NULL declared_on is knowable
    assert math.isnan(amounts[dates[8]]) and amounts[dates[0]] == 0.0  # the gap is unknown
    assert cursor.calls[0] == ("ACC", list(ff.DIVIDEND_COVERAGE_ORDER))


def test_split_adjusted_amounts_divides_by_the_splits_on_or_after_the_ex_date():
    forward, reverse = date(2024, 3, 29), date(2024, 9, 30)
    splits = [(reverse, 0.25), (forward, 2.0)]
    declared = {
        date(2024, 1, 2): 1.0,  # both splits later: 2 * 0.25
        forward: 1.0,  # the last old-scale day is rescaled with its close
        date(2024, 6, 3): 1.0,  # only the reverse split later: the amount goes up
        date(2024, 12, 2): 1.0,
    }
    assert list(split_adjusted_amounts(declared, splits).values()) == [2.0, 2.0, 4.0, 1.0]
    assert split_adjusted_amounts(declared, [(forward, 2.0)])[date(2024, 1, 2)] == 0.5
    with pytest.raises(ValueError, match="split factor"):
        split_adjusted_amounts(declared, [(forward, float("nan"))])


def test_daily_records_rescale_massive_amounts_only_by_market_splits(monkeypatch):
    import services.backfill_feature_factory as ff

    bars = _bars([10.0] * 12)
    dates = [b["ts"].date() for b in bars]
    cursor = _Cursor(
        {
            "dividend_event_coverage_gap": [],
            "FROM dividend_event_coverage ": [
                ("yahoo", dates[0], dates[3]),
                ("massive", dates[0], dates[-1]),
            ],
            "'ibkr_adjusted_last_ratio'": [
                (dates[1], 0.5, datetime(2024, 1, 1, tzinfo=UTC)),  # captured before the split
                (dates[2], 0.5, datetime(2025, 1, 1, tzinfo=UTC)),  # captured after it
                (dates[3], 0.5, datetime(2024, 1, 1, tzinfo=UTC)),  # IBKR fallback, before
            ],
            "SELECT ex_date, amount, declared_on": [
                (dates[5], 1.0, False, 0.01),
                (dates[9], 1.0, False, 0.01),
            ],
            "FROM dividend_events_reconciled": [],
            "FROM corporate_action_current": [
                (dates[7], 2.0, "operator", False),
                (dates[10], 10.0, "calendar_audit", True),  # a route correction, not a split
            ],
        }
    )
    conn = type("C", (), {"cursor": lambda self: cursor})()
    seen = {}
    monkeypatch.setattr(ff, "build_market_residual_series", lambda *a: None)
    monkeypatch.setattr(ff, "build_distribution_series", lambda *a: None)
    monkeypatch.setattr(
        ff, "build_dividend_yield_series", lambda b, amounts, c: seen.update(amounts) or {}
    )
    ff.build_daily_records(conn, "ACC", bars, bars, CONFIG, SEEDED_BASKET.equity)
    assert seen[dates[1]] == 0.25  # the capture did not carry the split
    assert seen[dates[2]] == 0.5 and seen[dates[3]] == 0.25
    assert seen[dates[5]] == 0.5 and seen[dates[9]] == 1.0


def test_a_suspect_date_is_unknown_as_the_panel_judges_it():
    """research.dividends.total_return splits a name above suspect_yield on an unconfirmed yield,
    or when a session's yields reach 1; the stored yield must hold no such date."""
    dates = [date(2024, 1, d) for d in range(2, 9)]
    span = (dates[0], dates[-1])

    def amounts(yields, suspect_yield=0.10, unknowable=()):
        source = CoverageSource(
            span, {d: 1.0 for d in yields}, unknowable=frozenset(unknowable), yields=yields
        )
        return reconciled_amounts(dates, [source], suspect_yield)

    at = dates[2]
    assert amounts({at: (0.11, 0.11)})[at] != amounts({at: (0.11, 0.11)})[at]  # NaN
    assert amounts({at: (0.10, 0.10)})[at] == 1.0  # the threshold itself passes
    assert amounts({at: (0.50, 0.0)})[at] == 1.0  # confirmed by two sources
    assert math.isnan(amounts({at: (1.0, 0.0)})[at])  # no finite price factor
    assert amounts({at: (0.50, 0.50)}, suspect_yield=None)[at] == 1.0
    assert amounts({at: (0.11, 0.11)})[dates[3]] == 0.0  # only its own date


def test_event_yields_is_the_research_resolution_rule():
    rule = DisputeRule(rel_tolerance=0.10, noise_margin=1.25)
    cases = [
        (0.01, None, None),
        (None, 0.02, 50.0),
        (0.01, 0.0105, 50.0),  # within the relative tolerance
        (0.0001, 0.0004, 50.0),  # within IBKR's rounding bound
        (0.63, 0.24, 30.0),  # disputed
    ]
    for case in cases:
        assert event_yields(*case, rule.rel_tolerance, rule.noise_margin) == resolve_event(
            *case, rule
        )
