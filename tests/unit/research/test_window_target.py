"""The book's target on the session window price, with the missing-exit rule (lead 2026-12-30)."""

import numpy as np
import pytest

from src.intelligence.research.window_target import (
    DELAYED_CLOSE,
    LAST_CLOSE,
    NO_ENTRY,
    ON_TIME,
    SAME_DAY_CLOSE,
    TRUNCATED,
    target_span,
    window_returns,
)

_H, _WAIT = 2, 2
_N = 8
nan = np.nan


def _run(window, close=None):
    w = np.array(window, dtype=float)[:, None]
    c = w.copy() if close is None else np.array(close, dtype=float)[:, None]
    ret, branch = window_returns(w, c, horizon=_H, exit_wait=_WAIT)
    return ret[:, 0], branch[:, 0]


def test_the_span_is_entry_plus_hold_plus_wait():
    assert target_span(5, 5) == 11


def test_a_price_at_entry_and_exit_is_their_log_ratio():
    ret, branch = _run([1.0, 10.0, 1.0, 11.0, 1.0, 1.0, 1.0, 1.0])
    assert ret[0] == pytest.approx(np.log(11.0 / 10.0))  # enter row 1, exit row 3
    assert branch[0] == ON_TIME


def test_no_entry_price_means_no_return():
    ret, branch = _run([1.0, nan, 1.0, 11.0, 1.0, 1.0, 1.0, 1.0])
    assert np.isnan(ret[0]) and branch[0] == NO_ENTRY


# row 0 enters on row 1 and is due out on row 3; rows 4 and 5 are the wait


def test_a_missing_window_price_takes_that_sessions_close_and_does_not_wait():
    window = [1.0, 10.0, 1.0, nan, 12.0, 1.0, 1.0, 1.0]
    close = [1.0, 10.5, 1.0, 9.0, 12.5, 1.0, 1.0, 1.0]
    ret, branch = _run(window, close)
    assert ret[0] == pytest.approx(np.log(9.0 / 10.0)) and branch[0] == SAME_DAY_CLOSE


def test_no_trade_that_session_takes_the_first_close_in_the_wait():
    window = [1.0, 10.0, 1.0, nan, 77.0, 12.0, 1.0, 1.0]
    close = [1.0, 10.5, 1.0, nan, nan, 11.0, 1.0, 1.0]  # row 4 has no daily bar
    ret, branch = _run(window, close)
    assert ret[0] == pytest.approx(np.log(11.0 / 10.0)) and branch[0] == DELAYED_CLOSE


def test_no_close_in_the_wait_takes_the_last_one_after_entry():
    # the name stops after row 2: rows 3 to 5 have neither
    window = [1.0, 10.0, 10.0, nan, nan, nan, 99.0, 99.0]
    close = [1.0, 10.5, 8.0, nan, nan, nan, 99.0, 99.0]
    ret, branch = _run(window, close)
    assert ret[0] == pytest.approx(np.log(8.0 / 10.0)) and branch[0] == LAST_CLOSE


def test_the_entry_sessions_own_close_is_after_entry():
    window = [1.0, 10.0, nan, nan, nan, nan, 99.0, 99.0]
    close = [1.0, 7.0, nan, nan, nan, nan, 99.0, 99.0]
    ret, branch = _run(window, close)
    assert ret[0] == pytest.approx(np.log(7.0 / 10.0)) and branch[0] == LAST_CLOSE


def test_rows_whose_span_runs_past_the_panel_have_no_return():
    ret, branch = _run([1.0] * _N)
    tail = target_span(_H, _WAIT)
    assert np.isnan(ret[-tail:]).all() and (branch[-tail:] == TRUNCATED).all()
    assert np.isfinite(ret[:-tail]).all()


def test_an_entry_with_neither_price_nor_close_later_is_no_return_never_zero():
    ret, branch = _run([1.0, 10.0, nan, nan, nan, nan, 1.0, 1.0], [nan] * _N)
    assert np.isnan(ret[0])
