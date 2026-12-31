"""The per-name position limit and the net-expectation series a promotion read needs (ledger
2026-12-26b condition 2). Disclosure beside the book test: no statistic, power study or
certificate reads it.

A position is at most `max_position_adv_fraction` of the name's median daily dollar volume, in a
book of `book_gross_usd` gross. The excess is dropped, not redistributed, and gross return,
turnover and cost all come from the clipped positions. A row's book is a tranche of the gross,
so a name's clipped weight bounds what it holds across overlapping tranches too.

Cost is the quoted half-spread of the name's dollar-volume bucket in the execution window, measured
on common stock and ADR over three 2026 days (scripts/research/window_spread_table.py), on each side of the tranche's round trip (the turnover convention of
`evidence.turnover_per_session`). Sell fees and borrow are not charged; impact is, apart from the spread cost, on its own block. The gross return
is the book test's residual forward return.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from collections.abc import Mapping
from pathlib import Path

import numpy as np

from src.intelligence.research.portfolio import trailing_vol
from src.intelligence.research.spec import PositionLimitSpec
from src.intelligence.trading_cost import BPS, SpreadCalibrationSpec

CALIBRATION_PATH = (
    Path(__file__).resolve().parents[2] / "docs/research/window-half-spread-2026-12-31.json"
)
QUANTILES = (0.5, 0.75)  # the calibration's across-name median and upper quartile, both reported
# Registered with the 442 book (lead 2026-12-31), not tunable: the promotion read's two conditions.
IMPACT_COEFFICIENTS = (0.5, 1.0)  # the last one judges
IMPACT_VOL_WINDOW = 60  # sessions of close-to-close returns up to the signal date
IMPACT_VOL_MIN = 20
EXIT_SHOCK = 0.30
_BLOCK_ROWS = 256
_BLOCK_COLUMNS = 512


def load_calibration(path: Path = CALIBRATION_PATH) -> tuple[SpreadCalibrationSpec, str]:
    """(the calibration, the file's sha256)."""
    raw = path.read_bytes()
    return SpreadCalibrationSpec.from_dict(json.loads(raw)), hashlib.sha256(raw).hexdigest()


def clipped(
    weights: np.ndarray, dollar_volume: np.ndarray, config: PositionLimitSpec
) -> np.ndarray:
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


class _Impact:
    """Price impact per row, in the block's unit (one tranche's gross)."""

    def __init__(
        self,
        close: np.ndarray,
        dollar_volume: np.ndarray,
        config: PositionLimitSpec,
        horizon_sessions: int,
        bps: int,
    ) -> None:
        if bps != 1 or close.shape != dollar_volume.shape:
            raise ValueError("price impact needs one row a session and a daily close per name")
        price = np.log(np.asarray(close, dtype=float))
        returns = np.full(price.shape, np.nan)
        returns[1:] = price[1:] - price[:-1]
        sigma = np.full(price.shape, np.nan)
        for lo in range(0, price.shape[1], _BLOCK_COLUMNS):  # bounds the window sums' temporaries
            names = slice(lo, lo + _BLOCK_COLUMNS)
            sigma[:, names] = trailing_vol(
                returns[:, names], window_rows=IMPACT_VOL_WINDOW, min_finite=IMPACT_VOL_MIN
            )
        if not np.isfinite(sigma).any():
            raise ValueError("no name has a daily volatility to charge impact with")
        self._sigma = sigma
        self._volume = dollar_volume
        self._tranche_usd = config.book_gross_usd / horizon_sessions
        self.per_row = np.zeros(len(close))
        self._traded = self._no_sigma = self._no_volume = 0.0

    def add(self, rows: slice, trade: np.ndarray) -> None:
        """`trade` is [rows, m] of |change of position|, per unit of a tranche's gross."""
        sigma = self._sigma[rows]
        volume = np.asarray(self._volume[rows], dtype=float)
        has_sigma = np.isfinite(sigma)
        has_volume = np.isfinite(volume) & (volume > 0)
        # worst of the session, and of the panel for a session with none
        largest = np.where(has_sigma, sigma, -np.inf).max(axis=1, keepdims=True)
        largest = np.where(np.isfinite(largest), largest, np.nanmax(self._sigma))
        smallest = np.where(has_volume, volume, np.inf).min(axis=1, keepdims=True)
        if (~np.isfinite(smallest) & (trade > 0).any(axis=1, keepdims=True)).any():
            raise ValueError("a session trades with no dollar volume in any name")
        sigma = np.where(has_sigma, sigma, largest)
        volume = np.where(has_volume, volume, smallest)
        self.per_row[rows] = (trade * sigma * np.sqrt(trade * self._tranche_usd / volume)).sum(
            axis=1
        )
        self._traded += float(trade.sum())
        self._no_sigma += float(trade[~has_sigma].sum())
        self._no_volume += float(trade[~has_volume].sum())

    def stand_in_share(self) -> dict:
        total = self._traded or 1.0
        return {"volatility": self._no_sigma / total, "dollar_volume": self._no_volume / total}


class _Shocks:
    """The exit-shock lines, per row and side: gross on both returns, and the spread cost."""

    def __init__(self, exit_cases: Mapping[str, np.ndarray], n: int) -> None:
        stopped = exit_cases["stopped_trading"]
        both = stopped | exit_cases["halted_trades_again"]
        down, up = math.log(1.0 - EXIT_SHOCK), math.log(1.0 + EXIT_SHOCK)
        # line: (positions hit, log shift of a long, of a short); a fall gains a short
        self._lines = {
            "stopped": (stopped, down, down),
            "stopped_halted": (both, down, down),
            "against_own_side": (both, down, up),
        }
        self.positions = dict.fromkeys(self._lines, 0)
        keys = ("gross_residual", "gross_executable", *QUANTILES)
        self._rows = {
            line: {side: {k: np.zeros(n) for k in keys} for side in ("long", "short")}
            for line in self._lines
        }

    def add(
        self,
        rows: slice,
        held: np.ndarray,
        residual_fwd: np.ndarray,
        executable_fwd: np.ndarray,
        half_spreads: Mapping[float, np.ndarray],
    ) -> None:
        for line, (mask, long_shift, short_shift) in self._lines.items():
            hit = mask[rows] & (held != 0)
            self.positions[line] += int(hit.sum())
            shift = np.where(hit, np.where(held > 0, long_shift, short_shift), 0.0)
            returns = {
                name: np.where(np.isfinite(fwd), np.expm1(np.nan_to_num(fwd) + shift), 0.0)
                for name, fwd in (
                    ("gross_residual", residual_fwd),
                    ("gross_executable", executable_fwd),
                )
            }
            for side, part in (
                ("long", np.where(held > 0, held, 0.0)),
                ("short", np.where(held < 0, held, 0.0)),
            ):
                out = self._rows[line][side]
                for name, values in returns.items():
                    out[name][rows] = (part * values).sum(axis=1)
                for q, half in half_spreads.items():
                    out[q][rows] = (2.0 * np.abs(part) * half).sum(axis=1)

    def sides(self) -> dict:
        """line -> book, long, short -> per-row arrays; the book is the two sides together."""
        return {
            line: {
                "book": {k: v + sides["short"][k] for k, v in sides["long"].items()},
                **sides,
            }
            for line, sides in self._rows.items()
        }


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
    config: PositionLimitSpec,
    calibration: SpreadCalibrationSpec,
    calibration_sha256: str | None = None,
    close: np.ndarray | None = None,
    exit_cases: Mapping[str, np.ndarray] | None = None,
) -> dict:
    """The record's block. `weights` and both forward log returns are [n_rows, m];
    `dollar_volume` is [n_sessions, m]; `tested` marks the sessions the book test scores, and
    every mean and series is over those, a row without a position counting as zero.

    Two gross returns: on the residual target the statistic tests, and on the executable
    total return the positions would earn, open to open or the window target (clipping one side leaves net exposure,
    which residuals hide). A held name with no return earns nothing and still pays. Figures are
    per unit of one tranche's gross per session: the book's return on `book_gross_usd` is that
    divided by `horizon_sessions`.

    With `close` (daily, [n_sessions, m]): price impact, c x daily sd x sqrt(trade / median daily
    dollar volume) on the change of position at each rebalance, the tranche opened today net of
    the one that exits today. A trade with no sd of its own takes the session's largest, one with
    no dollar volume the session's smallest: never zero. With `exit_cases`: the registered exit
    shocks on the positions that left on those exits. Promotion reads both; no statistic does."""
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
    impact = None if close is None else _Impact(close, dollar_volume, config, horizon_sessions, bps)
    shocks = None if exit_cases is None else _Shocks(exit_cases, n)

    def held_rows(rows: np.ndarray) -> np.ndarray:
        w = np.where(positioned[rows, None], weights[rows], 0.0)
        return clipped(w, np.asarray(dollar_volume[rows // bps], dtype=float), config)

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
        if shocks is not None:
            halves = {
                q: _half_spread(volume, calibration, config.execution_window, q) for q in QUANTILES
            }
            shocks.add(rows, held, residual_fwd[rows], executable_fwd[rows], halves)
        if impact is not None:
            index = np.arange(rows.start, rows.stop)
            before = np.zeros_like(held)
            old = index >= horizon_sessions
            before[old] = held_rows(index[old] - horizon_sessions)
            # a tranche that exits past the panel is charged on the row that opened it
            beyond = np.where((index + horizon_sessions >= n)[:, None], size, 0.0)
            impact.add(rows, np.abs(held - before) + beyond)

    def by_session(values: np.ndarray) -> np.ndarray:
        return values.reshape(sessions, bps).sum(axis=1)

    positions = int(by_session(positioned).astype(bool).sum())
    per_row = {name: by_session(values) for name, values in per_row.items()}
    cost = {q: by_session(values) for q, values in cost.items()}

    def mean(values: np.ndarray) -> float | None:
        return float(values[tested].mean()) if tested.any() else None

    held_total, wanted = per_row["size"].sum(), per_row["wanted"].sum()
    gross_names = ("gross_residual", "gross_executable")
    extra: dict = {}
    if impact is not None:
        charged = by_session(impact.per_row)
        extra["impact"] = {
            "form": "coefficient x daily sd x sqrt(trade / median daily dollar volume)",
            "trade": "change of position at the rebalance",
            "vol_window_sessions": IMPACT_VOL_WINDOW,
            "judged_coefficient": IMPACT_COEFFICIENTS[-1],
            "stand_in_share": impact.stand_in_share(),
            "coefficients": {
                str(c): {
                    "mean_cost_per_session": mean(c * charged),
                    "mean_net_per_session": {
                        str(q): {
                            name: mean(per_row[name] - cost[q] - c * charged)
                            for name in gross_names
                        }
                        for q in QUANTILES
                    },
                }
                for c in IMPACT_COEFFICIENTS
            },
            "series": {str(c): (c * charged)[tested].tolist() for c in IMPACT_COEFFICIENTS},
        }
    if shocks is not None:
        extra["sensitivity"] = {
            "exit_shock": EXIT_SHOCK,
            "lines": {
                line: {
                    "positions_shocked": shocks.positions[line],
                    **{
                        side: {
                            "mean_gross_per_session": {
                                name: mean(by_session(values[name])) for name in gross_names
                            },
                            "mean_net_per_session": {
                                str(q): {
                                    name: mean(by_session(values[name] - values[q]))
                                    for name in gross_names
                                }
                                for q in QUANTILES
                            },
                        }
                        for side, values in sides.items()
                    },
                }
                for line, sides in shocks.sides().items()
            },
        }
    return {
        **extra,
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
    """What a run is handed: `net_capped_block` under one calibration, at the limit the book spec
    carries. The research runner takes it injected and imports nothing here, so an edit to the
    cost model moves no power, battery or snapshot code key."""

    calibration: SpreadCalibrationSpec
    calibration_sha256: str

    def __call__(
        self,
        limit: PositionLimitSpec,
        weights: np.ndarray,
        has_position: np.ndarray,
        residual_fwd: np.ndarray,
        executable_fwd: np.ndarray,
        dollar_volume: np.ndarray,
        tested: np.ndarray,
        session_dates: np.ndarray,
        *,
        horizon_sessions: int,
        close: np.ndarray | None = None,
        exit_cases: Mapping[str, np.ndarray] | None = None,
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
            config=limit,
            calibration=self.calibration,
            calibration_sha256=self.calibration_sha256,
            close=close,
            exit_cases=exit_cases,
        )


def net_expectation() -> NetExpectationSpec:
    """With the committed calibration, read now so a bad file refuses before the ledger."""
    return NetExpectationSpec(*load_calibration())
