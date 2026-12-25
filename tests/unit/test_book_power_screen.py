"""The book power screen's arithmetic (todo 847); synthetic only."""

from __future__ import annotations

import pytest

from scripts.research.book_power_screen import (
    book_sharpe,
    estimated_sharpe,
    main,
    members_needed,
    power,
)


def test_correlation_caps_the_book_sharpe() -> None:
    assert book_sharpe(0.4, 4, 0.0) == pytest.approx(0.8)
    assert book_sharpe(0.4, 10_000, 0.25) == pytest.approx(0.8, abs=1e-3)


def test_members_needed_is_the_first_count_with_half_power() -> None:
    critical, years = 4.04, 15.5
    for rho in (0.0, 0.05, 0.1):
        needed = members_needed(0.4, rho, years, critical)
        assert needed is not None
        assert power(book_sharpe(0.4, needed, rho), years, critical) >= 0.5
        assert power(book_sharpe(0.4, needed - 1, rho), years, critical) < 0.5
    assert members_needed(0.4, 0.2, years, critical) is None


def test_estimating_weights_only_loses_and_loses_nothing_with_long_history() -> None:
    assert estimated_sharpe(0.8, 5, 1.0) < 0.8
    assert estimated_sharpe(0.8, 5, 1e9) == pytest.approx(0.8)


def test_the_screen_runs(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "members for 0.5" in capsys.readouterr().out
