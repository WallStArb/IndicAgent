"""The StepM-level H0 cells of the plain vintage universe: the attestation of `statistics/stepm`
(todo 669; lead ruling 2026-11-28; ledger draft 2026-11-28c).

Selection runs over the whole vintage universe, so each cell simulates every holding horizon a plain
attempt of the vintage can hold: one cell per cell of the plain StepM battery (`null_battery`, the 20
cells of the 2026-11-23 attestation, family 1's one-session target, at the cell's own seed, so those
arms are the earlier battery's draws) plus the plain daily residual family
(`null_battery_daily_residual`, its `daily_gaussian` cell, four arms) at each of the vintage's 1d
horizons (APR `alpha.ic_measure.horizons`, its 1d entry, which the driver reads and sets on every
cell as `plain_horizons`; one independent panel per horizon, the target ln(open[T+h+1] / open[T+1])
overlapping by h - 1 sessions as in `panel.forward_returns`). StepM tests every arm on D_s at the
driver's fwer; a simulation is a family-wise error when any arm is selected. The cell grid is the
plain battery's, so the step B Bonferroni count (20 cells) and its diagnostics are unchanged.
Driver: scripts/research/stepm_null_battery.py (its default battery). The persistent mixture
(`null_battery_persistent_h5_stepm`) adds its persistent attempts to these same arms. Compute only.
"""

from __future__ import annotations

import dataclasses
import re

import numpy as np

from src.intelligence.research import null_battery as plain
from src.intelligence.research import null_battery_daily_residual as daily

# The plain daily family's horizons are the vintage's: the 1d entry of this APR key, read by the
# driver (scripts/research/stepm_null_battery.py) and set on every cell as `plain_horizons`.
HORIZONS_KEY = "alpha.ic_measure.horizons"
# Each plain horizon h draws its own panel at _DAILY_SEED_OFFSET + h * _HORIZON_SEED_STRIDE from the
# simulation's seed: keyed by the horizon (a new APR horizon leaves the others' streams unchanged)
# and far beyond the 1,000,000 spacing of declared seed bases, so no block reuses another's stream.
_DAILY_SEED_OFFSET = 700_000_007
_HORIZON_SEED_STRIDE = 100_000_007


@dataclasses.dataclass(frozen=True)
class PlainUniverseScenario:
    name: str
    plain: plain.NullScenario
    sessions: int = 4000
    # the vintage's 1d horizons (HORIZONS_KEY), set by the driver
    plain_horizons: tuple[int, ...] = ()

    @property
    def horizons(self) -> tuple[int, ...]:
        """Every holding horizon in sessions the cell simulates: the plain cell's one-session target
        and the plain daily family's horizons."""
        return tuple(sorted({1, *self.plain_horizons}))

    @property
    def max_horizon_sessions(self) -> int:
        """The longest holding horizon in the cell (StepM's block rule)."""
        return max(self.horizons)


def scenarios() -> tuple[PlainUniverseScenario, ...]:
    return tuple(PlainUniverseScenario(c.name, c) for c in plain.scenarios())


DIAGNOSTIC_CELLS = plain.DIAGNOSTIC_CELLS


def arm_horizons(arms) -> list[int]:
    """The holding horizon in sessions of each arm of `simulate_series`."""
    found = (re.match(r"plain_h([0-9]+)_", arm) for arm in arms)
    return [int(m[1]) if m else 1 for m in found]


def simulate_series(sc, seed: int) -> dict[str, np.ndarray]:
    """{arm: D_s per session} of one simulation's plain arms on one calendar, for StepM: the plain cell's
    (`plain_*`) and the daily family's four at each plain horizon h (`plain_h{h}_*`). `sc` carries
    `name`, `plain`, `sessions` and `plain_horizons` (this module's cells and the persistent
    mixture's)."""
    if not sc.plain_horizons or min(sc.plain_horizons) < 1:
        raise ValueError(
            f"{sc.name}: plain_horizons {sc.plain_horizons!r} must be the vintage's 1d horizons "
            f"({HORIZONS_KEY}), positive session counts; the driver sets them from APR"
        )
    plain_sc = dataclasses.replace(sc.plain, sessions=sc.sessions)
    series = {f"plain_{arm}": s for arm, s in plain.simulate_series(plain_sc, seed).items()}
    for h in sc.plain_horizons:
        daily_sc = dataclasses.replace(daily.scenarios()[0], sessions=sc.sessions, horizon=h)
        h_seed = seed + _DAILY_SEED_OFFSET + h * _HORIZON_SEED_STRIDE
        for arm, s in daily.simulate_series(daily_sc, h_seed).items():
            series[f"plain_h{h}_{arm}"] = s
    return series
