"""The StepM-level H0 cells of the horizon-5 persistent route: the attestation of
`statistics/stepm_persistent` (todo 669; lead ruling 2026-11-27; ledger draft 2026-11-27b Part C).

Selection runs over the whole vintage universe, so each cell is its mixture: one cell per cell of the
plain StepM battery (`null_battery`, the 20 cells of the 2026-11-23 attestation), whose arms enter at
their plain lags; the plain daily residual family (`null_battery_daily_residual`, its `daily_gaussian`
cell, four arms) at each of the vintage's 1d horizons (APR `alpha.ic_measure.horizons`, its 1d entry,
which the driver reads and sets on every cell; one independent panel per horizon, the target
ln(open[T+h+1] / open[T+1]) overlapping by h - 1 sessions as in `panel.forward_returns`): the
overlapping-target plain attempts the vintage holds, which StepM tests on D_s with the plain lag, the
todo 547 disclosure (amendment 2026-11-28 to draft 2026-11-27b item 11: the lead ruled that Part C
covers the vintage horizons, not h5 alone); and six persistent attempts drawn on their own null panel: three members whose
predictors persist at tau 20, 60 and 200 sessions (the persistent battery's grid), each on the full
panel and on a core panel of the first 70 percent of names (the primary and core registrations of the
first family). A persistent attempt enters as its influence series with overlap lag horizon - 1 and the
persistence lag its tested weights give, exactly as the ledger stores it. StepM at the driver's fwer; a
simulation is a family-wise error when any attempt is selected. The plain cells' diagnostics stay
diagnostics; the bound is the driver's step B rule over all the cells, as for the plain attestation.
Driver: scripts/research/stepm_null_battery.py --battery
src.intelligence.research.null_battery_persistent_h5_stepm --studentize persistent. Compute only.
"""

from __future__ import annotations

import dataclasses

import numpy as np

from src.intelligence.research import null_battery as plain
from src.intelligence.research import null_battery_persistent as base
from src.intelligence.research import null_battery_stepm as plain_universe
from src.intelligence.research.null_battery_persistent import PersistentScenario
from src.intelligence.research.null_battery_persistent_h5 import HORIZON, candidate_certificate
from src.intelligence.research.portfolio import rank_vol_neutral_weights, trailing_vol
from src.intelligence.research.timing_persistence import persistent_timing_test

TAUS = (20, 60, 200)
CORE_FRACTION = 0.7
PERSISTENT_NAMES = 60
# The plain arms (and the vintage's 1d horizons, read by the driver from this APR key) are the plain
# universe battery's, so the plain and the persistent attestation simulate the same plain draws.
HORIZONS_KEY = plain_universe.HORIZONS_KEY
# Seeds of the persistent panel are offset from the plain cell's so the two draws are independent.
# Far beyond the 1,000,000 spacing of declared seed bases, so no block reuses another's stream.
_PERSISTENT_SEED_OFFSET = 500_000_003


@dataclasses.dataclass(frozen=True)
class MixtureScenario:
    name: str
    plain: plain.NullScenario
    sessions: int = 4000
    # the vintage's 1d horizons (HORIZONS_KEY), set by the driver
    plain_horizons: tuple[int, ...] = ()

    @property
    def horizons(self) -> tuple[int, ...]:
        """Every holding horizon in sessions the cell simulates: the plain cell's one-session target,
        the persistent attempts' HORIZON and the plain daily family's horizons."""
        return tuple(sorted({1, HORIZON, *self.plain_horizons}))

    @property
    def max_horizon_sessions(self) -> int:
        """The longest holding horizon in the mixture (StepM's block rule)."""
        return max(self.horizons)


def scenarios() -> tuple[MixtureScenario, ...]:
    return tuple(MixtureScenario(f"mix_{c.name}", c) for c in plain.scenarios())


DIAGNOSTIC_CELLS = frozenset(f"mix_{name}" for name in plain.DIAGNOSTIC_CELLS)


def _panel_scenario(sessions: int, tau: int) -> PersistentScenario:
    return PersistentScenario(
        f"stepm_tau{tau}", candidate_certificate(), tau, sessions=sessions, names=PERSISTENT_NAMES
    )


def persistent_attempts(
    sessions: int, seed: int
) -> tuple[dict[str, np.ndarray], dict[str, tuple[int, int]]]:
    """({arm: influence series}, {arm: (overlap lag, persistence lag)}) of the six persistent attempts
    of one null panel."""
    first = _panel_scenario(sessions, TAUS[0])
    resid, target = base.null_returns(first, seed)
    memory = base.cell_memory_sessions(first)
    core = max(2, int(round(PERSISTENT_NAMES * CORE_FRACTION)))
    out: dict[str, np.ndarray] = {}
    lags: dict[str, tuple[int, int]] = {}
    for panel, cols in (("primary", slice(None)), ("core", slice(0, core))):
        r, y = resid[:, cols], target[:, cols]
        window = base._VOL_WINDOW_SESSIONS
        vol = trailing_vol(r, window_rows=window, min_finite=window // 2)
        trade = np.zeros(len(r), dtype=bool)
        trade[base._WARMUP_SESSIONS :] = True
        for i, tau in enumerate(TAUS):
            # one independent stream per member: the harder case for a family-wise correction
            alpha = base.member_alpha(_panel_scenario(sessions, tau), seed + 7919 * i, resid, 0)
            weights, has = rank_vol_neutral_weights(
                alpha[:, cols], vol=vol, direction=1.0, coverage_floor=base._COVERAGE_FLOOR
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
            arm = f"persistent_{panel}_tau{tau}"
            out[arm] = result.influence
            lags[arm] = (HORIZON - 1, result.persistence_lags)
    return out, lags


def arm_horizons(arms) -> list[int]:
    """The holding horizon in sessions of each arm of `simulate_series_lags`: the plain universe's
    (a persistent attempt reads 1 here; its stored lags decide its studentization)."""
    return plain_universe.arm_horizons(arms)


def simulate_series_lags(
    sc: MixtureScenario, seed: int
) -> tuple[dict[str, np.ndarray], dict[str, tuple[bool, int, int]]]:
    """({arm: column}, {arm: (persistent, overlap lag, persistence lag)}) of one simulation: the plain
    cell's arms, the plain daily family's four at each plain horizon h (`plain_h{h}_*`, D_s at lags 0)
    and the six persistent attempts (influence series), on one calendar.
    """
    series = plain_universe.simulate_series(sc, seed)
    lags = {arm: (False, 0, 0) for arm in series}
    persistent, persistent_lags = persistent_attempts(sc.sessions, seed + _PERSISTENT_SEED_OFFSET)
    series.update(persistent)
    lags.update({arm: (True, q, p) for arm, (q, p) in persistent_lags.items()})
    return series, lags
