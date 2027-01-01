"""Synthetic power of the book test (D-12, D-23; methodology-change-ledger E16 (d), E17).

A replicate is a planted synthetic panel scored by exactly the real test: book.book_timing
(the book's combiner once, R1, the E17 timing test) at the vintage bar. It passes when its
one-sided HAC p is below the bar. curtail consumes replicate outcomes until the fixed-R
decision "passes / R >= min_power" is determined, which is identical to running all R.

estimate_power runs replicates one per pool task and feeds them to curtail in completion order
(the fixed-R decision does not depend on order); once decided, queued replicates are cancelled
and running ones finish. Workers compute and return outcomes, nothing else (D-17).
"""

from __future__ import annotations

import dataclasses
import math
import time
from collections.abc import Callable, Iterable
from concurrent.futures import as_completed
from fractions import Fraction
from typing import Any

import numpy as np

from src.intelligence.research import synthetic_members as sm
from src.intelligence.research.construction import ConstructionRule
from src.intelligence.research.horizon import HorizonRule
from src.intelligence.research.synthetic_members import replicate_seeds


@dataclasses.dataclass(frozen=True)
class ReplicateOutcome:
    passed: bool
    p: float
    t: float


@dataclasses.dataclass(frozen=True)
class PowerDecision:
    powered: bool
    passes: int
    failures: int
    replicates: int
    min_power: float
    decided_after: int


def curtail(
    outcomes: Iterable[ReplicateOutcome], *, replicates: int, min_power: float
) -> PowerDecision:
    """Consume replicate outcomes until the fixed-R decision 'passes / replicates >=
    min_power' is determined."""
    need = math.ceil(Fraction(str(min_power)) * replicates)
    passes = failures = 0
    for outcome in outcomes:
        if outcome.passed:
            passes += 1
        else:
            failures += 1
        if passes >= need or failures > replicates - need:
            return PowerDecision(
                powered=passes >= need,
                passes=passes,
                failures=failures,
                replicates=replicates,
                min_power=min_power,
                decided_after=passes + failures,
            )
    raise ValueError(
        f"power undecided after {passes + failures} of {replicates} replicates "
        f"({passes} passed, need {need})"
    )


@dataclasses.dataclass(frozen=True)
class PowerProblem:
    plant: Any  # synthetic.Plant, from the family's module
    plant_coef: float
    finite_mask: np.ndarray  # the real residual bar returns' availability
    target_mask: np.ndarray | None  # the real residual target's availability
    dates: np.ndarray
    valid: np.ndarray
    members: tuple[tuple[Callable, dict], ...]
    coverage_floor: int
    rule: ConstructionRule  # R1 during discovery; its coverage_floor sizes the book
    combiner: Any  # a combiner.Combiner (EqualWeight or RidgeSpec)
    vol_window_rows: int
    vol_min_finite: int
    cfg: Any  # an evaluate.EvaluationConfig (trade span, warmup_sessions)
    memory_sessions: int  # the book's E17 memory, book.book_memory(...).sessions
    bar: float  # alpha / M
    horizon_rule: HorizonRule = HorizonRule()  # the book's (the identity unless the spec sets one)
    row_session_dates: np.ndarray | None = None  # each row's session date (anchored refits)
    scored_names_only: bool = False  # the book's construction.scored_names_only


@dataclasses.dataclass(frozen=True)
class MemberPowerProblem:
    """A ridge_multi book's power problem on the member plant (plan 2 T11, R11). The masks are
    `.npy` paths opened read-only as memmaps in the worker (the `[n, m, K]` member mask is about
    17 GB at full size), so `pool.submit` pickles paths only. No return value is carried: the
    target is the plant's and R1's vol is the trailing vol of the plant's own null shocks."""

    plant: sm.MemberPlant
    plant_coef: float
    finite_mask_path: str  # bool [n, m, K]: each member's real availability
    target_mask_path: str  # bool [n, m]: the real target's availability
    vol_mask_path: str  # bool [n, m]: the real residual bar returns' availability (R1's vol)
    dates: np.ndarray
    valid: np.ndarray
    rule: ConstructionRule
    combiner: Any  # the certified ridge_multi combiner, reading row blocks
    vol_window_rows: int
    vol_min_finite: int
    cfg: Any  # an evaluate.EvaluationConfig
    memory_sessions: int
    bar: float
    unequal: sm.VolPlant | None  # None: every name has the same volatility
    horizon: int = sm.HORIZON
    horizon_rule: HorizonRule = HorizonRule()
    row_session_dates: np.ndarray | None = None
    scored_names_only: bool = False


class _PlantSource:
    """The plant's members as a combiner_multi.RowSource (float32, as the member store)."""

    def __init__(self, rows: sm.MemberRows) -> None:
        self._rows = rows
        self.shape = rows.shape

    def rows(self, lo: int, hi: int) -> np.ndarray:
        return self._rows.rows(lo, hi)[0].astype(np.float32)


def plant_signal(seed: int, n: int, m: int) -> np.ndarray:
    """The plant's latent signal `[n, m]`, the same stream `MemberRows` loads its members on."""
    stream = sm._Ar1Stream(seed, "signal", sm.SIGNAL_TAU, m)
    return np.stack([sm.SIGNAL_SD * stream.advance(r) for r in range(n)])


def masked_shock_vol(
    seed: int,
    bar_mask: np.ndarray,
    *,
    window_rows: int,
    min_finite: int,
    unequal: sm.VolPlant | None,
) -> np.ndarray:
    """R1's trailing vol of the plant's null shocks (R11) where the real residual bar return is
    available, NaN elsewhere before the window, so a name in S1 warm-up gets NaN vol as in the
    real R1. The same `portfolio.trailing_vol` the construction rule uses. Under unequal
    volatility each name's shocks carry its scale, so the book estimates it from noisy moves."""
    from src.intelligence.research.portfolio import trailing_vol

    n, m = bar_mask.shape
    if bar_mask.all() and unequal is None:  # nothing to mask or scale: no copy
        return sm.shock_vol(seed, n, m, window_rows=window_rows, min_finite=min_finite)
    shocks = sm.null_shocks(seed, n, m)
    if unequal is not None:
        shocks *= sm.name_vol(unequal, seed, m)  # in place: the replicate's memory budget
    return trailing_vol(
        np.where(bar_mask, shocks, np.nan), window_rows=window_rows, min_finite=min_finite
    )


def power_code_key() -> str:
    """The code key of this module's import closure (the power path that produced a record);
    the runner writes it into the power record."""
    from src.core import code_identity

    return code_identity.code_key(code_identity.import_closure([__name__]))


def run_member_replicate(problem: MemberPowerProblem, seed: int) -> ReplicateOutcome:
    """One member-plant replicate scored by the ridge_multi book's statistic,
    `persistent_book_timing` at horizon - 1 overlap sessions (plan 2 T8, T11)."""
    from src.intelligence.research.construction import scored_name_vol
    from src.intelligence.research.evaluate import trade_mask
    from src.intelligence.research.timing_persistence import persistent_book_timing

    finite = np.load(problem.finite_mask_path, mmap_mode="r")
    target_mask = np.load(problem.target_mask_path, mmap_mode="r")
    n, m, _ = finite.shape
    planted, null = sm.target_parts(
        problem.unequal,
        seed,
        plant_signal(seed, n, m),
        sm.null_target(seed, n, m, problem.horizon),
    )
    target = problem.plant_coef * planted + null
    del planted, null  # the replicate's memory budget holds one target
    target = np.where(target_mask, target, np.nan)
    vol = masked_shock_vol(
        seed,
        np.load(problem.vol_mask_path, mmap_mode="r"),
        window_rows=problem.vol_window_rows,
        min_finite=problem.vol_min_finite,
        unequal=problem.unequal,
    )
    trade = trade_mask(problem.dates, problem.cfg) & problem.valid
    if problem.scored_names_only:
        vol = scored_name_vol(
            vol, target, trade, memory_sessions=problem.memory_sessions, bars_per_session=1
        )
    result = persistent_book_timing(
        _PlantSource(sm.MemberRows(problem.plant, finite, seed)),  # type: ignore[arg-type]
        target,
        vol,
        trade,
        combiner=problem.combiner,
        rule=problem.rule,
        bars_per_session=1,
        warmup_sessions=problem.cfg.warmup_sessions,
        memory_sessions=problem.memory_sessions,
        overlap_sessions=problem.horizon - 1,
        horizon_rule=problem.horizon_rule,
        row_session_dates=problem.row_session_dates,
    )
    hac = result.timing.hac
    return ReplicateOutcome(passed=hac.p < problem.bar, p=hac.p, t=hac.t)


def run_replicate(problem: PowerProblem | MemberPowerProblem, seed: int) -> ReplicateOutcome:
    """One planted replicate through the real test's statistic (compute-only); a member-plant
    problem dispatches to `run_member_replicate`."""
    if isinstance(problem, MemberPowerProblem):
        return run_member_replicate(problem, seed)
    from src.intelligence.research.book import book_timing
    from src.intelligence.research.construction import scored_name_vol
    from src.intelligence.research.evaluate import trade_mask
    from src.intelligence.research.portfolio import trailing_vol
    from src.intelligence.research.synthetic import _member_stack

    bps = problem.plant.bars_per_session
    resid, target = problem.plant.generate(
        problem.finite_mask,
        plant_coef=problem.plant_coef,
        seed=seed,
        target_mask=problem.target_mask,
    )
    stack = _member_stack(resid, problem.members, bps, problem.coverage_floor)
    vol = trailing_vol(
        resid, window_rows=problem.vol_window_rows, min_finite=problem.vol_min_finite
    )
    del resid
    trade = trade_mask(problem.dates, problem.cfg) & problem.valid
    if problem.scored_names_only:
        vol = scored_name_vol(
            vol, target, trade, memory_sessions=problem.memory_sessions, bars_per_session=bps
        )
    result = book_timing(
        stack,
        target,
        vol,
        trade,
        combiner=problem.combiner,
        rule=problem.rule,
        bars_per_session=bps,
        warmup_sessions=problem.cfg.warmup_sessions,
        memory_sessions=problem.memory_sessions,
        horizon_rule=problem.horizon_rule,
        row_session_dates=problem.row_session_dates,
    )
    hac = result.timing.hac
    return ReplicateOutcome(passed=hac.p < problem.bar, p=hac.p, t=hac.t)


@dataclasses.dataclass(frozen=True)
class PowerRun:
    decision: PowerDecision
    outcomes: tuple[ReplicateOutcome, ...]
    seconds: float


def estimate_power(
    problem: PowerProblem | MemberPowerProblem,
    *,
    replicates: int,
    min_power: float,
    seed: int,
    workers: int,
    pool_factory: Callable[[int], Any] | None,
) -> PowerRun:
    """The exact fixed-R power decision (D-23): replicate r uses seed + r, from
    `synthetic_members.replicate_seeds` (the seed rule: disjoint from calibration seeds)."""
    start = time.monotonic()
    outcomes: list[ReplicateOutcome] = []

    def record(outcome: ReplicateOutcome) -> ReplicateOutcome:
        outcomes.append(outcome)
        return outcome

    if workers <= 1:
        decision = curtail(
            (record(run_replicate(problem, s)) for s in replicate_seeds(seed, replicates)),
            replicates=replicates,
            min_power=min_power,
        )
        return PowerRun(decision, tuple(outcomes), time.monotonic() - start)

    if pool_factory is None:
        raise TypeError("workers > 1 needs a pool_factory")
    pool = pool_factory(workers)
    try:
        futures = [
            pool.submit(run_replicate, problem, s) for s in replicate_seeds(seed, replicates)
        ]
        decision = curtail(
            (record(f.result()) for f in as_completed(futures)),
            replicates=replicates,
            min_power=min_power,
        )
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    return PowerRun(decision, tuple(outcomes), time.monotonic() - start)
