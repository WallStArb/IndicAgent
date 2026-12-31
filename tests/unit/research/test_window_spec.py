"""The spec's target_window block: what it may sit on, and the span it declares."""

import pytest
from pydantic import ValidationError

from src.intelligence.research.spec import PanelSpec, TargetWindow

_PANEL = dict(
    universe="universe_membership",
    tf="1d",
    bars_per_session=1,
    start="2007-05-01",
    end_exclusive="2025-12-01",
)
_WINDOW = dict(
    rule="session_window",
    min_bar_share=0.2,
    exit_wait_sessions=5,
    max_late_exit_share=0.005,
    max_unpriced_share=0.02,
)


def test_a_daily_panel_may_declare_the_window_target():
    panel = PanelSpec(**_PANEL, target_window=_WINDOW)
    assert panel.target_window.exit_wait_sessions == 5


@pytest.mark.parametrize(
    "change",
    [
        {"tf": "5m", "universe": "compute_eligible"},
        {"bars_per_session": 2, "universe": "compute_eligible"},
    ],
)
def test_an_intraday_panel_may_not(change):
    with pytest.raises(ValidationError, match="target_window"):
        PanelSpec(**{**_PANEL, **change}, target_window=_WINDOW)


@pytest.mark.parametrize("bad", [{"min_bar_share": 0.0}, {"exit_wait_sessions": -1}])
def test_the_block_rejects_nonsense(bad):
    with pytest.raises(ValidationError):
        TargetWindow(**{**_WINDOW, **bad})
