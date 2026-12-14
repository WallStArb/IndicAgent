"""Vendor splits that canonical 1d carries and no corporate_action row records (todo 781).

The witness is the step between the last close before the execution date and the first close
on or after it, so a step one session off the vendor's date is not a witness. factor is the
corporate_action convention, old-scale over new-scale price (2.0 = 2-for-1), so an unadjusted
series has close_before / close_after near factor and an adjusted one near 1.

Pure: values in, verdicts out. Every threshold comes from APR (migration 680).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields
from datetime import date, timedelta
from typing import Any, Literal

APR_PREFIX = "infra.bars.split_gap."

StepClass = Literal["confirmed", "near", "no_step", "small_ratio", "no_bar"]
# The classes the pin check fails on: a level step a reader of canonical would see.
VISIBLE: frozenset[StepClass] = frozenset({"confirmed", "near"})


@dataclass(frozen=True)
class GapParams:
    record_window_days: int  # an unclaimed split row this close may be this split, misdated
    level_tol: float  # confirmed: observed ratio within this of factor
    visible_tol: float  # visible: within this of factor
    max_gap_days: int  # confirmed: calendar days between the two closes
    visible_max_gap_days: int
    min_ratio: float  # a ratio nearer 1 than this cannot be judged by level
    member_before_days: int  # a membership month this long before the split still reads it
    member_after_days: int
    # a reverse split off the level by up to this factor is written on tape and vendor alone
    reverse_residual_ratio: float


def params_from_apr(apr: Mapping[str, Any]) -> GapParams:
    """GapParams from {config_key: value}; a missing key raises (no default)."""
    missing = [APR_PREFIX + f.name for f in fields(GapParams) if APR_PREFIX + f.name not in apr]
    if missing:
        raise KeyError(f"APR keys missing (apply migration 680): {missing}")
    casts = {"int": int, "float": float}
    return GapParams(
        **{f.name: casts[str(f.type)](apr[APR_PREFIX + f.name]) for f in fields(GapParams)}
    )


def within_residual(residual: float, ratio: float) -> bool:
    """Whether a log residual is within a factor of `ratio`, the boundary included: a 20x step on a
    30x split is exactly 1.5 and must not turn on the last float digit (RGSE 2017-01-26)."""
    return abs(residual) <= math.log(ratio) + 1e-9


def classify_step(
    factor: float,
    before: tuple[date, float] | None,
    after: tuple[date, float] | None,
    params: GapParams,
    *,
    witnessed: bool = False,
    across_hole: bool = False,
) -> StepClass:
    """One unrecorded vendor split against canonical's (date, close) either side of it.

    A large move on the split day can push a real split past visible_tol (MCOM 1-for-50 on a 37
    percent fall), so a step nearer the factor than no change is also visible when a second
    calendar witnesses it, or when tape and vendor agree within reverse_residual_ratio. A
    witnessed split inside a hole in the instrument's own history (across_hole) is judged however
    far apart its two closes are."""
    if not (math.isfinite(factor) and factor > 0):
        raise ValueError(f"split factor must be positive and finite, got {factor!r}")
    if max(factor, 1.0 / factor) < params.min_ratio:
        return "small_ratio"
    if before is None or after is None:
        return "no_bar"
    seen = before[1] / after[1] / factor
    gap = (after[0] - before[0]).days
    if abs(seen - 1.0) <= params.level_tol and gap <= params.max_gap_days:
        return "confirmed"
    # Either orientation: measured against the ratio alone, a reverse split with a 23 percent
    # fall on the day (BIOR, a 7.8x false jump) would pass where a forward split would not.
    near = min(abs(seen - 1.0), abs(1.0 / seen - 1.0))
    residual = math.log(seen)
    nearer = abs(residual) < abs(math.log(before[1] / after[1])) and (
        witnessed or within_residual(residual, params.reverse_residual_ratio)
    )
    in_reach = gap <= params.visible_max_gap_days or (witnessed and across_hole)
    if (near <= params.visible_tol or nearer) and in_reach:
        return "near"
    return "no_step"


def touches_membership(as_ofs: Sequence[date], execution: date, params: GapParams) -> bool:
    """Whether any membership month is near enough for a window of it to cross the split."""
    low = execution - timedelta(days=params.member_before_days)
    high = execution + timedelta(days=params.member_after_days)
    return any(low <= d <= high for d in as_ofs)


def has_record(recorded: Sequence[date], execution: date, params: GapParams) -> bool:
    return any(abs((d - execution).days) <= params.record_window_days for d in recorded)
