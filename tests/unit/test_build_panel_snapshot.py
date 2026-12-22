"""The snapshot trial helper: the subset of symbols; the build itself needs the database."""

from __future__ import annotations

import pytest

from scripts.research.build_panel_snapshot import first_symbols


def test_a_trial_takes_the_first_n_symbols_and_none_takes_all() -> None:
    assert first_symbols(["A", "B", "C"], 2) == ["A", "B"]
    assert first_symbols(["A", "B", "C"], None) == ["A", "B", "C"]
    assert first_symbols(["A", "B"], 5) == ["A", "B"]


def test_a_trial_below_two_names_is_refused() -> None:
    with pytest.raises(ValueError, match="at least 2"):
        first_symbols(["A", "B"], 1)
