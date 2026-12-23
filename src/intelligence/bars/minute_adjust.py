"""Split adjustment of Massive minute rows for the minute bar cache (pure, no I/O).

Massive minute files are as traded. A bar is put on the current split basis by dividing prices by
the product of the factors of every split whose ``effective_date`` is on or after the bar's New
York date (``effective_date`` is the last session on the old scale) and multiplying volume by the
same product. ``corporate_action.factor`` is stored/fresh on the old scale (2.0 is a 2-for-1,
0.125 a 1-for-8), so a reverse split's factor is below 1 and its old prices are scaled up.

Which rows count is the canonical rule, not this module's: ``corporate_action_current`` market
splits known at the load's horizon (``split_rescale.splits_known_at``, scaled by
``split_rescale.scales_for_sessions``). A route correction of one incumbent vendor never rescales
the as-traded files, and a split dated after the horizon is not applied.

Volume: microshares times the product, rounded to whole microshares and then half to even to whole
shares by ``round_half_even_microshares`` (the 5m reader's rule).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from src.intelligence.bars.massive_flat import MinuteRows, round_half_even_microshares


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
