"""The persistent-predictor battery's cells scored with the persistence-widened statistic (todo 586;
design docs/plans/2026-11-17-persistence-robust-e17-statistic-design.md).

Same cells, panels, predictors and seeds as `null_battery_persistent`; only the scoring differs
(`timing_persistence.persistent_timing_test`). Driver:
scripts/research/e17_null_battery.py --battery src.intelligence.research.null_battery_persistent_adjusted.
The driver seeds by position in the cell list it is given, so --cells subsets move seeds; run the
full list (or restore positions as the 2026-11-17 run's wrapper did) to reproduce a record. Compute
only; not an admission source (PASSING_CERTIFICATES stays with `null_battery_persistent`).
"""

from __future__ import annotations

import numpy as np

from src.intelligence.research import null_battery_persistent as base
from src.intelligence.research.combiner import EqualWeight
from src.intelligence.research.construction import RankVolNeutral
from src.intelligence.research.null_battery_persistent import (
    DIAGNOSTIC_CELLS,
    PersistentScenario,
    scenarios,
)
from src.intelligence.research.portfolio import rank_vol_neutral_weights, trailing_vol
from src.intelligence.research.timing_persistence import (
    persistent_book_timing,
    persistent_timing_test,
)

__all__ = ["DIAGNOSTIC_CELLS", "scenarios", "simulate", "simulate_detail"]


def simulate_detail(sc: PersistentScenario, seed: int) -> dict[str, tuple[float, float, int]]:
    """`base.simulate_detail` with the persistence-widened statistic on every arm."""
    bk, memory = sc.book_bars_per_session, base.cell_memory_sessions(sc)
    overlap = sc.certificate.horizon - 1 if bk == 1 else None  # the daily statistic only, as base
    resid, target = base.null_returns(sc, seed)
    alphas = [base.member_alpha(sc, seed, resid, i) for i in range(len(sc.members))]
    window = base._VOL_WINDOW_SESSIONS * bk
    vol = trailing_vol(resid, window_rows=window, min_finite=window // 2)
    trade = np.zeros(len(resid), dtype=bool)
    trade[base._WARMUP_SESSIONS * bk :] = True

    def member(alpha: np.ndarray):
        weights, has = rank_vol_neutral_weights(
            alpha, vol=vol, direction=1.0, coverage_floor=base._COVERAGE_FLOOR
        )
        return persistent_timing_test(
            weights,
            target,
            has,
            trade,
            bars_per_session=bk,
            warmup_sessions=base._WARMUP_SESSIONS,
            memory_sessions=memory,
            overlap_sessions=overlap,
        ).hac

    book = persistent_book_timing(
        np.stack(alphas, axis=2),
        target,
        vol,
        trade,
        combiner=EqualWeight((1.0,) * len(alphas)),
        rule=RankVolNeutral(1.0, base._COVERAGE_FLOOR),
        bars_per_session=bk,
        warmup_sessions=base._WARMUP_SESSIONS,
        memory_sessions=memory,
        overlap_sessions=overlap,
    ).timing.hac
    arms = {"member": member(alphas[0])}
    if len(alphas) > 1:
        arms["member_b"] = member(alphas[1])
    arms["book_equal"] = book
    return {arm: (h.t, h.p, h.n) for arm, h in arms.items()}


def simulate(sc: PersistentScenario, seed: int) -> dict[str, tuple[float, float]]:
    """One H0 panel: {arm: (t, p)}, the driver's interface."""
    return {arm: (t, p) for arm, (t, p, _) in simulate_detail(sc, seed).items()}
