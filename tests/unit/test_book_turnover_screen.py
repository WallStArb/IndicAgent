from scripts.research.book_turnover_screen import (
    annual_cost_pct,
    half_spread_bp,
    traded_per_session,
)


def test_overlapping_cohorts_trade_less() -> None:
    daily = traded_per_session(0.8, 1, rows=600, names=200, burn=100)
    held = traded_per_session(0.8, 5, rows=600, names=200, burn=100)
    assert held < 0.5 * daily


def test_cost_uses_the_buckets_above_the_floor() -> None:
    assert annual_cost_pct(1.0, 10.0) == 25.2
    assert half_spread_bp("close", "0.5") < half_spread_bp("open", "0.5")
    assert half_spread_bp("close", "0.5") < half_spread_bp("close", "0.75")
