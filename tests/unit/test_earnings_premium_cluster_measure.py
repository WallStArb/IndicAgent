"""The control-only measurement of date means: pure parts on synthetic arrays, no database."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from scripts.research.earnings_premium_cluster_measure import (
    announcement_rows,
    autocorrelations,
    effective_count,
    measure,
    placebo_means,
    random_means,
    verdict,
)
from src.intelligence.earnings_event import EarningsEvent


def _event(ticker: str, day: date, accession: str) -> EarningsEvent:
    return EarningsEvent(cik="1", ticker=ticker, accession_number=accession, filing_date=day)


def test_announcement_rows_join_and_drop_counts() -> None:
    sessions = np.array(["2020-01-02", "2020-01-03", "2020-01-06"], dtype="datetime64[D]")
    spans = {"AAA": [("AAA", date(2000, 1, 1), None)], "ZZZ": [("ZZZ", date(2000, 1, 1), None)]}
    events = [
        _event("AAA", date(2020, 1, 3), "1"),
        _event("AAA", date(2020, 1, 4), "2"),  # a Saturday: not a session
        _event("NOPE", date(2020, 1, 3), "3"),  # no span
        _event("ZZZ", date(2020, 1, 3), "4"),  # a symbol outside the panel
        _event("AAA", date(2019, 1, 3), "5"),  # outside the scored years
    ]
    rows, dropped = announcement_rows(events, spans, sessions, {"AAA": 0}, years=(2020,))
    assert rows == {1: [0]}
    assert dropped == {"unresolved_ticker": 1, "not_a_session": 1, "not_in_panel": 1}


def test_placebo_and_random_means() -> None:
    fwd = np.arange(20, dtype=float).reshape(10, 2)
    fwd[5, 1] = np.nan
    by_row = {1: [0, 1], 4: [1]}
    placebo = placebo_means(fwd, by_row, shift=3)
    assert placebo[1] == pytest.approx(fwd[4].mean())
    assert placebo[4] == pytest.approx(fwd[7, 1])
    assert np.isnan(placebo[0])
    draws = random_means(fwd, by_row, draws=4, seed=1)
    assert draws.shape == (4, 10)
    assert np.isfinite(draws[:, 1]).all() and np.isnan(draws[:, 0]).all()
    # the same seed gives the same draws
    assert np.array_equal(draws, random_means(fwd, by_row, draws=4, seed=1), equal_nan=True)
    # row 4 has one announcing name: each draw is one finite name's value
    assert set(draws[:, 4]) <= set(fwd[4])


def test_autocorrelation_pairs_only_present_neighbours() -> None:
    series = np.array([1.0, 2.0, np.nan, 4.0, 5.0, 6.0, 7.0])
    acf = autocorrelations(series, max_lag=2)
    assert acf[0] == pytest.approx(1.0)  # (1,2), (4,5), (5,6), (6,7) rise together
    assert len(acf) == 2


def test_effective_count_shrinks_with_persistence_and_is_not_raised() -> None:
    assert effective_count(1000, [0.0] * 20) == 1000
    assert effective_count(1000, [-0.3] + [0.0] * 19) == 1000
    assert effective_count(1000, [0.5] * 20) < 400
    assert effective_count(10, [0.99] * 20) == 3


def test_measure_on_independent_and_persistent_series() -> None:
    rng = np.random.default_rng(7)
    iid = rng.normal(0.0, 0.01, size=2000)
    slow = np.cumsum(rng.normal(0.0, 0.001, size=2000)) + rng.normal(0.0, 0.002, size=2000)
    a, b = measure(iid, 1899), measure(slow, 1899)
    assert a["effective_count"] > 1500
    assert b["effective_count"] < a["effective_count"]
    assert 90 < a["date_mean_sd_bp"] < 110
    assert a["detectable_bp_at_80_percent"] < 25


def test_verdict_applies_the_declared_rule() -> None:
    low = {"detectable_bp_at_80_percent": 40.0}
    high = {"detectable_bp_at_80_percent": 55.0}
    assert verdict(low, low)["register_at_date_clusters"] is True
    assert verdict(low, high)["register_at_date_clusters"] is False
    assert verdict(low, high)["worst_detectable_bp"] == 55.0
