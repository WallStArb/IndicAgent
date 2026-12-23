"""First-cut trading cost model (todo 437)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from src.core.code_identity import import_closure
from src.intelligence.trading_cost import (
    FeeSpec,
    SpreadCalibrationSpec,
    abdi_ranaldo,
    net_simple_returns,
    roll,
    trade_cost,
)

ROOT = Path(__file__).resolve().parents[3]
CALIBRATION = SpreadCalibrationSpec.from_dict(
    json.loads((ROOT / "docs/research/trading-cost-calibration-2026-12-19.json").read_text())
)
# Arbitrary test rates, not the statutory ones.
FEES = FeeSpec(sec_per_dollar=2e-5, finra_per_share=1e-4, finra_cap_per_trade=5.0)


def test_calibration_medians_are_the_ledger_2026_12_19a_medians():
    ledger = [16.3, 13.7, 13.2, 11.0, 10.4, 8.9, 8.7, 6.4, 3.3]
    medians = [b[0.5] for b in CALIBRATION.windows["all_day"].buckets]
    assert medians == pytest.approx(ledger, abs=0.06)


def test_bucket_edges_are_lower_inclusive_and_bad_volume_raises():
    assert CALIBRATION.bucket(2.4e6) == 0
    assert CALIBRATION.bucket(2.5e6) == 1
    assert CALIBRATION.bucket(1e9) == 8
    for bad in (0.0, -1.0, float("nan")):
        with pytest.raises(ValueError):
            CALIBRATION.bucket(bad)


def test_quantile_interpolates_and_never_extrapolates():
    low, mid, high = (CALIBRATION.half_spread_bp(1e7, "all_day", q) for q in (0.25, 0.5, 0.75))
    assert low < mid < high
    assert CALIBRATION.half_spread_bp(1e7, "all_day", 0.625) == pytest.approx((mid + high) / 2)
    with pytest.raises(ValueError):
        CALIBRATION.half_spread_bp(1e7, "all_day", 0.9)


def test_fees_apply_to_sells_only_and_the_finra_cap_binds():
    kwargs = dict(
        dollar_volume=3e7,
        window="open",
        quantile=0.5,
        calibration=CALIBRATION,
        fees=FEES,
    )
    buy = trade_cost(side="buy", notional=1e4, price=50.0, **kwargs)
    sell = trade_cost(side="sell", notional=1e4, price=50.0, **kwargs)
    assert buy.fee_bp == 0.0 and buy.band_assumed
    assert sell.fee_bp == pytest.approx((2e-5 + 0.02 / 1e4) * 1e4)
    assert sell.total_bp == pytest.approx(buy.total_bp + sell.fee_bp)
    assert FEES.sell_fee_bp(1e7, 1.0) == pytest.approx((2e-5 + 5.0 / 1e7) * 1e4)


def test_net_returns_convert_log_to_simple_per_name():
    logs = np.array([[0.5, -0.5]])
    weights = np.array([[0.5, 0.5]])
    trades = np.array([[0.5, 0.0]])
    cost = np.array([[10.0, np.nan]])
    expected = 0.5 * np.expm1(0.5) + 0.5 * np.expm1(-0.5) - 0.5 * 10.0 / 1e4
    assert net_simple_returns(logs, weights, trades, cost)[0] == pytest.approx(expected)
    assert expected > 0.1  # the weighted log return alone is zero
    with pytest.raises(ValueError, match="no return"):
        net_simple_returns(np.array([[np.nan, 0.0]]), weights, trades, cost)
    with pytest.raises(ValueError, match="no cost"):
        net_simple_returns(logs, weights, weights, cost)


def _bounce(half: float, rng: np.random.Generator, bars: int, ticks: int):
    efficient = np.cumsum(rng.normal(0, 0.0005, bars * ticks))
    price = np.exp(efficient + half * rng.choice([-1.0, 1.0], bars * ticks))
    return price.reshape(bars, ticks)


def test_estimators_recover_a_known_half_spread():
    price = _bounce(0.005, np.random.default_rng(1), 4000, 200)
    ar = abdi_ranaldo(price.max(axis=1), price.min(axis=1), price[:, -1])
    assert ar.half_spread_bp == pytest.approx(50, rel=0.25)
    assert roll(price.ravel()).half_spread_bp == pytest.approx(50, rel=0.05)


def test_negative_estimate_is_reported_not_clipped():
    # Closes alternate around a fixed mid: the two deviations in the AR product differ in sign.
    high = np.array([1.02, 1.10, 1.02, 1.10])
    low = np.array([0.98, 1.06, 0.98, 1.06])
    ar = abdi_ranaldo(high, low, np.array([1.04, 1.04, 1.04, 1.04]))
    assert ar.mean_square < 0 and ar.half_spread_bp is None
    trending = roll(np.exp(np.cumsum(np.repeat([0.01, -0.01], 50))))
    assert trending.mean_square < 0 and trending.half_spread_bp is None


def test_no_pinned_closure_reaches_the_module():
    pinned = ("src/intelligence/research", "src/intelligence/statistics", "src/intelligence/bars")
    roots = (*pinned, "src/core", "src/config", "services")
    entries = [
        ".".join(path.relative_to(ROOT).with_suffix("").parts).removesuffix(".__init__")
        for root in roots
        for path in (ROOT / root).rglob("*.py")
    ]
    closure = import_closure(entries, io_boundary=())
    assert "src.intelligence.research.snapshot" in closure
    assert "src.intelligence.trading_cost" not in closure
