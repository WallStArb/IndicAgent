"""Synthetic daily H0 panel and calendar pieces that more than one null battery draws from.

Moved out of null_battery_daily_residual and null_battery_persistent (owner 2026-12-30,
"closures"): null_battery_combined_features imported them from those batteries, which put the
registry, the kernel modules and the daily residual family into the 442 certificate's code key.
"""

from __future__ import annotations

import dataclasses
import functools
import math
from datetime import date, timedelta

import numpy as np
from scipy.signal import lfilter

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.research import null_panels
from src.intelligence.research.null_battery import listing_mask
from src.intelligence.research.panel import Panel

HORIZON = 5  # the spec's target horizon in sessions
GATE_MARKET_MEAN = 0.04
_PRICE_SCALE = 0.01  # noise sd 1 -> 1% daily returns
# Battery design constants (APR-exempt, as null_battery's): changing one changes the gate and
# needs a rerun.
_WARMUP_SESSIONS = 252
_FIRST_SESSION = date(2000, 1, 3)
_LAST_SESSION = date(2019, 12, 31)
_FULL_SESSION = timedelta(hours=6, minutes=30)


@dataclasses.dataclass(frozen=True)
class DailyScenario:
    name: str
    sessions: int = 2000
    names: int = 100
    market_mean: float = 0.0
    t4_noise: bool = False
    static_sd: float = 0.0
    factor_sd: float = 0.0  # common factor per session, loadings uniform on [0.5, 1.5]
    vol_clustering: bool = False
    late_fraction: float = 0.0
    late_name: bool = False
    s1: bool = False
    bars_per_session: int = 1  # listing_mask's row unit
    horizon: int = HORIZON  # target horizon in sessions (todo 547 certifies h = 5 and 21)


def _returns(sc: DailyScenario, rng: np.random.Generator) -> np.ndarray:
    """[S, m] daily returns under H0 (noise sd about 1). Stresses come from null_panels,
    the shared generator (todo 546)."""
    s_n, m = sc.sessions, sc.names
    u = null_panels.noise(rng, (s_n, m), sc.t4_noise)
    if sc.vol_clustering:
        u = null_panels.vol_clustering(u, rng)
    u = u + sc.market_mean
    if sc.static_sd:
        u = u + null_panels.cell_means(rng, (m,), sc.static_sd)
    if sc.factor_sd:
        u = u + null_panels.factor_term(rng, (s_n, 1), m, sc.factor_sd, loadings_first=False)
    return u


_OVERNIGHT_SHARE = 0.3  # each session's overnight move: 0.3 u plus noise of sd 0.4


def _split(u: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """(overnight, intraday) [S, m] moves summing to u."""
    overnight = _OVERNIGHT_SHARE * u + 0.4 * rng.standard_normal(u.shape)
    return overnight, u - overnight


def _forward(overnight: np.ndarray, intraday: np.ndarray, horizon: int = HORIZON) -> np.ndarray:
    """[S, m] row d: log(open[d+1+h] / open[d+1]) = intraday d+1 .. d+h plus overnight
    d+2 .. d+1+h (NaN if any is missing or past the end)."""
    s_n = len(intraday)
    out = np.full(intraday.shape, np.nan)
    rows = s_n - 1 - horizon
    if rows <= 0:
        return out
    win = np.lib.stride_tricks.sliding_window_view
    intra = win(intraday[1:], horizon, axis=0)[:rows].sum(axis=-1)
    over = win(overnight[2:], horizon, axis=0)[:rows].sum(axis=-1)
    out[:rows] = intra + over
    return out


def _price_panel(overnight: np.ndarray, intraday: np.ndarray, listed: np.ndarray) -> Panel:
    """A daily panel built from the moves (scaled): open = previous close x overnight,
    close = open x intraday."""
    s_n, m = intraday.shape
    steps = np.stack([overnight, intraday], axis=1).reshape(2 * s_n, m) * _PRICE_SCALE
    log_price = np.log(100.0) + np.cumsum(steps, axis=0)
    opens, close = np.exp(log_price[0::2]), np.exp(log_price[1::2])
    close = np.where(listed, close, np.nan)
    opens = np.where(listed, opens, np.nan)
    stamps = np.datetime64("2000-01-03T21:00") + np.arange(s_n) * np.timedelta64(1, "D")
    return Panel(
        tf="1d",
        symbols=tuple(f"s{j}" for j in range(m)),
        timestamps=stamps,
        bars_per_session=1,
        valid=np.ones(s_n, dtype=bool),
        open=opens,
        close=close,
        volume=np.ones((s_n, m)),
    )


def null_panel(sc: DailyScenario, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """(residual daily returns [S, m], residual h-session target [S, m]) of one H0 panel."""
    rng = np.random.default_rng(seed)
    u = _returns(sc, rng)
    listed = listing_mask(sc, rng)
    overnight, intraday = _split(u, rng)
    if sc.s1:
        from src.intelligence.research.runner import FACTOR_SPECS, compute_residuals

        res = compute_residuals(
            _price_panel(overnight, intraday, listed),
            horizon=sc.horizon,
            factor_spec=FACTOR_SPECS["vintage_1"],
        )
        return res.bar, res.fwd
    resid = np.where(listed, u, np.nan)
    target = _forward(
        np.where(listed, overnight, np.nan), np.where(listed, intraday, np.nan), sc.horizon
    )
    return resid, target


@functools.lru_cache(maxsize=4)
def _session_bounds(sessions: int) -> tuple[np.ndarray, np.ndarray]:
    """(dates datetime64[D], opens datetime64[ns] naive UTC) of the first `sessions` full NYSE
    sessions from 2000; early-close days are left out so every slot of a regular grid is a
    traded slot (closes_at refuses a slot past the close)."""
    bounds = nyse_sessions(_FIRST_SESSION, _LAST_SESSION)
    days = [d for d in sorted(bounds) if bounds[d][1] - bounds[d][0] == _FULL_SESSION]
    if len(days) < sessions:
        raise ValueError(f"the calendar holds {len(days)} full sessions, {sessions} requested")
    days = days[:sessions]
    opens = [np.datetime64(bounds[d][0].replace(tzinfo=None), "ns") for d in days]
    return np.array(days, dtype="datetime64[D]"), np.array(opens, dtype="datetime64[ns]")


def _ar1(rng: np.random.Generator, rows: int, names: int, rows_per_tau: float) -> np.ndarray:
    """Stationary unit-variance AR(1) per name with time constant `rows_per_tau` rows."""
    phi = math.exp(-1.0 / rows_per_tau)
    scale = math.sqrt(1.0 - phi * phi)
    z = rng.standard_normal((rows, names))
    z[0] /= scale
    return lfilter([scale], [1.0, -phi], z, axis=0)


def _session_listed(resid: np.ndarray, book_bars: int) -> np.ndarray:
    """bool [sessions, m]: a name is listed from the session whose first row has a return."""
    return np.isfinite(resid[::book_bars])
