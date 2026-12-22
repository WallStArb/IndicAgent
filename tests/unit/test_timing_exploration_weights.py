"""The exploration weights: the gate equals the runner's ungated rule at keep 0.5, the keep drops
the middle, and the opening-slot rows are read at the previous session's last row; no database."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pytest

from scripts.research.family1_conviction_gating import gated_weights
from scripts.research.timing_exploration_weights import opening_weight_rows, write_weights
from src.intelligence.research.portfolio import rank_vol_neutral_weights


def _fixture(n: int = 5, m: int = 10) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(7)
    return rng.standard_normal((n, m)), rng.uniform(0.5, 2.0, size=(n, m))


def test_keep_half_reproduces_the_runner_rank_vol_neutral_weights() -> None:
    alpha, vol = _fixture()
    gated, has_gated, _ = gated_weights(alpha, vol, keep=0.5, coverage_floor=5, direction=1.0)
    runner, has_runner = rank_vol_neutral_weights(alpha, vol=vol, direction=1.0, coverage_floor=5)
    np.testing.assert_allclose(gated, runner, atol=1e-12)
    assert (has_gated == has_runner).all()


def test_keep_one_tenth_holds_one_name_a_side_on_ten_names_and_scales_each_to_half() -> None:
    alpha, vol = _fixture(n=1)
    weights, has_position, _ = gated_weights(alpha, vol, keep=0.1, coverage_floor=5, direction=1.0)
    assert has_position[0]
    assert (weights[0] != 0).sum() == 2
    assert weights[0][weights[0] > 0].sum() == pytest.approx(0.5)
    assert weights[0][weights[0] < 0].sum() == pytest.approx(-0.5)
    order = np.argsort(alpha[0])
    assert weights[0][order[0]] < 0 < weights[0][order[-1]]  # direction +1: top long, bottom short


def test_opening_rows_read_the_previous_sessions_last_row() -> None:
    bps, sessions, m = 4, 3, 3
    weights = np.zeros((bps * sessions, m))
    has_position = np.zeros(bps * sessions, dtype=bool)
    weights[3] = [0.5, 0.0, -0.5]  # last row of session 0: trades session 1's open
    has_position[3] = True
    weights[7] = [0.0, 0.25, -0.25]  # last row of session 1, but has_position False
    dates = np.array(["2025-12-17", "2025-12-18", "2025-12-19"], dtype="datetime64[D]")
    rows = opening_weight_rows(
        weights,
        has_position,
        dates,
        ["A", "B", "C"],
        bars_per_session=bps,
        start=date(2025, 12, 17),
        end=date(2025, 12, 22),
    )
    assert rows == [("2025-12-18", "A", 0.5), ("2025-12-18", "C", -0.5)]


def test_the_window_bounds_the_sessions_and_the_csv_has_the_header(tmp_path: Path) -> None:
    rows = [("2025-12-18", "A", 0.5)]
    path = tmp_path / "w.csv"
    write_weights(path, rows)
    assert path.read_text().splitlines() == ["day,name,weight", "2025-12-18,A,0.5"]
