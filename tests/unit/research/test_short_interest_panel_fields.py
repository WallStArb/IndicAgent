"""Family 1 panel fields: short_interest_level and short_interest_change (todo 736)."""

import numpy as np
import pytest

from src.intelligence.research import panel as panel_mod
from src.intelligence.research import short_interest_source as source
from src.intelligence.research.runner import _sub_panel
from src.intelligence.research.snapshot import build_grid, decision_times, session_dates
from tests.unit.research.test_panel_optional_fields import _bars


def _panel():
    grid = build_grid(_bars(), "1d")
    level = np.array([[1.0, np.nan], [2.0, 3.0], [np.nan, 4.0]])
    change = level * 0.1
    import dataclasses

    return dataclasses.replace(grid, short_interest_level=level, short_interest_change=change)


def test_round_trip_and_sub_panel_keep_per_session_rows(tmp_path):
    panel = _panel()
    loaded = panel_mod.load(panel_mod.save(panel, tmp_path))
    np.testing.assert_array_equal(loaded.short_interest_level, panel.short_interest_level)
    sub = _sub_panel(loaded, 2)
    assert sub.short_interest_level.shape == (2, 2)
    np.testing.assert_array_equal(sub.short_interest_change, panel.short_interest_change[:2])


def test_select_symbols_slices_the_columns():
    selected = panel_mod.select_symbols(_panel(), ["BBB"])
    np.testing.assert_array_equal(selected.short_interest_level[:, 0], [np.nan, 3.0, 4.0])


def test_a_wrong_shape_or_dtype_is_refused():
    import dataclasses

    grid = build_grid(_bars(), "1d")
    with pytest.raises(ValueError, match="short_interest_level"):
        dataclasses.replace(grid, short_interest_level=np.zeros((2, 2)))
    with pytest.raises(ValueError, match="short_interest_change"):
        dataclasses.replace(grid, short_interest_change=np.zeros((3, 2), dtype=np.float32))


def test_decision_time_is_the_next_session_open():
    sessions = np.array(["2024-03-08", "2024-03-11", "2024-11-01"], dtype="datetime64[D]")
    got = decision_times(sessions)
    assert got.tolist() == [
        np.datetime64("2024-03-11T13:30:00"),  # Monday after a Friday, EST->EDT already in force
        np.datetime64("2024-03-12T13:30:00"),
        np.datetime64("2024-11-04T14:30:00"),  # after the November fall-back
    ]
    assert session_dates is not None


def test_panel_arrays_gives_nan_for_a_symbol_without_versions():
    decisions = np.array(["2024-03-11T13:30:00"], dtype="datetime64[s]")
    level, change = source.panel_arrays(decisions, ["AAA", "BBB"], {})
    assert level.shape == change.shape == (1, 2)
    assert np.isnan(level).all() and np.isnan(change).all()


def test_total_return_split_masks_the_short_interest_of_the_other_segment():
    import dataclasses

    from src.intelligence.research import dividends
    from src.intelligence.research.panel import daily_panel
    from tests.unit.research.test_dividends import SUSPECT, _grid

    n = 40
    raw = daily_panel(np.full((n, 2), 10.0), opens=np.full((n, 2), 10.0))
    level = np.arange(n * 2, dtype=float).reshape(n, 2)
    raw = dataclasses.replace(raw, short_interest_level=level)
    grid = _grid(raw.symbols, n, events={(20, 0): 0.5}, single=[(20, 0)])
    out = dividends.total_return(raw, grid, SUSPECT)
    assert out.symbols == ("s0", "s0~1", "s1")
    got = out.short_interest_level
    assert got.shape == (n, 3)
    assert np.isfinite(got[:20, 0]).all() and np.isnan(got[20:, 0]).all()
    assert np.isnan(got[:20, 1]).all() and np.isfinite(got[20:, 1]).all()
    np.testing.assert_array_equal(got[:, 2], level[:, 1])
    assert out.short_interest_change is None


def test_spec_needs_the_field_declared_and_a_1d_book():
    from pathlib import Path

    from src.intelligence.research.spec import parse_spec_text

    text = Path("research/specs/short_interest_h21.yaml").read_text()
    parse_spec_text(text)
    no_fields = text.replace("  fields: [short_interest_level, short_interest_change]", "")
    assert no_fields != text
    with pytest.raises(ValueError, match="needs it in panel.fields"):
        parse_spec_text(no_fields)


def test_traded_sessions_marks_a_name_with_no_bar():
    from src.intelligence.research.snapshot import traded_sessions

    traded = traded_sessions(build_grid(_bars(), "1d"))
    assert traded.tolist() == [[True, False], [True, True], [True, True]]
