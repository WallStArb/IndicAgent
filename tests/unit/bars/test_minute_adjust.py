"""Minute split adjustment: action resolution, cumulative factor, volume rounding (offline)."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from src.intelligence.bars.massive_flat import MinuteRows
from src.intelligence.bars.minute_adjust import (
    ActionRow,
    adjust_symbol_day,
    adjust_volume_micro,
    cumulative_factor,
    effective_actions,
)

NFLX = ActionRow("n1", "split", date(2025, 11, 14), 10.0)
REVERSE = ActionRow("r1", "reverse_split", date(2026, 6, 23), 1 / 3)


def test_nflx_split_divides_up_to_and_including_effective_date() -> None:
    actions = effective_actions([NFLX])
    assert cumulative_factor(actions, date(2025, 11, 14)) == 10.0
    assert cumulative_factor(actions, date(2025, 11, 17)) == 1.0
    assert cumulative_factor(actions, date(2025, 10, 1)) == 10.0


def test_reverse_split_scales_old_prices_up_and_volume_down() -> None:
    actions = effective_actions([REVERSE])
    f = cumulative_factor(actions, date(2026, 6, 23))
    assert 100.0 / f == pytest.approx(300.0)
    assert int(adjust_volume_micro(np.array([300_000_000]), f)[0]) == 100


def test_two_actions_multiply_for_dates_before_both() -> None:
    a = ActionRow("a", "split", date(2026, 1, 5), 2.0)
    b = ActionRow("b", "split", date(2026, 3, 5), 3.0)
    actions = effective_actions([b, a])
    assert cumulative_factor(actions, date(2026, 1, 5)) == 6.0
    assert cumulative_factor(actions, date(2026, 1, 6)) == 3.0


def test_supersede_chain_keeps_only_the_last_row() -> None:
    chain = [
        ActionRow("e1", "reverse_split", date(2026, 9, 30), 0.5),
        ActionRow("e2", "reverse_split", date(2026, 10, 2), 0.25, supersedes="e1"),
        ActionRow("e3", "reverse_split", date(2026, 10, 5), 0.125, supersedes="e2"),
    ]
    assert [r.action_id for r in effective_actions(chain)] == ["e3"]


def test_void_removes_the_row_it_supersedes() -> None:
    rows = [
        ActionRow("c1", "split", date(2026, 9, 30), 39 / 7),
        ActionRow("c2", "void", date(2026, 9, 30), 1.0, supersedes="c1"),
    ]
    assert effective_actions(rows) == []
    assert cumulative_factor(effective_actions(rows), date(2026, 1, 1)) == 1.0


def test_bad_factor_raises() -> None:
    with pytest.raises(ValueError):
        effective_actions([ActionRow("x", "split", date(2026, 1, 1), 0.0)])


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
