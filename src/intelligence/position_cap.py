"""The per-name position limit and the net-expectation series a promotion read needs (ledger
2026-12-26b condition 2). Disclosure beside the book test: no statistic, power study or
certificate reads it.

A position is at most `max_position_adv_fraction` of the name's median daily dollar volume, in a
book of `book_gross_usd` gross. The excess is dropped, not redistributed, and gross return,
turnover and cost all come from the clipped positions. A row's book is a tranche of the gross,
so a name's clipped weight bounds what it holds across overlapping tranches too.

Cost is the 2026-12-19a quoted half-spread of the name's dollar-volume bucket in the execution
window, on each side of the tranche's round trip (the turnover convention of
`evidence.turnover_per_session`). Sell fees, impact and borrow are not charged. The gross return
is the book test's residual forward return.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from src.intelligence.trading_cost import BPS, SpreadCalibrationSpec

CALIBRATION_PATH = (
    Path(__file__).resolve().parents[2] / "docs/research/trading-cost-calibration-2026-12-19.json"
)
WINDOWS = ("open", "close")
QUANTILES = (0.5, 0.75)  # the calibration's across-name median and upper quartile, both reported


@dataclasses.dataclass(frozen=True)
class NetCapConfig:
    """APR alpha.validation.book_gross_usd, .max_position_adv_fraction, .execution_window."""

    book_gross_usd: float
    max_position_adv_fraction: float
    execution_window: str

    def __post_init__(self) -> None:
        if not (math.isfinite(self.book_gross_usd) and self.book_gross_usd > 0):
            raise ValueError(f"book_gross_usd must be positive, got {self.book_gross_usd}")
        if not 0 < self.max_position_adv_fraction <= 1:
            raise ValueError(
                f"max_position_adv_fraction must be in (0, 1], got {self.max_position_adv_fraction}"
            )
        if self.execution_window not in WINDOWS:
            raise ValueError(f"execution_window must be one of {WINDOWS}")


def load_calibration(path: Path = CALIBRATION_PATH) -> tuple[SpreadCalibrationSpec, str]:
    """(the calibration, the file's sha256)."""
    raw = path.read_bytes()
    return SpreadCalibrationSpec.from_dict(json.loads(raw)), hashlib.sha256(raw).hexdigest()


def clipped(weights: np.ndarray, dollar_volume: np.ndarray, config: NetCapConfig) -> np.ndarray:
    """`weights` with each |w| at most the name's limit, signs kept. A position in a name with no
    dollar volume has no limit to judge it by and is refused."""
    held = weights != 0
    known = np.isfinite(dollar_volume) & (dollar_volume > 0)
    if (held & ~known).any():
        raise ValueError(
            f"{int((held & ~known).sum())} positions are in names without a dollar volume"
        )
    limit = config.max_position_adv_fraction * np.where(known, dollar_volume, 0.0)
    limit = limit / config.book_gross_usd
    return np.clip(weights, -limit, limit)


def _half_spread(
    dollar_volume: np.ndarray, calibration: SpreadCalibrationSpec, window: str, quantile: float
) -> np.ndarray:
    """One side's cost as a fraction of traded notional, by bucket; 0 where no volume is known."""
    edges = np.asarray(calibration.bucket_edges_usd)
    level = np.array(
        [
            calibration.half_spread_bp(float(usd), window, quantile)
            for usd in (edges[0] / 2, *edges)  # one value per bucket: its lower edge is inclusive
        ]
    )
    bucket = np.searchsorted(edges, np.nan_to_num(dollar_volume), side="right")
    return level[bucket] / BPS


def net_capped_block(
    weights: np.ndarray,
    has_position: np.ndarray,
    fwd: np.ndarray,
    dollar_volume: np.ndarray,
    trade: np.ndarray,
    *,
    bars_per_session: int,
    config: NetCapConfig,
    calibration: SpreadCalibrationSpec,
    calibration_sha256: str | None = None,
) -> dict:
    """The record's block. `weights` and `fwd` are [n_rows, m], `dollar_volume` [n_sessions, m];
    means are per scored session. A held name with no forward return earns nothing and still
    pays; its share of the positions is reported."""
    scored_rows = has_position & trade
    w = np.where(scored_rows[:, None], weights, 0.0)
    per_row_volume = np.repeat(dollar_volume, bars_per_session, axis=0).astype(float)
    held = clipped(w, per_row_volume, config)
    scored = trade.reshape(-1, bars_per_session).any(axis=1)

    def per_session(values: np.ndarray) -> float:
        rows = values.sum(axis=1).reshape(-1, bars_per_session).sum(axis=1)
        return float(rows[scored].mean()) if scored.any() else float("nan")

    returns = np.where(np.isfinite(fwd), np.expm1(np.nan_to_num(fwd)), 0.0)
    gross = held * returns
    size = np.abs(held)
    wanted = float(np.abs(w).sum())
    per_quantile: dict[str, dict[str, float]] = {}
    out: dict[str, Any] = {
        "calibration_sha256": calibration_sha256,
        "book_gross_usd": config.book_gross_usd,
        "max_position_adv_fraction": config.max_position_adv_fraction,
        "execution_window": config.execution_window,
        "band_assumed": calibration.windows[config.execution_window].band_assumed,
        "gross_basis": "residual forward return",
        "fees_charged": False,
        "mean_gross_per_session": per_session(gross),
        "turnover_per_session": per_session(2.0 * size),
        "clipped_weight_share": float((np.abs(w) - size).sum()) / wanted if wanted else 0.0,
        "weight_without_return_share": (
            float(size[~np.isfinite(fwd)].sum() / size.sum()) if size.any() else 0.0
        ),
        "quantiles": per_quantile,
    }
    for quantile in QUANTILES:
        cost = (
            2.0
            * size
            * _half_spread(per_row_volume, calibration, config.execution_window, quantile)
        )
        per_quantile[str(quantile)] = {
            "mean_cost_per_session": per_session(cost),
            "mean_net_per_session": per_session(gross - cost),
        }
    return out


@dataclasses.dataclass(frozen=True)
class NetExpectationSpec:
    """What a run is handed: `net_capped_block` under one config and calibration. The research
    runner takes it injected and imports nothing here, so an edit to the cost model moves no
    power, battery or snapshot code key."""

    config: NetCapConfig
    calibration: SpreadCalibrationSpec
    calibration_sha256: str

    def __call__(
        self,
        weights: np.ndarray,
        has_position: np.ndarray,
        fwd: np.ndarray,
        dollar_volume: np.ndarray,
        trade: np.ndarray,
        *,
        bars_per_session: int,
    ) -> dict:
        return net_capped_block(
            weights,
            has_position,
            fwd,
            dollar_volume,
            trade,
            bars_per_session=bars_per_session,
            config=self.config,
            calibration=self.calibration,
            calibration_sha256=self.calibration_sha256,
        )


def net_expectation(config: NetCapConfig) -> NetExpectationSpec:
    """With the committed calibration, read now so a bad file refuses before the ledger."""
    return NetExpectationSpec(config, *load_calibration())
