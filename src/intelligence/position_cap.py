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

import numpy as np

from src.intelligence.trading_cost import BPS, SpreadCalibrationSpec

CALIBRATION_PATH = (
    Path(__file__).resolve().parents[2] / "docs/research/trading-cost-calibration-2026-12-19.json"
)
WINDOWS = ("open", "close")
QUANTILES = (0.5, 0.75)  # the calibration's across-name median and upper quartile, both reported
_BLOCK_ROWS = 256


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
    residual_fwd: np.ndarray,
    executable_fwd: np.ndarray,
    dollar_volume: np.ndarray,
    tested: np.ndarray,
    session_dates: np.ndarray,
    *,
    horizon_sessions: int,
    config: NetCapConfig,
    calibration: SpreadCalibrationSpec,
    calibration_sha256: str | None = None,
) -> dict:
    """The record's block. `weights` and both forward log returns are [n_rows, m];
    `dollar_volume` is [n_sessions, m]; `tested` marks the sessions the book test scores, and
    every mean and series is over those, a row without a position counting as zero.

    Two gross returns: on the residual target the statistic tests, and on the executable
    open-to-open total return the positions would earn (clipping one side leaves net exposure,
    which residuals hide). A held name with no return earns nothing and still pays. Figures are
    per unit of one tranche's gross per session: the book's return on `book_gross_usd` is that
    divided by `horizon_sessions`."""
    n, sessions = len(weights), len(tested)
    bps = n // sessions if sessions else 0
    if not (
        bps >= 1
        and n == sessions * bps
        and len(residual_fwd) == len(executable_fwd) == len(has_position) == n
        and len(dollar_volume) == len(session_dates) == sessions
    ):
        raise ValueError(f"rows and sessions disagree: {n} rows, {sessions} sessions")
    positioned = has_position & np.repeat(tested, bps)
    names = ("gross_residual", "gross_executable", "net_exposure", "size", "wanted")
    per_row = {name: np.zeros(n) for name in names}
    lost = {"gross_residual": 0.0, "gross_executable": 0.0}
    cost = {q: np.zeros(n) for q in QUANTILES}
    for lo in range(0, n, _BLOCK_ROWS):  # [rows, m] temporaries of one block at a time
        rows = slice(lo, min(lo + _BLOCK_ROWS, n))
        w = np.where(positioned[rows, None], weights[rows], 0.0)
        volume = np.asarray(dollar_volume[np.arange(rows.start, rows.stop) // bps], dtype=float)
        held = clipped(w, volume, config)
        size = np.abs(held)
        per_row["wanted"][rows] = np.abs(w).sum(axis=1)
        per_row["size"][rows] = size.sum(axis=1)
        per_row["net_exposure"][rows] = held.sum(axis=1)
        for name, fwd in (
            ("gross_residual", residual_fwd[rows]),
            ("gross_executable", executable_fwd[rows]),
        ):
            known = np.isfinite(fwd)
            returns = np.where(known, np.expm1(np.where(known, fwd, 0.0)), 0.0)
            per_row[name][rows] = (held * returns).sum(axis=1)
            lost[name] += float(size[~known].sum())
        for q in QUANTILES:
            half = _half_spread(volume, calibration, config.execution_window, q)
            cost[q][rows] = (2.0 * size * half).sum(axis=1)

    def by_session(values: np.ndarray) -> np.ndarray:
        return values.reshape(sessions, bps).sum(axis=1)

    positions = int(by_session(positioned).astype(bool).sum())
    per_row = {name: by_session(values) for name, values in per_row.items()}
    cost = {q: by_session(values) for q, values in cost.items()}

    def mean(values: np.ndarray) -> float | None:
        return float(values[tested].mean()) if tested.any() else None

    held_total, wanted = per_row["size"].sum(), per_row["wanted"].sum()
    gross_names = ("gross_residual", "gross_executable")
    return {
        "calibration_sha256": calibration_sha256,
        "book_gross_usd": config.book_gross_usd,
        "max_position_adv_fraction": config.max_position_adv_fraction,
        "execution_window": config.execution_window,
        "band_assumed": calibration.windows[config.execution_window].band_assumed,
        "fees_charged": False,
        "horizon_sessions": horizon_sessions,
        "unit": "per unit of one tranche's gross per session",
        "tested_sessions": int(tested.sum()),
        "positioned_sessions": positions,
        "clipped_weight_share": float((wanted - held_total) / wanted) if wanted else 0.0,
        "weight_without_return_share": {
            name: float(lost[name] / held_total) if held_total else 0.0 for name in gross_names
        },
        "mean_turnover_per_session": mean(2.0 * per_row["size"]),
        "mean_net_exposure": mean(per_row["net_exposure"]),
        "mean_gross_per_session": {name: mean(per_row[name]) for name in gross_names},
        "quantiles": {
            str(q): {
                "mean_cost_per_session": mean(cost[q]),
                "mean_net_per_session": {
                    name: mean(per_row[name] - cost[q]) for name in gross_names
                },
            }
            for q in QUANTILES
        },
        "series": {
            "sessions": [str(day) for day in session_dates[tested]],
            **{name: per_row[name][tested].tolist() for name in gross_names},
            "net_exposure": per_row["net_exposure"][tested].tolist(),
            "cost": {str(q): cost[q][tested].tolist() for q in QUANTILES},
        },
    }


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
        residual_fwd: np.ndarray,
        executable_fwd: np.ndarray,
        dollar_volume: np.ndarray,
        tested: np.ndarray,
        session_dates: np.ndarray,
        *,
        horizon_sessions: int,
    ) -> dict:
        return net_capped_block(
            weights,
            has_position,
            residual_fwd,
            executable_fwd,
            dollar_volume,
            tested,
            session_dates,
            horizon_sessions=horizon_sessions,
            config=self.config,
            calibration=self.calibration,
            calibration_sha256=self.calibration_sha256,
        )


def net_expectation(config: NetCapConfig) -> NetExpectationSpec:
    """With the committed calibration, read now so a bad file refuses before the ledger."""
    return NetExpectationSpec(config, *load_calibration())
