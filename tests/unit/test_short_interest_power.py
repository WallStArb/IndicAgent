"""The synthetic power of the short interest family: the arithmetic of the bar and the span."""

from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from scripts.research.short_interest_power import (
    SPAN_END,
    SPAN_START,
    main,
    months_in_span,
    report,
)


def test_span_is_about_ninety_three_months() -> None:
    assert months_in_span(SPAN_START, SPAN_END) == 93


def test_span_rejects_a_reversed_range() -> None:
    with pytest.raises(ValueError, match="before start"):
        months_in_span(date(2020, 1, 2), date(2020, 1, 1))


def test_detectable_sharpe_has_the_stated_power_and_a_wider_bar_costs_more() -> None:
    result = report({"a": 1901, "b": 4902}, 93, [1.0, 0.5], [0.8])
    rows = {(r["looks_case"], r["efficiency"], r["sd_known"]): r for r in result["rows"]}
    known = rows[("a", 1.0, True)]
    # known sd: detectable monthly mean d solves 1 - Phi(z - d sqrt(n)) = 0.8
    z = known["critical_value"]
    expected = (z + 0.8416212) / np.sqrt(93) * np.sqrt(12)
    assert known["detectable_annual_sharpe_at_80_percent"] == pytest.approx(expected, abs=0.01)
    assert rows[("b", 1.0, True)]["critical_value"] > z
    assert (
        rows[("a", 0.5, True)]["detectable_annual_sharpe_at_80_percent"]
        > known["detectable_annual_sharpe_at_80_percent"]
    )
    assert (
        rows[("a", 1.0, False)]["detectable_annual_sharpe_at_80_percent"]
        > known["detectable_annual_sharpe_at_80_percent"]
    )


def test_main_prints_both_looks_cases(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--efficiency", "1.0", "--sharpe", "0.5"]) == 0
    out = capsys.readouterr().out
    assert "ledger_count_at_filing" in out and "all_timeframe_alternative" in out
