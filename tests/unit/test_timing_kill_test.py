"""The timing kill test on fixtures: the statistic, the line, the void rule; no database, no return."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.research.timing_kill_test import (
    load_gaps,
    session_values,
    study_verdict,
    verdict,
)

D1, D2, D3 = "2025-12-17", "2025-12-18", "2025-12-19"


def test_a_long_gains_the_gap_at_the_print_and_a_short_loses_it() -> None:
    weights = {(D1, "A"): 0.5, (D1, "B"): -0.5}
    gaps = {(D1, "A"): 4.0, (D1, "B"): 2.0}
    values, unusable = session_values(weights, gaps, set())
    # (0.5 * 4 + -0.5 * 2) / 1.0 = 1.0 bp a unit traded
    assert values[D1] == pytest.approx(1.0)
    assert unusable[D1] == 0.0


def test_missing_and_set_aside_gaps_leave_the_session_share_unusable() -> None:
    weights = {(D1, "A"): 0.5, (D1, "B"): -0.25, (D1, "C"): -0.25}
    gaps = {(D1, "A"): 2.0, (D1, "B"): 1000.0}
    values, unusable = session_values(weights, gaps, {(D1, "B")})
    assert values[D1] == pytest.approx(2.0)
    assert unusable[D1] == pytest.approx(0.5)


def test_the_line_decides_on_the_mean_and_a_void_share_voids() -> None:
    values = {D1: -1.0, D2: -0.5, D3: 0.0}  # D negative: the restatement loses
    clear = {D1: 0.0, D2: 0.0, D3: 0.0}
    assert verdict(values, clear, 0.5)["verdict"] == "pass"  # mean loss 0.5 is not above 0.5
    assert verdict(values, clear, 0.4)["verdict"] == "fail"
    assert verdict({D1: 1.0, D2: 0.5, D3: 0.0}, clear, 0.0)["verdict"] == "pass"  # a gain passes
    assert verdict(values, {D1: 0.1, D2: 0.1, D3: 0.1}, 0.5)["verdict"] == "void"
    assert verdict({D1: 1.0}, {D1: 0.0}, 0.5)["verdict"] == "void"


def test_the_grid_is_filed_only_when_every_member_passes() -> None:
    assert study_verdict({"a": {"verdict": "pass"}, "b": {"verdict": "pass"}}) == "file_grid"
    assert study_verdict({"a": {"verdict": "pass"}, "b": {"verdict": "fail"}}) == "park"
    assert study_verdict({"a": {"verdict": "pass"}, "b": {"verdict": "void"}}) == "park"


def test_load_gaps_sets_aside_wrong_scale_rows_and_skips_empty_gaps(tmp_path: Path) -> None:
    path = tmp_path / "rows.csv"
    path.write_text(
        "day,name,gap_open15m_print_bp,over_100bp\n"
        f"{D1},A,3.5,0\n{D1},B,5000.0,1\n{D1},C,,0\n{D1},D,None,0\n"
    )
    gaps, aside = load_gaps(path)
    assert gaps == {(D1, "A"): 3.5}
    assert aside == {(D1, "B")}


def test_a_session_without_weights_counts_as_fully_unusable_over_the_span() -> None:
    clear = {D1: 0.0, D2: 0.0}
    values = {D1: -1.0, D2: -1.0}
    assert verdict(values, clear, 0.5, span_sessions=3)["unusable_share"] == round(1 / 3, 4)
    fifty_nine = {f"d{i}": -1.0 for i in range(59)}
    usable = {day: 0.0 for day in fifty_nine}
    assert (
        verdict(fifty_nine, usable, 2.0, span_sessions=60)["verdict"] == "pass"
    )  # 1/60 is under 0.1
    assert verdict(values, clear, 0.5, span_sessions=10)["verdict"] == "void"  # 8/10
