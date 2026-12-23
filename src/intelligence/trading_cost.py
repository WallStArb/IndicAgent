"""First-cut trading cost model (todo 437): sell-side fee plus quoted half-spread.

Pure functions, no IO and no defaults for any number: the spread calibration, the fee rates,
the execution window and the quantile are all arguments. Commission is zero at the execution
broker. Impact, borrow and capacity are not modelled.

The half-spread is a measured quoted value by dollar-volume bucket. The two estimators below
(Abdi-Ranaldo on daily bars, Roll on trades) are diagnostics only. Abdi-Ranaldo does not track
quoted spreads across buckets and is never a fallback level.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

BPS = 1e4

# The public interface; promotion (the first caller of the cost functions) is not built yet.
__all__ = [
    "FeeSpec",
    "SpreadCalibrationSpec",
    "SpreadEstimateResult",
    "TradeCostResult",
    "abdi_ranaldo",
    "net_simple_returns",
    "roll",
    "trade_cost",
]


@dataclass(frozen=True)
class SpreadBandData:
    """Half-spread quantiles (bp, across names) per bucket for one execution window."""

    buckets: tuple[Mapping[float, float], ...]
    band_assumed: bool


@dataclass(frozen=True)
class SpreadCalibrationSpec:
    bucket_edges_usd: tuple[float, ...]
    windows: Mapping[str, SpreadBandData]

    def __post_init__(self) -> None:
        if list(self.bucket_edges_usd) != sorted(set(self.bucket_edges_usd)):
            raise ValueError("bucket edges must be strictly increasing")
        for name, window in self.windows.items():
            if len(window.buckets) != len(self.bucket_edges_usd) + 1:
                raise ValueError(f"{name}: one bucket more than edges is required")
            for quantiles in window.buckets:
                values = [quantiles[q] for q in sorted(quantiles)]
                if not values or values[0] < 0 or values != sorted(values):
                    raise ValueError(f"{name}: quantiles must be non-negative and increasing")

    @classmethod
    def from_dict(cls, data: Mapping) -> SpreadCalibrationSpec:
        return cls(
            tuple(data["bucket_edges_usd"]),
            {
                name: SpreadBandData(
                    tuple({float(q): v for q, v in b.items()} for b in w["buckets"]),
                    w["band_assumed"],
                )
                for name, w in data["windows"].items()
            },
        )

    def bucket(self, dollar_volume: float) -> int:
        """Lower edge inclusive. `dollar_volume` is the trailing median known before the trade."""
        if not (np.isfinite(dollar_volume) and dollar_volume > 0):
            raise ValueError(f"dollar volume must be positive and finite, got {dollar_volume}")
        return bisect_right(self.bucket_edges_usd, dollar_volume)

    def half_spread_bp(self, dollar_volume: float, window: str, quantile: float) -> float:
        """Interpolated between the measured quantiles; refuses to extrapolate past them."""
        quantiles = self.windows[window].buckets[self.bucket(dollar_volume)]
        levels = sorted(quantiles)
        if not levels[0] <= quantile <= levels[-1]:
            raise ValueError(f"quantile {quantile} is outside {levels[0]}..{levels[-1]}")
        return float(np.interp(quantile, levels, [quantiles[q] for q in levels]))


@dataclass(frozen=True)
class FeeSpec:
    """US sell-side regulatory fees in force on the trade date."""

    sec_per_dollar: float
    finra_per_share: float
    finra_cap_per_trade: float

    def sell_fee_bp(self, notional: float, price: float) -> float:
        if not (notional > 0 and price > 0):
            raise ValueError("notional and price must be positive")
        finra = min(self.finra_per_share * notional / price, self.finra_cap_per_trade)
        return (self.sec_per_dollar + finra / notional) * BPS


@dataclass(frozen=True)
class TradeCostResult:
    """One side of one trade, in bp of traded notional."""

    half_spread_bp: float
    fee_bp: float
    band_assumed: bool

    def __post_init__(self) -> None:
        if not 0 <= self.total_bp < np.inf:
            raise ValueError(f"cost must be finite and non-negative, got {self.total_bp} bp")

    @property
    def total_bp(self) -> float:
        return self.half_spread_bp + self.fee_bp


def trade_cost(
    *,
    dollar_volume: float,
    notional: float,
    price: float,
    side: str,
    window: str,
    quantile: float,
    calibration: SpreadCalibrationSpec,
    fees: FeeSpec,
) -> TradeCostResult:
    """Cost of crossing the touch in `window`, plus fees on a sell (a short sale is a sell)."""
    if side not in ("buy", "sell"):
        raise ValueError(f"side must be 'buy' or 'sell', got {side!r}")
    return TradeCostResult(
        half_spread_bp=calibration.half_spread_bp(dollar_volume, window, quantile),
        fee_bp=fees.sell_fee_bp(notional, price) if side == "sell" else 0.0,
        band_assumed=calibration.windows[window].band_assumed,
    )


def net_simple_returns(
    log_returns: np.ndarray,
    weights: np.ndarray,
    trades: np.ndarray,
    cost_bp: np.ndarray,
) -> np.ndarray:
    """Portfolio simple return per period, net of cost.

    All arrays are (periods, names). Log returns are converted per name before weighting.
    `trades` is the signed weight traded for the period and `cost_bp` its one-side cost.
    A held name without a return, or a traded name without a cost, raises.
    """
    if not (log_returns.shape == weights.shape == trades.shape == cost_bp.shape):
        raise ValueError("inputs must have the same shape")
    if not (np.isfinite(weights).all() and np.isfinite(trades).all()):
        raise ValueError("weights and trades must be finite")
    held, traded = weights != 0, trades != 0
    if not np.isfinite(log_returns[held]).all():
        raise ValueError("a held name has no return")
    if not np.isfinite(cost_bp[traded]).all():
        raise ValueError("a traded name has no cost")
    gross = np.where(held, weights * np.expm1(log_returns), 0.0)
    cost = np.where(traded, np.abs(trades) * cost_bp / BPS, 0.0)
    return (gross - cost).sum(axis=1)


@dataclass(frozen=True)
class SpreadEstimateResult:
    """`mean_square` is the signed estimate of the squared full spread (log units). When it
    is not positive the spread is not estimable and `half_spread_bp` is None, never zero."""

    mean_square: float
    observations: int

    @property
    def half_spread_bp(self) -> float | None:
        if not self.mean_square > 0:
            return None
        return float(np.sqrt(self.mean_square) / 2 * BPS)


def abdi_ranaldo(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> SpreadEstimateResult:
    """Abdi and Ranaldo (2017) on consecutive bars of one name."""
    mid = (np.log(high) + np.log(low)) / 2
    log_close = np.log(close)
    terms = 4 * (log_close[:-1] - mid[:-1]) * (log_close[:-1] - mid[1:])
    terms = terms[np.isfinite(terms)]
    return SpreadEstimateResult(float(terms.mean()) if terms.size else np.nan, int(terms.size))


def roll(price: np.ndarray) -> SpreadEstimateResult:
    """Roll (1984) on consecutive trade prices of one name: -4 x lag-one autocovariance."""
    change = np.diff(np.log(price))
    if change.size < 2:
        return SpreadEstimateResult(np.nan, int(change.size))
    centred = change - change.mean()
    return SpreadEstimateResult(float(-4 * np.mean(centred[1:] * centred[:-1])), int(change.size))
