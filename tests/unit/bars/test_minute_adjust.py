"""Minute split adjustment: volume rounding and symbol selection (offline)."""

from __future__ import annotations

import numpy as np

from src.intelligence.bars.massive_flat import MinuteRows
from src.intelligence.bars.minute_adjust import (
    adjust_symbol_day,
    adjust_volume_micro,
)


def test_volume_half_even_after_adjustment() -> None:
    # 2.5 shares -> 2, 3.5 -> 4, factor 1 and factor 0.5 on 5 and 7 shares
    assert adjust_volume_micro(np.array([2_500_000, 3_500_000]), 1.0).tolist() == [2, 4]
    assert adjust_volume_micro(np.array([5_000_000, 7_000_000]), 0.5).tolist() == [2, 4]


def test_adjust_symbol_day_selects_one_ticker() -> None:
    rows = MinuteRows(
        tickers=np.array(["AAA", "NFLX"]),
        ticker_index=np.array([0, 1, 1]),
        t_ns=np.array([1, 1, 2]),
        open=np.array([5.0, 1000.0, 1010.0]),
        high=np.array([5.0, 1000.0, 1020.0]),
        low=np.array([5.0, 990.0, 1010.0]),
        close=np.array([5.0, 1000.0, 1015.0]),
        volume_micro=np.array([1_000_000, 100_000_000, 200_000_000]),
        regular=np.array([True, False, True]),
        n_untraded_rows=0,
        n_rows=3,
    )
    out = adjust_symbol_day(rows, 1, 10.0)
    assert out is not None
    assert out.close.tolist() == [100.0, 101.5]
    assert out.volume.tolist() == [1000, 2000]
    assert out.regular.tolist() == [False, True]
    assert adjust_symbol_day(rows, 5, 1.0) is None
