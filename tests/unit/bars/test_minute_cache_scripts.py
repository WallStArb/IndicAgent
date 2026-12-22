"""Pure parts of the minute cache loader and checks (offline)."""

from __future__ import annotations

from datetime import date

import numpy as np

from scripts.ops.bars import ops_minute_cache_check as chk
from scripts.ops.bars import ops_minute_cache_load as load
from src.intelligence.bars.massive_flat import MinuteRows
from src.intelligence.bars.minute_adjust import ActionRow, effective_actions


def test_split_failure_flags_a_missed_split_and_passes_continuity() -> None:
    assert chk.split_failure(1116.98, 112.0, 0.2) is not None
    assert chk.split_failure(111.7, 112.0, 0.2) is None
    assert chk.split_failure(None, 1.0, 0.2) is not None


def test_close_failure_and_sample_days() -> None:
    assert chk.close_failure(100.0, 100.5, 0.01, "1d") is None
    assert chk.close_failure(100.0, 110.0, 0.01, "15m") is not None
    assert chk.close_failure(100.0, None, 0.01, "1d") is None
    days = [date(2026, 1, d) for d in range(1, 21)]
    assert chk.sample_days(days, 3) == [days[0], days[10], days[19]]
    assert chk.sample_days(days[:2], 5) == days[:2]


def test_day_blocks_adjusts_balances_and_counts_unmapped() -> None:
    rows = MinuteRows(
        tickers=np.array(["NFLX", "OTHER"]),
        ticker_index=np.array([0, 0, 1]),
        t_ns=np.array(
            [1_700_000_000_000_000_000, 1_700_000_060_000_000_000, 1_700_000_000_000_000_000]
        ),
        open=np.array([1000.0, 1000.0, 5.0]),
        high=np.array([1000.0, 1000.0, 5.0]),
        low=np.array([1000.0, 1000.0, 5.0]),
        close=np.array([1000.0, 1010.0, 5.0]),
        volume_micro=np.array([1_000_000, 2_000_000, 1_000_000]),
        regular=np.array([True, True, True]),
        n_untraded_rows=2,
        n_rows=5,
    )
    actions = {"NFLX": effective_actions([ActionRow("a", "split", date(2025, 11, 14), 10.0)])}
    bal = load.Balance()
    out = load.day_blocks(date(2025, 11, 14), rows, ["NFLX", "GONE"], {}, actions, {}, bal)
    assert out["NFLX"].close.tolist() == [100.0, 101.0]
    assert out["NFLX"].volume.tolist() == [10, 20]
    assert bal.unmapped == {"GONE"} and bal.bars_out == 2
    assert bal.rows_in == 5 and bal.untraded == 2 and bal.files == 1
    # a name past its listing end gets no bars
    bal2 = load.Balance()
    assert (
        load.day_blocks(
            date(2025, 11, 14), rows, ["NFLX"], {}, actions, {"NFLX": date(2025, 11, 13)}, bal2
        )
        == {}
    )
