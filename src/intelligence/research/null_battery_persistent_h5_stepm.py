"""The StepM-level H0 cell of the horizon-5 persistent route (todo 669; lead ruling 2026-11-27).

The persistent battery (`null_battery_persistent_h5`) certifies each member's record statistic. The
detection rule is StepM over the stored series, so this cell certifies that selection: one null
panel per simulation, three members whose predictors persist at tau 20, 60 and 200 sessions (the
battery's grid), scored on the full panel and on a core panel of the first 70 percent of names, so
six series at the first family's size and with its overlap structure (members on one panel share the
return paths; the core panel is a subset of the primary's names). Each series carries the lags its
statistic used (`overlap_lags` = horizon - 1, `persistence_lags` from the tested weights). StepM at
`fwer` runs over the six series with `stepm_persistent`; a simulation is a family-wise error when it
selects any. Driver: scripts/research/stepm_null_battery.py --battery
src.intelligence.research.null_battery_persistent_h5_stepm --studentize persistent.

One cell, so the Bonferroni divisor of the driver's bound is 1: the cell passes a block when its
family-wise rejections are at most the one-sided 99 percent binomial bound (67 of 1,000 at fwer 0.05).
Compute only; synthetic.
"""

from __future__ import annotations

import dataclasses

import numpy as np

from src.intelligence.research import null_battery_persistent as base
from src.intelligence.research.null_battery_persistent import PersistentScenario
from src.intelligence.research.null_battery_persistent_h5 import HORIZON, candidate_certificate
from src.intelligence.research.portfolio import rank_vol_neutral_weights, trailing_vol
from src.intelligence.research.timing_persistence import persistent_timing_test

# Read by scripts/research/stepm_null_battery.py: one gating cell, so no Bonferroni divisor, and the
# pooled-rate rule (a 6 percent bound over several cells) is not used.
BONFERRONI_CELLS = 1
POOLED_TOLERANCE = 1.0
DIAGNOSTIC_CELLS: frozenset[str] = frozenset()
MAX_HORIZON_SESSIONS = HORIZON  # the longest holding horizon of the series, for StepM's block rule
TAUS = (20, 60, 200)
CORE_FRACTION = 0.7


@dataclasses.dataclass(frozen=True)
class StepMScenario:
    name: str
    sessions: int = 4000
    names: int = 60
    taus: tuple[int, ...] = TAUS
    core_fraction: float = CORE_FRACTION


def scenarios() -> tuple[StepMScenario, ...]:
    return (StepMScenario("stepm_h5_hb6"),)


def _panel_scenario(sc: StepMScenario, tau: int) -> PersistentScenario:
    return PersistentScenario(
        f"{sc.name}_tau{tau}", candidate_certificate(), tau, sessions=sc.sessions, names=sc.names
    )


def simulate_series_lags(
    sc: StepMScenario, seed: int
) -> tuple[dict[str, np.ndarray], dict[str, tuple[int, int]]]:
    """({arm: D_s series}, {arm: (overlap_lags, persistence_lags)}) of one H0 panel: every member
    on the primary panel and on the core panel (the first `core_fraction` of the names)."""
    first = _panel_scenario(sc, sc.taus[0])
    resid, target = base.null_returns(first, seed)
    memory = base.cell_memory_sessions(first)
    core_names = max(2, int(round(sc.names * sc.core_fraction)))
    series: dict[str, np.ndarray] = {}
    lags: dict[str, tuple[int, int]] = {}
    for panel, cols in (("primary", slice(None)), ("core", slice(0, core_names))):
        r, y = resid[:, cols], target[:, cols]
        window = base._VOL_WINDOW_SESSIONS
        vol = trailing_vol(r, window_rows=window, min_finite=window // 2)
        trade = np.zeros(len(r), dtype=bool)
        trade[base._WARMUP_SESSIONS :] = True
        for i, tau in enumerate(sc.taus):
            # one stream per member (independent predictors: the harder case for a family-size
            # correction than correlated ones)
            alpha = base.member_alpha(_panel_scenario(sc, tau), seed + 7919 * i, resid, 0)[:, cols]
            weights, has = rank_vol_neutral_weights(
                alpha, vol=vol, direction=1.0, coverage_floor=base._COVERAGE_FLOOR
            )
            result = persistent_timing_test(
                weights,
                y,
                has,
                trade,
                bars_per_session=1,
                warmup_sessions=base._WARMUP_SESSIONS,
                memory_sessions=memory,
                overlap_sessions=HORIZON - 1,
            )
            arm = f"{panel}_tau{tau}"
            series[arm] = result.series
            lags[arm] = (HORIZON - 1, result.persistence_lags)
    return series, lags


def simulate_series(sc: StepMScenario, seed: int) -> dict[str, np.ndarray]:
    return simulate_series_lags(sc, seed)[0]
