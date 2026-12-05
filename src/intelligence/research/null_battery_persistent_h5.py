"""The horizon-5 route of the first stored-feature family: its certificate, its seven cells and the
driver interface (todo 669; design note docs/plans/archive/2026-11-27-first-corpus-family-minimum-slice.md).

The route is a feature on a 1d source, a 1d book, equal weight, no smoothing, scored with the
persistence-widened statistic (`timing_persistence`, todo 586). The cells are `null_battery_persistent`
cells whose certificate carries horizon 5 and `statistic = "e17_persistent"`; `simulate_detail` there
scores them with the persistent statistic and the target overlap of a horizon-5 book. They live in
their own module so the seeds of the recorded 184-05 and 588-B cells keep their positions and the
certified list of that module does not move. Driver:
scripts/research/e17_null_battery.py --battery src.intelligence.research.null_battery_persistent_h5.

The certificate is a candidate: it enters `null_battery_persistent._REPORT_PASSING` only in a commit
that cites a recorded, bound block pair on declared seed bases (E17). Compute only.
"""

from __future__ import annotations

import dataclasses

from src.intelligence.research import null_battery_persistent as base
from src.intelligence.research.null_battery import MEASURED_STATIC_CELL_SD
from src.intelligence.research.null_battery_persistent import (
    PersistentScenario,
    simulate,
    simulate_detail,
)
from src.intelligence.research.spec import TIMING_STATISTIC_PERSISTENT

__all__ = [
    "DIAGNOSTIC_CELLS",
    "HORIZON",
    "MEMORY_BOUND_BARS",
    "PASSED_STRESS_CELLS",
    "STATISTIC",
    "candidate_certificate",
    "scenarios",
    "simulate",
    "simulate_detail",
]

HORIZON = 5
STATISTIC = TIMING_STATISTIC_PERSISTENT
# The largest true reach of the first family's members (equity_beta_z: beta window 60 over z window
# 252, about 312), to be confirmed by the member check of todo 669 before any seed base is declared.
MEMORY_BOUND_BARS = 312
DIAGNOSTIC_CELLS = frozenset({"hostile_h5_tau200"})
TAUS = (1, 5, 20, 60, 200)


def candidate_certificate() -> base.BatteryCertificate:
    return dataclasses.replace(
        base._feature_cert("1d", "1d", None, HORIZON, STATISTIC),
        source_memory_bars_max=MEMORY_BOUND_BARS,
    )


def scenarios() -> tuple[PersistentScenario, ...]:
    """Five persistence cells, one static-stress cell (twice the measured static sd), and the hostile
    diagnostic (the known E17 limit: a long-memory predictor against static means times volatility
    clustering)."""
    cert = candidate_certificate()
    cells = [PersistentScenario(f"f1d_h5_tau{t}", cert, t) for t in TAUS]
    cells.append(
        PersistentScenario(
            "f1d_h5_static_tau200", cert, 200, static_cell_sd=2 * MEASURED_STATIC_CELL_SD
        )
    )
    cells.append(
        PersistentScenario("hostile_h5_tau200", cert, 200, static_cell_sd=0.3, vol_clustering=True)
    )
    return tuple(cells)


# Stress cells of this route that held size at 0.05 and 0.01 in every arm in a recorded block pair.
# Empty until one is: a stress cell that failed or never ran never lifts the gate
# (`null_battery_persistent.static_gate` reads this set with its own).
PASSED_STRESS_CELLS: frozenset[str] = frozenset()
