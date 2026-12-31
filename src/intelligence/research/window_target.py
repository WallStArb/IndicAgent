"""The book's forward return on the session window price (todo 442; lead rulings 2026-12-30).

fwd[t] = ln(exit / window[t+1]), the mean 5-minute price away from the open and close of the
session after the signal, to the same price `horizon` sessions later. A missing price is decided
by rule, never dropped silently:

- no entry price: no return (the order did not fill);
- no exit price: the first window price of the next `exit_wait` sessions;
- none either: the last daily close from the entry session to the end of the wait;
- a row whose span runs past the panel: no return, so a truncated search never reads as a
  delisting.

A delayed return stays on its own row. Pure.
"""

from __future__ import annotations

import numpy as np

ON_TIME, DELAYED, LAST_CLOSE, NO_ENTRY, NO_EXIT, TRUNCATED = range(6)


def target_span(horizon: int, exit_wait: int) -> int:
    """Rows the target at t reaches past t: the purge, embargo and null memory term."""
    return 1 + horizon + exit_wait


def window_returns(
    window: np.ndarray, close: np.ndarray, *, horizon: int, exit_wait: int
) -> tuple[np.ndarray, np.ndarray]:
    """(returns [n, m], branch code [n, m]) of 1d window and close prices, NaN where missing."""
    if horizon < 1 or exit_wait < 0:
        raise ValueError(f"horizon {horizon} must be >= 1 and exit_wait {exit_wait} >= 0")
    n = window.shape[0]
    rows = max(n - target_span(horizon, exit_wait), 0)
    ret = np.full(window.shape, np.nan)
    branch = np.full(window.shape, TRUNCATED, dtype=np.int8)
    entry = window[1 : rows + 1]
    exit_price = window[1 + horizon : rows + 1 + horizon].copy()
    on_time = np.isfinite(exit_price)
    for k in range(1, exit_wait + 1):
        later = window[1 + horizon + k : rows + 1 + horizon + k]
        exit_price = np.where(np.isfinite(exit_price), exit_price, later)
    priced = np.isfinite(exit_price)
    last = np.full(entry.shape, np.nan)
    for k in range(horizon + exit_wait + 1):
        held = close[1 + k : rows + 1 + k]
        last = np.where(np.isfinite(held), held, last)
    exit_price = np.where(priced, exit_price, last)
    filled = np.isfinite(entry)
    with np.errstate(invalid="ignore", divide="ignore"):
        ret[:rows] = np.where(filled, np.log(exit_price / entry), np.nan)
    codes = np.where(np.isfinite(last), LAST_CLOSE, NO_EXIT)
    codes = np.where(priced, DELAYED, codes)
    codes = np.where(on_time, ON_TIME, codes)
    branch[:rows] = np.where(filled, codes, NO_ENTRY)
    return ret, branch
