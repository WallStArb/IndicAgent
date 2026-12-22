"""Split adjustment of Massive minute rows for the minute bar cache (pure, no I/O).

Massive minute files are as traded. A bar is put on the current split basis by dividing prices by
the product of the factors of every split whose ``effective_date`` is on or after the bar's New
York date (``effective_date`` is the last session on the old scale) and multiplying volume by the
same product. ``corporate_action.factor`` is stored/fresh on the old scale (2.0 is a 2-for-1,
0.125 a 1-for-8), so a reverse split's factor is below 1 and its old prices are scaled up.

Which rows count: ``split`` and ``reverse_split`` rows that no other row supersedes. A ``void`` row
supersedes the row it retracts, so that row drops out through the same rule (CTVA: its split row is
superseded by a void and is never applied). In a supersede chain only the last row survives
(ETHA).

Volume: microshares times the product, rounded to whole microshares and then half to even to whole
shares by ``round_half_even_microshares`` (the 5m reader's rule).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np

from src.intelligence.bars.massive_flat import MinuteRows, round_half_even_microshares

_APPLIED_TYPES = frozenset({"split", "reverse_split"})


@dataclass(frozen=True)
class ActionRow:
    """The fields of a ``corporate_action`` row the adjustment reads."""

    action_id: Any
    action_type: str
    effective_date: date
    factor: float
    supersedes: Any = None


def effective_actions(rows: Iterable[ActionRow]) -> list[ActionRow]:
    """Split and reverse-split rows still in force, ordered by effective date."""
    rows = list(rows)
    superseded = {r.supersedes for r in rows if r.supersedes is not None}
    kept = [r for r in rows if r.action_type in _APPLIED_TYPES and r.action_id not in superseded]
    for row in kept:
        if not row.factor > 0:
            raise ValueError(f"corporate action {row.action_id}: factor {row.factor} is not > 0")
    return sorted(kept, key=lambda r: (r.effective_date, str(r.action_id)))


def cumulative_factor(actions: Iterable[ActionRow], day: date) -> float:
    """Product of the factors of the actions with ``effective_date >= day`` (1.0 if none).

    ``actions`` are the output of ``effective_actions``.
    """
    product = 1.0
    for row in actions:
        if row.effective_date >= day:
            product *= row.factor
    return product


def adjust_volume_micro(volume_micro: np.ndarray, factor: float) -> np.ndarray:
    """Whole shares from microshares times ``factor`` (half to even; exact when factor is 1)."""
    if factor == 1.0:
        return round_half_even_microshares(volume_micro)
    scaled = np.rint(volume_micro.astype(np.float64) * factor).astype(np.int64)
    return round_half_even_microshares(scaled)


@dataclass(frozen=True)
class AdjustedMinutes:
    """Adjusted bars of one symbol and one day; ``factor`` is the divisor applied to prices."""

    t_ns: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    regular: np.ndarray
    factor: float


def adjust_symbol_day(rows: MinuteRows, ticker_code: int, factor: float) -> AdjustedMinutes | None:
    """The rows of one ticker code, divided by ``factor`` (volume multiplied); None if no rows."""
    sel = np.flatnonzero(rows.ticker_index == ticker_code)
    if len(sel) == 0:
        return None
    return AdjustedMinutes(
        t_ns=rows.t_ns[sel],
        open=rows.open[sel] / factor,
        high=rows.high[sel] / factor,
        low=rows.low[sel] / factor,
        close=rows.close[sel] / factor,
        volume=adjust_volume_micro(rows.volume_micro[sel], factor),
        regular=rows.regular[sel],
        factor=factor,
    )
